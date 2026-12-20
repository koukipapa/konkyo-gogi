"""KonkyoGogi 個人専用ローカルUI — 127.0.0.1 のみ。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from schemas.state import Theme
from src.config import INPUT_DIR, OUTPUT_DIR, ROOT
from src.ingest import read_sources
from src.run_job import (
    apply_amended_drafts_json,
    execute_audit,
    execute_debate,
    execute_prepare,
    execute_run,
    execute_slides,
    list_runs,
    read_input_snapshot,
    run_detail,
    save_input_theme,
    save_uploaded_sources,
)

HOST_BIND = "127.0.0.1"
DEFAULT_PORT = 18765

app = FastAPI(title="KonkyoGogi Local", docs_url=None, redoc_url=None)


@dataclass
class JobState:
    status: str = "idle"
    run_id: str | None = None
    message: str = ""
    error: str | None = None
    step: str = ""


_job = JobState()
_lock = asyncio.Lock()


class ProviderBody(BaseModel):
    provider: Literal["mock", "vertex"] = "mock"
    debate_rounds: int = Field(default=2, ge=1, le=2)


class RediscussBody(ProviderBody):
    amended_json: str


def _safe_output_file(run_id: str, name: str) -> Path:
    if not run_id.startswith("run_") or ".." in run_id or "/" in run_id:
        raise HTTPException(400, "invalid run_id")
    allowed = {
        "proposal.pptx",
        "decision.json",
        "state.json",
        "slides.json",
        "ppt_review.json",
        "reconcile.json",
        "frozen_drafts.json",
        "drafts_amended.json",
        "debate_summary.md",
    }
    if name not in allowed and not name.startswith("packet/"):
        raise HTTPException(400, "file not allowed")
    path = OUTPUT_DIR / run_id / name
    if "packet/" in name:
        sub = name.split("/", 1)[1]
        if ".." in sub:
            raise HTTPException(400, "invalid path")
        path = OUTPUT_DIR / run_id / "packet" / sub
    path = path.resolve()
    if not str(path).startswith(str(OUTPUT_DIR.resolve())):
        raise HTTPException(403, "forbidden")
    if not path.is_file():
        raise HTTPException(404, "not found")
    return path


async def _run_locked(label: str, coro):
    if _job.status == "running":
        raise HTTPException(409, "すでに実行中です")
    async with _lock:
        _job.status = "running"
        _job.message = label
        _job.error = None
        _job.step = label
        try:
            result = await coro
            _job.status = "done"
            return result
        except Exception as e:
            _job.status = "error"
            _job.error = str(e)
            _job.message = "エラー"
            raise HTTPException(500, str(e)) from e


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return (ROOT / "src" / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/api/status")
async def api_status() -> dict[str, Any]:
    return {
        "status": _job.status,
        "run_id": _job.run_id,
        "message": _job.message,
        "error": _job.error,
        "step": _job.step,
        "input_theme": str(INPUT_DIR / "theme.md"),
        "output_dir": str(OUTPUT_DIR),
    }


@app.get("/api/input")
async def api_get_input() -> dict[str, Any]:
    return read_input_snapshot()


@app.post("/api/input")
async def api_save_input(
    question: str = Form(""),
    constraints: str = Form(""),
    deadline: str = Form(""),
    outline: str = Form(""),
    files: list[UploadFile] = File(default=[]),
) -> dict[str, Any]:
    cons = [ln.strip() for ln in constraints.splitlines() if ln.strip()]
    theme = Theme(
        question=question.strip() or "（問い未入力）",
        constraints=cons,
        decision_deadline=deadline.strip(),
        outline=outline.strip(),
    )
    save_input_theme(theme)
    uploads: list[tuple[str, bytes]] = []
    for f in files:
        if f.filename:
            uploads.append((f.filename, await f.read()))
    saved = save_uploaded_sources(uploads) if uploads else []
    return {"ok": True, "theme": theme.model_dump(), "uploaded": saved}


@app.get("/api/runs")
async def api_runs() -> dict[str, Any]:
    return {"runs": list_runs()}


@app.get("/api/runs/{run_id}")
async def api_run_detail(run_id: str) -> dict[str, Any]:
    try:
        return run_detail(run_id)
    except FileNotFoundError:
        raise HTTPException(404, "run not found") from None


@app.post("/api/workflow/prepare")
async def api_prepare(body: ProviderBody) -> dict[str, Any]:
    snap = read_input_snapshot()
    theme = Theme.model_validate(snap["theme"])
    source_text = read_sources(INPUT_DIR / "sources")
    if theme.outline and not source_text:
        source_text = f"（骨子のみ）\n{theme.outline}"
    if not theme.outline.strip() and not source_text.strip():
        raise HTTPException(400, "骨子または資料を入力してください")

    async def work():
        run_dir, rid = await execute_prepare(
            provider=body.provider,
            theme=theme,
            source_text=source_text,
        )
        _job.run_id = rid
        _job.message = f"凍結完了: {rid}"
        return {"run_id": rid, "path": str(run_dir), "workflow_phase": "frozen"}

    return await _run_locked("① 根拠抽出 → 企画案生成 → 凍結…", work())


@app.post("/api/workflow/{run_id}/debate")
async def api_debate(run_id: str, body: ProviderBody) -> dict[str, Any]:
    async def work():
        state = await execute_debate(
            provider=body.provider,
            run_id=run_id,
            debate_rounds=body.debate_rounds,
            reset_prior=False,
        )
        _job.run_id = run_id
        _job.message = f"討論完了: {run_id}"
        return {"run_id": run_id, "workflow_phase": state.workflow_phase}

    return await _run_locked("② 凍結案に基づく討論・ジャッジ…", work())


@app.post("/api/workflow/{run_id}/rediscuss")
async def api_rediscuss(run_id: str, body: RediscussBody) -> dict[str, Any]:
    async def work():
        apply_amended_drafts_json(run_id, body.amended_json)
        state = await execute_debate(
            provider=body.provider,
            run_id=run_id,
            debate_rounds=body.debate_rounds,
            reset_prior=True,
        )
        _job.run_id = run_id
        _job.message = f"再討論完了: {run_id}"
        return {"run_id": run_id, "workflow_phase": state.workflow_phase}

    return await _run_locked("③ 手修正反映 → 再討論…", work())


@app.post("/api/workflow/{run_id}/finalize")
async def api_finalize(run_id: str, body: ProviderBody) -> dict[str, Any]:
    async def work():
        state = await execute_slides(provider=body.provider, run_id=run_id)
        _job.run_id = run_id
        _job.message = f"スライド草案作成: {run_id}"
        return {"run_id": run_id, "workflow_phase": state.workflow_phase}

    return await _run_locked("④ 判断からスライド草案…", work())


@app.post("/api/workflow/{run_id}/audit")
async def api_audit(run_id: str, body: ProviderBody) -> dict[str, Any]:
    async def work():
        state = await execute_audit(provider=body.provider, run_id=run_id)
        _job.run_id = run_id
        _job.message = f"監査完了・PPTX確定: {run_id}"
        return {"run_id": run_id, "workflow_phase": state.workflow_phase}

    return await _run_locked("⑤ 08監査 → 完成資料…", work())


@app.post("/api/run")
async def api_run_full(body: ProviderBody) -> dict[str, Any]:
    """一括実行（従来どおり・確認用）。"""
    async def work():
        run_dir, rid = await execute_run(provider=body.provider, debate_rounds=body.debate_rounds)
        _job.run_id = rid
        _job.message = f"一括完了: {run_dir}"
        return {"run_id": rid, "path": str(run_dir)}

    return await _run_locked("一括パイプライン実行中…", work())


@app.get("/files/{run_id}/{file_path:path}")
async def download_file(run_id: str, file_path: str) -> FileResponse:
    path = _safe_output_file(run_id, file_path)
    return FileResponse(path, filename=path.name)


def run_server(host: str = HOST_BIND, port: int = DEFAULT_PORT) -> None:
    import uvicorn

    uvicorn.run(
        "src.local_app:app",
        host=host,
        port=port,
        reload=False,
        log_level="info",
    )