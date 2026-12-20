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
    PptReviewReport,
    ReconcileReport,
    SlideDeck,
    Theme,
)
from src.config import MEMORY_PATH, MODELS
from src.json_util import extract_json
from src.llm_client import LLMClient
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


async def _debate_round(
    *,
    client: LLMClient,
    theme: Theme,
    evidences: list[Evidence],
    drafts_json: str,
    round_num: int,
    prior_rounds: list[DebateRound],
) -> DebateRound:
    critiques: list[Critique] = []
    prior = ""
    if prior_rounds:
        prior = json.dumps([r.model_dump() for r in prior_rounds], ensure_ascii=False)
    for role in ("proponent", "customer", "risk_auditor"):
        system = load_prompt("05_debate_review.md", role=role)
        extra = f"【凍結ドラフト】\n{drafts_json}\n\n【ラウンド】\n{round_num}/2\n"
        if prior:
            extra += f"【前ラウンドの討論】\n{prior}\n"
        user = _user_block(theme, evidences, extra=extra)
        raw = await client.complete(
            system=system,
            user=user,
            model=MODELS.standard,
            step=f"05_debate_r{round_num}",
        )
        payload = extract_json(raw)
        for c in payload.get("critiques", []):
            critiques.append(Critique.model_validate(c))
    return DebateRound(round_num=round_num, critiques=critiques)


async def run_pipeline(
    *,
    client: LLMClient,
    theme: Theme,
    source_text: str,
    out_dir: Path,
    debate_rounds: int | None = None,
    with_review: bool = False,
) -> DecisionState:
    max_rounds = debate_rounds if debate_rounds is not None else MODELS.max_debate_rounds
    max_rounds = min(max(1, max_rounds), 2)

    state = DecisionState(theme=theme)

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
    drafts_json = json.dumps([d.model_dump() for d in state.independent_drafts], ensure_ascii=False)

    debate_list: list[DebateRound] = []
    for r in range(1, max_rounds + 1):
        debate_list.append(
            await _debate_round(
                client=client,
                theme=theme,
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
    state.workflow_phase = "debated"

    sys07 = load_prompt("07_slide_mapper.md")
    user07 = f"【decision】\n{json.dumps(state.decision.model_dump(), ensure_ascii=False)}"
    raw07 = await client.complete(system=sys07, user=user07, model=MODELS.quick, step="07_slides")
    slide_raw = extract_json(raw07)
    state.slide_deck = SlideDeck.model_validate(slide_raw)

    if with_review:
        state = await run_ppt_review(client=client, state=state)
        state.workflow_phase = "audited"
    else:
        state.workflow_phase = "slides_done"

    state.meta.llm_calls = client.usage.calls
    state.meta.estimated_cost_usd = round(client.usage.estimated_cost_usd, 6)
    state.meta.temperature = MODELS.temperature
    state.meta.models = {
        "quick": MODELS.quick,
        "standard": MODELS.standard,
        "deep": MODELS.deep,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    save_run_state(state, out_dir)
    return state


async def run_ppt_review(*, client: LLMClient, state: DecisionState) -> DecisionState:
    if not state.decision or not state.slide_deck:
        raise ValueError("review requires decision and slide_deck")
    sys08 = load_prompt("08_ppt_reviewer.md")
    user08 = (
        f"【decision】\n{state.decision.model_dump_json()}\n\n"
        f"【slides】\n{state.slide_deck.model_dump_json()}\n"
    )
    raw08 = await client.complete(system=sys08, user=user08, model=MODELS.standard, step="08_review")
    state.ppt_review = PptReviewReport.model_validate(extract_json(raw08))
    return state


async def run_reconcile(
    *,
    client: LLMClient,
    state: DecisionState,
    revised_slides_text: str,
) -> DecisionState:
    if not state.decision:
        raise ValueError("reconcile requires decision")
    sys09 = load_prompt("09_reconciler.md")
    user09 = (
        f"【decision】\n{state.decision.model_dump_json()}\n\n"
        f"【evidences】\n{json.dumps([e.model_dump() for e in state.evidences], ensure_ascii=False)}\n\n"
        f"【修正後スライド文言】\n{revised_slides_text[:50_000]}\n"
    )
    raw09 = await client.complete(system=sys09, user=user09, model=MODELS.standard, step="09_reconcile")
    state.reconcile_report = ReconcileReport.model_validate(extract_json(raw09))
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
    if state.ppt_review:
        (packet_dir / "ppt_review.json").write_text(
            state.ppt_review.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    if state.reconcile_report:
        (packet_dir / "reconcile.json").write_text(
            state.reconcile_report.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    debate_note = f"{len(state.debate_rounds)}ラウンド" if state.debate_rounds else "未実施"
    handoff = f"""# HANDOFF — 会社エージェント（KG-01/09〜09/09）で続ける

## このパケット
- run_id: `{state.run_id}`
- 討論: {debate_note}
- バージョン: {state.packet_version}

## 標準手順
1. **KG-01** … 社内資料を足し evidences.json を更新
2. **KG-02/03/04** … 独立合議（別チャット・並列）
3. **KG-05** … 討論（最大2R。packet の debate を参照可）
4. **KG-06** … decision.json を確定
5. **KG-07** … 社内PPTテンプレを添付しスライド化
6. **KG-08**（任意）… 会議前レビュー → `ppt_review.json` 相当
7. **KG-09**（任意）… 会議後の修正スライドを整合検証

## 自宅CLIで済ませたステップ
- 01〜07 を `output/{state.run_id}/` に出力済み
- 会社では **02以降の差し替え** または **社内資料での01から再実行** を選択

## 雛形
`user_templates/handoff_user_message.md` をコピーし、各 JSON を貼り付けて送信。
"""
    (packet_dir / "HANDOFF.md").write_text(handoff, encoding="utf-8")