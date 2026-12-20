from __future__ import annotations

import json
from pathlib import Path

from schemas.state import DecisionState


def load_run_state(run_dir: Path) -> DecisionState:
    path = run_dir / "state.json"
    if not path.exists():
        raise FileNotFoundError(f"Missing state.json in {run_dir}")
    return DecisionState.model_validate_json(path.read_text(encoding="utf-8"))


def save_run_state(state: DecisionState, run_dir: Path) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "state.json").write_text(
        state.model_dump_json(indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if state.decision:
        (run_dir / "decision.json").write_text(
            state.decision.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    if state.slide_deck:
        (run_dir / "slides.json").write_text(
            state.slide_deck.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    if state.ppt_review:
        (run_dir / "ppt_review.json").write_text(
            state.ppt_review.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    if state.reconcile_report:
        (run_dir / "reconcile.json").write_text(
            state.reconcile_report.model_dump_json(indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


def slides_text_from_deck(state: DecisionState) -> str:
    if not state.slide_deck:
        return ""
    lines: list[str] = []
    for s in state.slide_deck.slides:
        lines.append(f"## スライド{s.slide_num}: {s.title}")
        for b in s.bullets:
            lines.append(f"- {b}")
    return "\n".join(lines)


def load_revised_slides_text(path: Path | None, state: DecisionState) -> str:
    if path is None:
        return slides_text_from_deck(state)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        from schemas.state import SlideDeck

        deck = SlideDeck.model_validate(json.loads(text))
        return slides_text_from_deck(state.model_copy(update={"slide_deck": deck}))
    return text