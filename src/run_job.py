from __future__ import annotations

from pathlib import Path

from schemas.state import new_run_id
from src.config import INPUT_DIR, OUTPUT_DIR
from src.ingest import parse_theme_md, read_sources
from src.llm_client import build_client
from src.pipeline import run_pipeline, write_packet
from src.pptx_builder import build_pptx
from src.state_io import save_run_state


async def execute_run(
    *,
    provider: str = "mock",
    run_id: str | None = None,
    debate_rounds: int = 2,
    with_review: bool = False,
    theme_path: Path | None = None,
    sources_dir: Path | None = None,
) -> tuple[Path, str]:
    """Run full pipeline; returns (run_dir, run_id)."""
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

    if state.slide_deck:
        build_pptx(state.slide_deck, run_dir / "proposal.pptx")

    write_packet(state, run_dir / "packet")
    save_run_state(state, run_dir)
    return run_dir, run_dir.name


def list_runs(limit: int = 20) -> list[dict]:
    if not OUTPUT_DIR.exists():
        return []
    rows: list[dict] = []
    for p in sorted(OUTPUT_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_dir() or not p.name.startswith("run_"):
            continue
        state_file = p / "state.json"
        verdict = ""
        if state_file.exists():
            try:
                import json

                data = json.loads(state_file.read_text(encoding="utf-8"))
                d = data.get("decision") or {}
                verdict = d.get("verdict", "")
            except Exception:
                verdict = ""
        rows.append(
            {
                "run_id": p.name,
                "mtime": p.stat().st_mtime,
                "has_pptx": (p / "proposal.pptx").exists(),
                "verdict": verdict,
            }
        )
        if len(rows) >= limit:
            break
    return rows