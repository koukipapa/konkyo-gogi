"""KonkyoGogi 個人専用ローカルUI — 127.0.0.1 のみ。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from src.config import INPUT_DIR, OUTPUT_DIR, ROOT
from src.run_job import execute_run, list_runs

HOST_BIND = "127.0.0.1"
DEFAULT_PORT = 18765

app = FastAPI(title="KonkyoGogi Local", docs_url=None, redoc_url=None)


@dataclass
class JobState:
    status: str = "idle"
    run_id: str | None = None
    message: str = ""
    error: str | None = None


_job = JobState()
_lock = asyncio.Lock()


class RunRequest(BaseModel):
    provider: Literal["mock", "vertex"] = "mock"
    debate_rounds: int = Field(default=2, ge=1, le=2)
    with_review: bool = False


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
        "input_theme": str(INPUT_DIR / "theme.md"),
        "output_dir": str(OUTPUT_DIR),
    }


@app.get("/api/runs")
async def api_runs() -> dict[str, Any]:
    return {"runs": list_runs()}


@app.post("/api/run")
async def api_run(body: RunRequest) -> dict[str, Any]:
    if _job.status == "running":
        raise HTTPException(409, "すでに実行中です")
    async with _lock:
        _job.status = "running"
        _job.run_id = None
        _job.message = "パイプライン実行中…"
        _job.error = None
        try:
            run_dir, run_id = await execute_run(
                provider=body.provider,
                debate_rounds=body.debate_rounds,
                with_review=body.with_review,
            )
            _job.status = "done"
            _job.run_id = run_id
            _job.message = f"完了: {run_dir}"
            return {"ok": True, "run_id": run_id, "path": str(run_dir)}
        except Exception as e:
            _job.status = "error"
            _job.error = str(e)
            _job.message = "エラー"
            raise HTTPException(500, str(e)) from e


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