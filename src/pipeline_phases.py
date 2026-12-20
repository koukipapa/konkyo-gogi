"""段階実行: 凍結 → 討論 → スライド → 監査。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from pydantic import TypeAdapter

from schemas.state import (
    DebateRound,
    Decision,
    DecisionState,
    Evidence,
    IndependentDraft,
    SlideDeck,
    Theme,
)
from src.config import MEMORY_PATH, MODELS
from src.json_util import extract_json
from src.llm_client import LLMClient
from src.pipeline import _debate_round, run_ppt_review
from src.prompt_loader import load_prompt
from src.state_io import save_run_state


def _user_block(theme: Theme, evidences: list[Evidence], extra: str = "") -> str:
    ev = json.dumps([e.model_dump() for e in evidences], ensure_ascii=False)
    return (
        f"【問い】\n{theme.question}\n\n"
        f"【制約】\n{json.dumps(theme.constraints, ensure_ascii=False)}\n\n"
        f"【骨子】\n{theme.outline}\n\n"
        f"【evidences】\n{ev}\n\n"
        f"{extra}"
    )


def _frozen_drafts_json(state: DecisionState) -> str:
    return json.dumps([d.model_dump() for d in state.independent_drafts], ensure_ascii=False)


def _sync_meta(state: DecisionState, client: LLMClient) -> None:
    state.meta.llm_calls = client.usage.calls
    state.meta.estimated_cost_usd = round(client.usage.estimated_cost_usd, 6)
    state.meta.temperature = MODELS.temperature
    state.meta.models = {
        "quick": MODELS.quick,
        "standard": MODELS.standard,
        "deep": MODELS.deep,
    }


async def run_prepare_freeze(
    *,
    client: LLMClient,
    theme: Theme,
    source_text: str,
    out_dir: Path,
    run_id: str,
) -> DecisionState:
    """01-04: 根拠抽出 → 3視点の企画案 → 凍結（討論前）。"""
    state = DecisionState(theme=theme, run_id=run_id)

    sys01 = load_prompt("01_evidence_extractor.md")
    user01 = f"【資料】\n{source_text[:120_000]}\n\n【テーマ】\n{theme.question}"
    raw01 = await client.complete(system=sys01, user=user01, model=MODELS.quick, step="01_evidence")
    data01 = extract_json(raw01)
    state.evidences = TypeAdapter(list[Evidence]).validate_python(data01.get("evidences", data01))

    async def draft(prompt_file: str, model: str, step: str) -> IndependentDraft:
        system = load_prompt(prompt_file)
        user = _user_block(theme, state.evidences)
        raw = await client.complete(system=system, user=user, model=model, step=step)
        return IndependentDraft.model_validate(extract_json(raw))

    drafts = await asyncio.gather(
        draft("02_proponent.md", MODELS.standard, "02_proponent"),
        draft("03_customer.md", MODELS.standard, "03_customer"),
        draft("04_risk_auditor.md", MODELS.deep, "04_risk"),
    )
    state.independent_drafts = list(drafts)
    state.workflow_phase = "frozen"
    _sync_meta(state, client)

    out_dir.mkdir(parents=True, exist_ok=True)
    frozen = out_dir / "frozen_drafts.json"
    frozen.write_text(_frozen_drafts_json(state), ensure_ascii=False, indent=2)
    save_run_state(state, out_dir)
    return state


async def run_debate_and_judge(
    *,
    client: LLMClient,
    state: DecisionState,
    out_dir: Path,
    debate_rounds: int = 2,
    reset_prior: bool = False,
) -> DecisionState:
    """05-06: 凍結企画案に対する討論と最終判断。"""
    if not state.independent_drafts:
        raise ValueError("凍結ドラフトがありません。先に準備を実行してください。")
    if reset_prior:
        state.debate_rounds = []
        state.decision = None
        state.slide_deck = None
        state.ppt_review = None

    max_rounds = min(max(1, debate_rounds), 2)
    drafts_json = _frozen_drafts_json(state)
    debate_list: list[DebateRound] = []
    for r in range(1, max_rounds + 1):
        debate_list.append(
            await _debate_round(
                client=client,
                theme=state.theme,
                evidences=state.evidences,
                drafts_json=drafts_json,
                round_num=r,
                prior_rounds=debate_list,
            )
        )
    state.debate_rounds = debate_list

    memory = MEMORY_PATH.read_text(encoding="utf-8") if MEMORY_PATH.exists() else ""
    sys06 = load_prompt("06_judge.md")
    user06 = _user_block(
        state.theme,
        state.evidences,
        extra=(
            f"【凍結ドラフト】\n{drafts_json}\n\n"
            f"【討論】\n{json.dumps([r.model_dump() for r in state.debate_rounds], ensure_ascii=False)}\n\n"
            f"【過去判断】\n{memory[:8000]}\n"
        ),
    )
    raw06 = await client.complete(system=sys06, user=user06, model=MODELS.deep, step="06_judge")
    state.decision = Decision.model_validate(extract_json(raw06))
    state.workflow_phase = "debated"
    _sync_meta(state, client)
    save_run_state(state, out_dir)
    (out_dir / "debate_summary.md").write_text(_format_debate_md(state), encoding="utf-8")
    return state


def _format_debate_md(state: DecisionState) -> str:
    lines = ["# 討論サマリ（画面・手修正用）", ""]
    for rd in state.debate_rounds:
        lines.append(f"## ラウンド {rd.round_num}")
        for c in rd.critiques:
            lines.append(f"- **{c.from_role} → {c.target_role}**: {c.challenge_point}")
            lines.append(f"  - 認めた点: {c.acknowledged_point}")
        lines.append("")
    if state.decision:
        lines.append(f"## ジャッジ verdict: {state.decision.verdict}")
        lines.append(state.decision.summary)
    return "\n".join(lines)


async def run_build_slides(
    *, client: LLMClient, state: DecisionState, out_dir: Path
) -> DecisionState:
    if not state.decision:
        raise ValueError("判断がありません。先に討論を実行してください。")
    sys07 = load_prompt("07_slide_mapper.md")
    user07 = f"【decision】\n{json.dumps(state.decision.model_dump(), ensure_ascii=False)}"
    raw07 = await client.complete(system=sys07, user=user07, model=MODELS.quick, step="07_slides")
    state.slide_deck = SlideDeck.model_validate(extract_json(raw07))
    state.workflow_phase = "slides_done"
    _sync_meta(state, client)
    save_run_state(state, out_dir)
    return state


async def run_audit_finalize(
    *, client: LLMClient, state: DecisionState, out_dir: Path
) -> DecisionState:
    from src.pptx_builder import build_pptx

    if not state.slide_deck:
        raise ValueError("スライドがありません。")
    state = await run_ppt_review(client=client, state=state)
    build_pptx(state.slide_deck, out_dir / "proposal.pptx")
    state.workflow_phase = "audited"
    _sync_meta(state, client)
    save_run_state(state, out_dir)
    return state


def apply_amended_drafts(state: DecisionState, drafts: list[IndependentDraft], out_dir: Path) -> None:
    state.independent_drafts = drafts
    path = out_dir / "drafts_amended.json"
    path.write_text(
        json.dumps([d.model_dump() for d in drafts], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )