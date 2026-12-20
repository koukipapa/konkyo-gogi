from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from src.config import GEMINI_DIR, INPUT_DIR, OUTPUT_DIR, PROMPTS_DIR, ROOT
from src.ingest import parse_theme_md, read_sources
from src.llm_client import build_client
from src.pipeline import run_pipeline, write_packet
from src.pptx_builder import build_pptx


def sync_gemini_prompts() -> None:
    GEMINI_DIR.mkdir(parents=True, exist_ok=True)
    agents = GEMINI_DIR / "agents"
    agents.mkdir(exist_ok=True)
    header = (
        "【共通ルール】\n"
        "- 出力は指示されたJSONのみ。説明文禁止。\n"
        "- 根拠ID(E01...)以外の事実を創作しない。\n"
        "- temperature=0想定。\n\n"
    )
    mapping = {
        "01_evidence_extractor.md": "A_evidence_system.txt",
        "02_proponent.md": "B1_proponent_system.txt",
        "03_customer.md": "B2_customer_system.txt",
        "04_risk_auditor.md": "B3_risk_system.txt",
        "05_debate_review.md": "C_debate_system.txt",
        "06_judge.md": "C_judge_system.txt",
        "07_slide_mapper.md": "D_slides_system.txt",
        "08_ppt_reviewer.md": "D_reviewer_system.txt",
        "09_reconciler.md": "D_reconciler_system.txt",
    }
    for src_name, dst_name in mapping.items():
        body = (PROMPTS_DIR / src_name).read_text(encoding="utf-8")
        (agents / dst_name).write_text(header + body, encoding="utf-8")
    export_prompt_bundle()
    print(f"Synced {len(mapping)} prompts to {agents}")


def export_prompt_bundle() -> Path:
    """メール・情シス依頼用: 9体分のシステムプロンプトを1ファイルに結合。"""
    agents = GEMINI_DIR / "agents"
    bundle_specs: list[tuple[str, str, str, str]] = [
        ("01", "KG-01/09｜根拠書記", "A_evidence_system.txt", "資料から evidences JSON"),
        ("02", "KG-02/09｜合議・推進", "B1_proponent_system.txt", "独立ドラフト（他案を見ない）"),
        ("03", "KG-03/09｜合議・顧客", "B2_customer_system.txt", "独立ドラフト（他案を見ない）"),
        ("04", "KG-04/09｜合議・リスク", "B3_risk_system.txt", "独立ドラフト（他案を見ない）"),
        ("05", "KG-05/09｜討論", "C_debate_system.txt", "凍結ドラフトをレビュー（視点ごとに実行）"),
        ("06", "KG-06/09｜最終判断", "C_judge_system.txt", "decision JSON"),
        ("07", "KG-07/09｜スライド化", "D_slides_system.txt", "6枚スライド JSON"),
        ("08", "KG-08/09｜プレゼン審査", "D_reviewer_system.txt", "会議前の任意レビュー"),
        ("09", "KG-09/09｜整合検証", "D_reconciler_system.txt", "会議後の微修正PPT照合"),
    ]
    out = GEMINI_DIR / "ALL_AGENTS_SYSTEM_PROMPTS_BUNDLE.txt"
    parts: list[str] = [
        "根拠合議 KonkyoGogi — Gemini Enterprise 用システムプロンプト一括",
        "各セクションを対応するエージェントの「システム指示」に1本ずつ貼り付けてください。",
        "命名一覧: gemini-enterprise/AGENT_NAMING.md",
        "",
        "標準順序: 01 → 02,03,04（別チャット・並列）→ 05 → 06 → 07 （08,09は任意）",
        "",
    ]
    for num, display, filename, note in bundle_specs:
        path = agents / filename
        body = path.read_text(encoding="utf-8") if path.exists() else "(未生成: sync-gemini を実行)"
        parts.append("=" * 72)
        parts.append(f"### {num} / 09  エージェント表示名: {display}")
        parts.append(f"### ファイル: agents/{filename}")
        parts.append(f"### 用途: {note}")
        parts.append("=" * 72)
        parts.append(body.strip())
        parts.append("")
    out.write_text("\n".join(parts), encoding="utf-8")
    print(f"Wrote bundle: {out}")
    return out


async def _run(args: argparse.Namespace) -> None:
    theme_path = Path(args.theme) if args.theme else INPUT_DIR / "theme.md"
    sources_dir = Path(args.sources) if args.sources else INPUT_DIR / "sources"
    theme = parse_theme_md(theme_path)
    source_text = read_sources(sources_dir)
    if theme.outline and not source_text:
        source_text = f"（骨子のみ）\n{theme.outline}"

    client = build_client(args.provider)
    run_dir = OUTPUT_DIR / (args.run_id or "")
    if not args.run_id:
        from schemas.state import new_run_id

        run_dir = OUTPUT_DIR / new_run_id()

    state = await run_pipeline(
        client=client,
        theme=theme,
        source_text=source_text,
        out_dir=run_dir,
    )
    state.meta.provider = args.provider

    if state.slide_deck:
        pptx_path = run_dir / "proposal.pptx"
        build_pptx(state.slide_deck, pptx_path)

    packet_dir = run_dir / "packet"
    write_packet(state, packet_dir)

    (run_dir / "state.json").write_text(
        state.model_dump_json(indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Done: {run_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="konkyo-gogi", description="根拠合議 KonkyoGogi")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="Run full pipeline")
    run_p.add_argument("--mock", action="store_true", help="Use mock LLM")
    run_p.add_argument("--provider", choices=["mock", "vertex"], default=None)
    run_p.add_argument("--theme", type=str, default=None)
    run_p.add_argument("--sources", type=str, default=None)
    run_p.add_argument("--run-id", type=str, default=None)

    sub.add_parser("sync-gemini", help="Copy prompts to gemini-enterprise/agents/")

    args = parser.parse_args()
    if args.cmd == "sync-gemini":
        sync_gemini_prompts()
        return
    if args.cmd == "run":
        if args.provider is None:
            args.provider = "mock" if args.mock else "vertex"
        if args.mock:
            args.provider = "mock"
        asyncio.run(_run(args))
        return


if __name__ == "__main__":
    main()