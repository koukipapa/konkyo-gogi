from __future__ import annotations

import asyncio
import json
from pathlib import Path

from pydantic import TypeAdapter

from schemas.state import (
    Critique,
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
from src.prompt_loader import load_prompt


def _user_block(theme: Theme, evidences: list[Evidence], extra: str = "") -> str:
    ev = json.dumps([e.model_dump() for e in evidences], ensure_ascii=False)
    return (
        f"【問い】\n{theme.question}\n\n"
        f"【制約】\n{json.dumps(theme.constraints, ensure_ascii=False)}\n\n"
        f"【骨子】\n{theme.outline}\n\n"
        f"【evidences】\n{ev}\n\n"
        f"{extra}"
    )


async def run_pipeline(
    *,
    client: LLMClient,
    theme: Theme,
    source_text: str,
    out_dir: Path,
) -> DecisionState:
    state = DecisionState(theme=theme)

    # 01 evidence
    sys01 = load_prompt("01_evidence_extractor.md")
    user01 = f"【資料】\n{source_text[:120_000]}\n\n【テーマ】\n{theme.question}"
    raw01 = await client.complete(system=sys01, user=user01, model=MODELS.quick, step="01_evidence")
    data01 = extract_json(raw01)
    state.evidences = TypeAdapter(list[Evidence]).validate_python(data01.get("evidences", data01))

    # 02-04 parallel independent drafts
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

    # 05 debate (1 round: each role critiques others)
    critiques: list[Critique] = []
    drafts_json = json.dumps([d.model_dump() for d in state.independent_drafts], ensure_ascii=False)
    for role in ("proponent", "customer", "risk_auditor"):
        system = load_prompt("05_debate_review.md", role=role)
        user = _user_block(
            theme,
            state.evidences,
            extra=f"【凍結ドラフト】\n{drafts_json}\n",
        )
        raw = await client.complete(
            system=system, user=user, model=MODELS.standard, step="05_debate"
        )
        payload = extract_json(raw)
        for c in payload.get("critiques", []):
            critiques.append(Critique.model_validate(c))
    state.debate_rounds = [DebateRound(round_num=1, critiques=critiques)]

    # 06 judge
    memory = MEMORY_PATH.read_text(encoding="utf-8") if MEMORY_PATH.exists() else ""
    sys06 = load_prompt("06_judge.md")
    user06 = _user_block(
        theme,
        state.evidences,
        extra=(
            f"【ドラフト】\n{drafts_json}\n\n"
            f"【討論】\n{json.dumps([r.model_dump() for r in state.debate_rounds], ensure_ascii=False)}\n\n"
            f"【過去判断】\n{memory[:8000]}\n"
        ),
    )
    raw06 = await client.complete(system=sys06, user=user06, model=MODELS.deep, step="06_judge")
    state.decision = Decision.model_validate(extract_json(raw06))

    # 07 slides
    sys07 = load_prompt("07_slide_mapper.md")
    user07 = f"【decision】\n{json.dumps(state.decision.model_dump(), ensure_ascii=False)}"
    raw07 = await client.complete(system=sys07, user=user07, model=MODELS.quick, step="07_slides")
    slide_raw = extract_json(raw07)
    state.slide_deck = SlideDeck.model_validate(slide_raw)

  # meta
    state.meta.llm_calls = client.usage.calls
    state.meta.estimated_cost_usd = round(client.usage.estimated_cost_usd, 6)
    state.meta.temperature = MODELS.temperature
    state.meta.models = {
        "quick": MODELS.quick,
        "standard": MODELS.standard,
        "deep": MODELS.deep,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "state.json").write_text(
        state.model_dump_json(indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (out_dir / "decision.json").write_text(
        state.decision.model_dump_json(indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if state.slide_deck:
        (out_dir / "slides.json").write_text(
            state.slide_deck.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return state


def write_packet(state: DecisionState, packet_dir: Path) -> None:
    packet_dir.mkdir(parents=True, exist_ok=True)
    (packet_dir / "theme.json").write_text(
        state.theme.model_dump_json(indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (packet_dir / "evidences.json").write_text(
        json.dumps([e.model_dump() for e in state.evidences], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (packet_dir / "drafts.json").write_text(
        json.dumps([d.model_dump() for d in state.independent_drafts], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    if state.decision:
        (packet_dir / "decision.json").write_text(
            state.decision.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    handoff = """# HANDOFF — 会社エージェントで続ける

1. 社内資料を追加し、01 根拠書記で evidences を更新
2. 02–04 を再実行、または drafts.json をレビュー
3. 06 ジャッジ → 社内PPTテンプレを添付して 07
"""
    (packet_dir / "HANDOFF.md").write_text(handoff, encoding="utf-8")