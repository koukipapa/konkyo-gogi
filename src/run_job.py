from __future__ import annotations

import json
from pathlib import Path

from pydantic import TypeAdapter

from schemas.state import DecisionState, IndependentDraft, Theme, new_run_id
from src.config import INPUT_DIR, OUTPUT_DIR
from src.ingest import parse_theme_md, read_sources, theme_to_md
from src.llm_client import build_client
from src.pipeline import run_pipeline, write_packet
from src.pipeline_phases import (
    apply_amended_drafts,
    run_audit_finalize,
    run_build_slides,
    run_debate_and_judge,
    run_prepare_freeze,
)
from src.pptx_builder import build_pptx
from src.state_io import load_run_state, save_run_state


def save_input_theme(theme: Theme) -> None:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    (INPUT_DIR / "theme.md").write_text(theme_to_md(theme), encoding="utf-8")


def save_uploaded_sources(files: list[tuple[str, bytes]]) -> list[str]:
    sources = INPUT_DIR / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    for name, data in files:
        safe = Path(name).name
        if not safe or safe.startswith("."):
            continue
        path = sources / safe
        path.write_bytes(data)
        saved.append(safe)
    return saved


def read_input_snapshot() -> dict:
    theme_path = INPUT_DIR / "theme.md"
    theme = parse_theme_md(theme_path) if theme_path.exists() else Theme(question="", outline="")
    sources_dir = INPUT_DIR / "sources"
    files: list[str] = []
    if sources_dir.exists():
        files = sorted(p.name for p in sources_dir.iterdir() if p.is_file())
    return {
        "theme": theme.model_dump(),
        "source_files": files,
    }


async def execute_run(
    *,
    provider: str = "mock",
    run_id: str | None = None,
    debate_rounds: int = 2,
    with_review: bool = False,
    theme_path: Path | None = None,
    sources_dir: Path | None = None,
) -> tuple[Path, str]:
    """一括実行（CLI 用）。"""
    theme_path = theme_path or INPUT_DIR / "theme.md"
    sources_dir = sources_dir or INPUT_DIR / "sources"
    theme = parse_theme_md(theme_path)
    source_text = read_sources(sources_dir)
    if theme.outline and not source_text:
        source_text = f"（骨子のみ）\n{theme.outline}"

    run_dir = OUTPUT_DIR / (run_id or new_run_id())
    client = build_client(provider)

    state = await run_pipeline(
        client=client,
        theme=theme,
        source_text=source_text,
        out_dir=run_dir,
        debate_rounds=debate_rounds,
        with_review=with_review,
    )
    state.run_id = run_dir.name
    state.meta.provider = provider
    state.workflow_phase = "audited" if with_review else "slides_done"

    if state.slide_deck and not with_review:
        build_pptx(state.slide_deck, run_dir / "proposal.pptx")
    elif state.slide_deck:
        build_pptx(state.slide_deck, run_dir / "proposal.pptx")

    write_packet(state, run_dir / "packet")
    save_run_state(state, run_dir)
    return run_dir, run_dir.name


async def execute_prepare(
    *, provider: str, theme: Theme, source_text: str, run_id: str | None = None
) -> tuple[Path, str]:
    run_dir = OUTPUT_DIR / (run_id or new_run_id())
    client = build_client(provider)
    state = await run_prepare_freeze(
        client=client,
        theme=theme,
        source_text=source_text,
        out_dir=run_dir,
        run_id=run_dir.name,
    )
    state.meta.provider = provider
    write_packet(state, run_dir / "packet")
    save_run_state(state, run_dir)
    return run_dir, run_dir.name


async def execute_debate(
    *, provider: str, run_id: str, debate_rounds: int = 2, reset_prior: bool = False
) -> DecisionState:
    run_dir = OUTPUT_DIR / run_id
    state = load_run_state(run_dir)
    client = build_client(provider)
    state = await run_debate_and_judge(
        client=client,
        state=state,
        out_dir=run_dir,
        debate_rounds=debate_rounds,
        reset_prior=reset_prior,
    )
    state.meta.provider = provider
    write_packet(state, run_dir / "packet")
    save_run_state(state, run_dir)
    return state


async def execute_slides(*, provider: str, run_id: str) -> DecisionState:
    run_dir = OUTPUT_DIR / run_id
    state = load_run_state(run_dir)
    client = build_client(provider)
    state = await run_build_slides(client=client, state=state, out_dir=run_dir)
    build_pptx(state.slide_deck, run_dir / "proposal.pptx")
    state.meta.provider = provider
    write_packet(state, run_dir / "packet")
    save_run_state(state, run_dir)
    return state


async def execute_audit(*, provider: str, run_id: str) -> DecisionState:
    run_dir = OUTPUT_DIR / run_id
    state = load_run_state(run_dir)
    client = build_client(provider)
    state = await run_audit_finalize(client=client, state=state, out_dir=run_dir)
    state.meta.provider = provider
    write_packet(state, run_dir / "packet")
    save_run_state(state, run_dir)
    return state


def apply_amended_drafts_json(run_id: str, raw_json: str) -> None:
    run_dir = OUTPUT_DIR / run_id
    drafts = TypeAdapter(list[IndependentDraft]).validate_python(json.loads(raw_json))
    state = load_run_state(run_dir)
    apply_amended_drafts(state, drafts, run_dir)
    state.workflow_phase = "frozen"
    state.debate_rounds = []
    state.decision = None
    state.slide_deck = None
    state.ppt_review = None
    save_run_state(state, run_dir)


def run_detail(run_id: str) -> dict:
    run_dir = OUTPUT_DIR / run_id
    if not run_dir.is_dir():
        raise FileNotFoundError(run_id)
    state = load_run_state(run_dir)
    return {
        "run_id": run_id,
        "workflow_phase": state.workflow_phase,
        "theme": state.theme.model_dump(),
        "evidences": [e.model_dump() for e in state.evidences],
        "frozen_drafts": [d.model_dump() for d in state.independent_drafts],
        "debate_rounds": [r.model_dump() for r in state.debate_rounds],
        "decision": state.decision.model_dump() if state.decision else None,
        "ppt_review": state.ppt_review.model_dump() if state.ppt_review else None,
        "has_pptx": (run_dir / "proposal.pptx").exists(),
        "debate_summary_md": (run_dir / "debate_summary.md").read_text(encoding="utf-8")
        if (run_dir / "debate_summary.md").exists()
        else None,
    }


def list_runs(limit: int = 20) -> list[dict]:
    if not OUTPUT_DIR.exists():
        return []
    rows: list[dict] = []
    for p in sorted(OUTPUT_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_dir() or not p.name.startswith("run_"):
            continue
        phase = ""
        verdict = ""
        state_file = p / "state.json"
        if state_file.exists():
            try:
                data = json.loads(state_file.read_text(encoding="utf-8"))
                phase = data.get("workflow_phase", "")
                d = data.get("decision") or {}
                verdict = d.get("verdict", "")
            except Exception:
                pass
        rows.append(
            {
                "run_id": p.name,
                "mtime": p.stat().st_mtime,
                "has_pptx": (p / "proposal.pptx").exists(),
                "verdict": verdict,
                "workflow_phase": phase,
            }
        )
        if len(rows) >= limit:
            break
    return rows