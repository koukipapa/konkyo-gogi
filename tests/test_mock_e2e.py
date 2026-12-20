import asyncio
from pathlib import Path

from schemas.state import Theme
from src.llm_client import MockLLMClient
from src.pipeline import run_pipeline
from src.pptx_builder import build_pptx


def test_mock_pipeline_e2e(tmp_path: Path) -> None:
    client = MockLLMClient()
    theme = Theme(question="テスト問い", constraints=["c1"], decision_deadline="2026-01-01", outline="骨子")
    state = asyncio.run(
        run_pipeline(
            client=client,
            theme=theme,
            source_text="サンプル資料",
            out_dir=tmp_path,
        )
    )
    assert state.decision is not None
    assert state.slide_deck is not None
    assert len(state.evidences) >= 1
    assert len(state.independent_drafts) == 3
    pptx = tmp_path / "proposal.pptx"
    build_pptx(state.slide_deck, pptx)
    assert pptx.exists()