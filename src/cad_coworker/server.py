"""FastAPI application for cad-coworker."""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import tempfile
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from .adapters import mesh_to_three_cad_viewer
from .cache import MeshCache, make_key
from .exporter import DEFAULT_STL_TOLERANCE, build_and_export_stl
from .models import BuildRequest, MeshData, ParamValue, ScriptInfo
from .parser import parse_script, update_script_params
from .worker import BuildJob, BuildWorker

log = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).parent / "frontend"
DEFAULT_SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "examples"

# `CAD_COWORKER_SCRIPTS_DIR` 環境変数で上書き可（__main__ から CLI で渡す）
SCRIPTS_DIR = Path(
    os.environ.get("CAD_COWORKER_SCRIPTS_DIR", str(DEFAULT_SCRIPTS_DIR))
).resolve()
DEV_MODE = os.environ.get("CAD_COWORKER_DEV") == "1"

mesh_cache = MeshCache()
worker = BuildWorker()
# script id → 直近観測した mtime（mesh cache の invalidate トリガ用）
_script_mtime: dict[str, float] = {}

# STL ダウンロード token → (path, expires_at)。プロセス再起動で消える。
DOWNLOAD_TTL_SEC = 300.0  # 5 分
_download_tokens: dict[str, tuple[Path, float]] = {}


class ExportRequest(BaseModel):
    script_id: str
    params: dict[str, ParamValue]
    format: str = "stl"


class ExportResponse(BaseModel):
    filename: str
    size: int
    download_url: str


class SaveRequest(BaseModel):
    script_id: str
    params: dict[str, ParamValue]


class SaveResponse(BaseModel):
    script_id: str
    updated: list[str]
    path: str


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await worker.start()
    try:
        yield
    finally:
        await worker.stop()


app = FastAPI(title="cad-coworker", version="0.1.0", lifespan=lifespan)


def _resolve_script_path(script_id: str) -> Path:
    """`script_id` から安全にパスを解決する。Path traversal を防ぐ。"""
    p = (SCRIPTS_DIR / f"{script_id}.py").resolve()
    try:
        p.relative_to(SCRIPTS_DIR)
    except ValueError as e:
        raise HTTPException(status_code=404, detail="script not found") from e
    if not p.is_file():
        raise HTTPException(status_code=404, detail="script not found")
    return p


def _check_mtime_and_invalidate(script_id: str, path: Path) -> None:
    """スクリプトの mtime が変わっていたらキャッシュを破棄して記録更新。"""
    mtime = path.stat().st_mtime
    if _script_mtime.get(script_id) != mtime:
        if script_id in _script_mtime:
            removed = mesh_cache.invalidate(script_id)
            if removed:
                log.info("invalidated %d cache entries for %s", removed, script_id)
        _script_mtime[script_id] = mtime


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/scripts")
def list_scripts() -> list[ScriptInfo]:
    """Scripts ディレクトリ直下の `.py` を一覧。中身は parse しない（軽量）。"""
    if not SCRIPTS_DIR.is_dir():
        return []
    items: list[ScriptInfo] = []
    for p in sorted(SCRIPTS_DIR.glob("*.py")):
        items.append(ScriptInfo(id=p.stem, name=p.stem, path=str(p)))
    return items


@app.get("/api/scripts/{script_id}/params")
def get_script_params(script_id: str) -> dict[str, Any]:
    path = _resolve_script_path(script_id)
    _check_mtime_and_invalidate(script_id, path)
    params, info = parse_script(path)
    return {
        "info": info.model_dump(),
        "params": [p.model_dump() for p in params],
    }


# ---- パラメータ上書き保存 ----


@app.post("/api/save", response_model=SaveResponse)
async def save_params_endpoint(req: SaveRequest) -> SaveResponse:
    """現在のパラメータ値で元スクリプトの .py を上書き保存する。"""
    path = _resolve_script_path(req.script_id)
    loop = asyncio.get_running_loop()
    try:
        updated = await loop.run_in_executor(
            None, lambda: update_script_params(path, dict(req.params))
        )
    except SyntaxError as e:
        raise HTTPException(status_code=400, detail=f"cannot parse script: {e}") from e
    except OSError as e:
        log.exception("save failed: %s", req.script_id)
        raise HTTPException(status_code=500, detail=f"save failed: {e}") from e
    # 書き換えで mtime が変わるので次回リクエストで cache が無効化される
    return SaveResponse(script_id=req.script_id, updated=updated, path=str(path))


# ---- STL export ----


def _purge_expired_tokens() -> None:
    now = time.time()
    expired = [tok for tok, (_, exp) in _download_tokens.items() if exp <= now]
    for tok in expired:
        path, _ = _download_tokens.pop(tok)
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.warning("failed to unlink expired download: %s", path)


@app.post("/api/export", response_model=ExportResponse)
async def export_stl_endpoint(req: ExportRequest) -> ExportResponse:
    if req.format.lower() != "stl":
        raise HTTPException(status_code=400, detail="only 'stl' is supported in MVP")
    path = _resolve_script_path(req.script_id)
    _purge_expired_tokens()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{req.script_id}_{ts}.stl"
    out_dir = Path(tempfile.gettempdir()) / "cad-coworker-exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / filename

    loop = asyncio.get_running_loop()
    try:
        await loop.run_in_executor(
            None,
            lambda: build_and_export_stl(path, dict(req.params), out_path,
                                         tolerance=DEFAULT_STL_TOLERANCE),
        )
    except Exception as e:  # noqa: BLE001
        log.exception("export failed: %s", req.script_id)
        raise HTTPException(status_code=500, detail=f"export failed: {e}") from e

    token = secrets.token_urlsafe(16)
    _download_tokens[token] = (out_path, time.time() + DOWNLOAD_TTL_SEC)
    return ExportResponse(
        filename=filename,
        size=out_path.stat().st_size,
        download_url=f"/api/download/{token}",
    )


@app.get("/api/download/{token}")
def download(token: str) -> FileResponse:
    _purge_expired_tokens()
    entry = _download_tokens.get(token)
    if entry is None:
        raise HTTPException(status_code=404, detail="token expired or not found")
    path, _ = entry
    if not path.is_file():
        _download_tokens.pop(token, None)
        raise HTTPException(status_code=404, detail="file no longer exists")
    return FileResponse(path, media_type="application/sla", filename=path.name)


# ---- WebSocket: /ws/build ----


@app.websocket("/ws/build")
async def ws_build(ws: WebSocket) -> None:
    await ws.accept()
    pending: set[asyncio.Task[None]] = set()
    try:
        while True:
            data = await ws.receive_json()
            try:
                req = BuildRequest.model_validate(data)
            except ValidationError as e:
                await ws.send_json(
                    {
                        "type": "error",
                        "request_id": data.get("request_id", ""),
                        "message": f"invalid request: {e.errors()[:3]}",
                    }
                )
                continue

            try:
                path = _resolve_script_path(req.script_id)
            except HTTPException:
                await ws.send_json(
                    {
                        "type": "error",
                        "request_id": req.request_id,
                        "message": f"script not found: {req.script_id}",
                    }
                )
                continue

            _check_mtime_and_invalidate(req.script_id, path)
            cache_key = make_key(req.script_id, req.params, req.quality)
            cached = mesh_cache.get(cache_key)

            if cached is not None:
                await ws.send_json({"type": "accepted", "request_id": req.request_id})
                await ws.send_json(
                    {
                        "type": "result",
                        "request_id": req.request_id,
                        "mesh": mesh_to_three_cad_viewer(cached, name=req.script_id),
                        "elapsed_ms": 0,
                        "cache_hit": True,
                    }
                )
                continue

            job = BuildJob(
                request_id=req.request_id,
                script_path=path,
                params=dict(req.params),
                quality=req.quality,
            )
            await worker.submit(job)
            t = asyncio.create_task(_relay(ws, job, cache_key, req.script_id))
            pending.add(t)
            t.add_done_callback(pending.discard)
    except WebSocketDisconnect:
        pass
    finally:
        for t in pending:
            t.cancel()


async def _relay(
    ws: WebSocket, job: BuildJob, cache_key: str, script_id: str
) -> None:
    """worker からの notify を WS フォーマットに変換して送信する。"""
    start = time.monotonic()
    try:
        while True:
            msg = await job.notify.get()
            mtype = msg["type"]
            if mtype == "accepted":
                await ws.send_json({"type": "accepted", "request_id": job.request_id})
            elif mtype == "cancelled":
                await ws.send_json(
                    {"type": "cancelled", "request_id": job.request_id}
                )
                return
            elif mtype == "error":
                payload: dict[str, Any] = {
                    "type": "error",
                    "request_id": job.request_id,
                    "message": msg.get("message", "build failed"),
                }
                if DEV_MODE and msg.get("traceback"):
                    payload["traceback"] = msg["traceback"]
                await ws.send_json(payload)
                return
            elif mtype == "result":
                mesh = MeshData.model_validate(msg["data"]["mesh"])
                mesh_cache.put(cache_key, mesh)
                elapsed = int((time.monotonic() - start) * 1000)
                await ws.send_json(
                    {
                        "type": "result",
                        "request_id": job.request_id,
                        "mesh": mesh_to_three_cad_viewer(mesh, name=script_id),
                        "elapsed_ms": elapsed,
                        "cache_hit": False,
                    }
                )
                return
    except WebSocketDisconnect:
        return


# 静的配信は /api/* より後ろにマウントする。
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
