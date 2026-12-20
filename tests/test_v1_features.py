import asyncio
from pathlib import Path

from schemas.state import Theme
from src.llm_client import MockLLMClient
from src.pipeline import run_pipeline, run_ppt_review, run_reconcile
from src.state_io import load_run_state, save_run_state


def test_debate_two_rounds(tmp_path: Path) -> None:
    client = MockLLMClient()
    theme = Theme(question="Q", constraints=[], decision_deadline="2026-01-01", outline="")
    state = asyncio.run(
        run_pipeline(
            client=client,
            theme=theme,
            source_text="資料",
            out_dir=tmp_path,
            debate_rounds=2,
        )
    )
    assert len(state.debate_rounds) == 2
    assert state.debate_rounds[0].round_num == 1
    assert state.debate_rounds[1].round_num == 2


def test_review_and_reconcile_commands(tmp_path: Path) -> None:
    client = MockLLMClient()
    theme = Theme(question="Q", constraints=[], decision_deadline="2026-01-01", outline="")
    state = asyncio.run(
        run_pipeline(
            client=client,
            theme=theme,
            source_text="資料",
            out_dir=tmp_path,
            debate_rounds=1,
            with_review=True,
        )
    )
    assert state.ppt_review is not None
    assert (tmp_path / "ppt_review.json").exists()

    state = asyncio.run(
        run_reconcile(
            client=client,
            state=state,
            revised_slides_text="スライド1: 結論テスト",
        )
    )
    save_run_state(state, tmp_path)
    loaded = load_run_state(tmp_path)
    assert loaded.reconcile_report is not None