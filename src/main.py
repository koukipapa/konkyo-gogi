from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from src.config import GEMINI_DIR, INPUT_DIR, OUTPUT_DIR, PROMPTS_DIR
from src.llm_client import build_client
from src.local_app import DEFAULT_PORT, HOST_BIND, run_server
from src.pipeline import run_ppt_review, run_reconcile, write_packet
from src.run_job import execute_run
from src.state_io import load_revised_slides_text, load_run_state, save_run_state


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
        "標準順序: 01 → 02,03,04（別チャット・並列）→ 05（最大2R）→ 06 → 07 （08,09は任意）",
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


def _resolve_provider(args: argparse.Namespace) -> str:
    if getattr(args, "mock", False):
        return "mock"
    if args.provider:
        return args.provider
    return "vertex"


def _resolve_run_dir(args: argparse.Namespace) -> Path:
    if not args.run_id:
        raise SystemExit("--run-id は必須です（output/ 以下のフォルダ名）")
    return OUTPUT_DIR / args.run_id


async def _run(args: argparse.Namespace) -> None:
    theme_path = Path(args.theme) if args.theme else INPUT_DIR / "theme.md"
    sources_dir = Path(args.sources) if args.sources else INPUT_DIR / "sources"
    run_dir, _run_id = await execute_run(
        provider=_resolve_provider(args),
        run_id=args.run_id,
        debate_rounds=args.debate_rounds,
        with_review=args.with_review,
        theme_path=theme_path,
        sources_dir=sources_dir,
    )
    from src.state_io import load_run_state

    print_path(run_dir, load_run_state(run_dir))


async def _review(args: argparse.Namespace) -> None:
    run_dir = _resolve_run_dir(args)
    state = load_run_state(run_dir)
    client = build_client(_resolve_provider(args))
    state = await run_ppt_review(client=client, state=state)
    state.meta.provider = _resolve_provider(args)
    state.meta.llm_calls = client.usage.calls
    state.meta.estimated_cost_usd = round(client.usage.estimated_cost_usd, 6)
    save_run_state(state, run_dir)
    write_packet(state, run_dir / "packet")
    print(f"Review saved: {run_dir / 'ppt_review.json'}")


async def _reconcile(args: argparse.Namespace) -> None:
    run_dir = _resolve_run_dir(args)
    state = load_run_state(run_dir)
    revised_path = Path(args.revised_slides) if args.revised_slides else None
    revised_text = load_revised_slides_text(revised_path, state)
    client = build_client(_resolve_provider(args))
    state = await run_reconcile(client=client, state=state, revised_slides_text=revised_text)
    state.meta.provider = _resolve_provider(args)
    state.meta.llm_calls = client.usage.calls
    state.meta.estimated_cost_usd = round(client.usage.estimated_cost_usd, 6)
    save_run_state(state, run_dir)
    write_packet(state, run_dir / "packet")
    print(f"Reconcile saved: {run_dir / 'reconcile.json'}")


def print_path(run_dir: Path, state) -> None:
    print(f"Done: {run_dir}")
    print(f"  debate_rounds: {len(state.debate_rounds)}")
    if state.ppt_review:
        print(f"  ppt_review.json: {len(state.ppt_review.reviews)} items")


def main() -> None:
    parser = argparse.ArgumentParser(prog="konkyo-gogi", description="根拠合議 KonkyoGogi v1.0 — 個人専用")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="01〜07 パイプライン（討論2R既定・--with-reviewで08）")
    run_p.add_argument("--mock", action="store_true", help="Use mock LLM")
    run_p.add_argument("--provider", choices=["mock", "vertex"], default=None)
    run_p.add_argument("--theme", type=str, default=None)
    run_p.add_argument("--sources", type=str, default=None)
    run_p.add_argument("--run-id", type=str, default=None)
    run_p.add_argument("--debate-rounds", type=int, choices=[1, 2], default=2)
    run_p.add_argument("--with-review", action="store_true", help="Run step 08 after slides")

    rev_p = sub.add_parser("review", help="08 プレゼン審査（既存 run）")
    rev_p.add_argument("--run-id", type=str, required=True)
    rev_p.add_argument("--mock", action="store_true")
    rev_p.add_argument("--provider", choices=["mock", "vertex"], default=None)

    rec_p = sub.add_parser("reconcile", help="09 会議後整合（既存 run）")
    rec_p.add_argument("--run-id", type=str, required=True)
    rec_p.add_argument(
        "--revised-slides",
        type=str,
        default=None,
        help="修正後スライド .txt / .json（省略時は slides.json）",
    )
    rec_p.add_argument("--mock", action="store_true")
    rec_p.add_argument("--provider", choices=["mock", "vertex"], default=None)

    sub.add_parser("sync-gemini", help="Copy prompts to gemini-enterprise/agents/")

    serve_p = sub.add_parser("serve", help="ローカル常駐UI（127.0.0.1 のみ）")
    serve_p.add_argument("--port", type=int, default=DEFAULT_PORT)
    serve_p.add_argument(
        "--host",
        type=str,
        default=HOST_BIND,
        help="通常は変更しない（LAN公開しない）",
    )
    serve_p.add_argument("--open", action="store_true", help="ブラウザを開く")

    args = parser.parse_args()
    if args.cmd == "sync-gemini":
        sync_gemini_prompts()
        return
    if args.cmd == "run":
        asyncio.run(_run(args))
        return
    if args.cmd == "review":
        asyncio.run(_review(args))
        return
    if args.cmd == "reconcile":
        asyncio.run(_reconcile(args))
        return
    if args.cmd == "serve":
        if args.host not in ("127.0.0.1", "localhost"):
            raise SystemExit("個人専用のため host は 127.0.0.1 のみ推奨です")
        if args.open:
            import webbrowser

            webbrowser.open(f"http://{args.host}:{args.port}/")
        print(f"KonkyoGogi local UI: http://{args.host}:{args.port}/ （Ctrl+C で停止）")
        run_server(host=args.host, port=args.port)
        return


if __name__ == "__main__":
    main()