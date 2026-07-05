"""Background CadQuery build worker.

T3.1 では「最新ジョブ 1 個だけ保持して順次実行」する骨組みのみを実装している。
実ビルド処理は T3.2 で `_execute` を差し替える。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import cadquery as cq
from cadquery import cqgi

from .models import MeshData

log = logging.getLogger(__name__)

Quality = Literal["draft", "high"]
NotifyType = Literal["accepted", "result", "error", "cancelled"]

# T5.4 で実測調整した値。
# - 旧: draft=0.5 / high=0.05（linear tolerance のみ）
# - linear tolerance だけでは OCP の角度分割が支配的になりほとんど効かないことを実機計測で確認。
#   linear と angular のペアで指定する。
# - 計測（DGX Spark / aarch64）:
#     sphere R=50  : draft 4ms (457 verts) / high 39ms (4066 verts)
#     enclosure 程度: draft 34ms (888 verts) / high 52ms (2568 verts)
#   どちらも目標（draft 1s / high 3s）に大きな余裕。
TOLERANCE: dict[Quality, tuple[float, float]] = {
    "draft": (0.5, 0.3),
    "high": (0.1, 0.1),
}

# ビルド 1 件のハードリミット。design.md 6.3 準拠（30 秒）。
DEFAULT_BUILD_TIMEOUT_SEC = 30.0


class BuildError(RuntimeError):
    """Raised when CQGI build fails or yields no usable shape."""


class BuildTimeoutError(BuildError):
    """Raised when a single build exceeds the configured timeout."""


# 後方互換用エイリアス（テストや外部利用での旧名）。
BuildTimeout = BuildTimeoutError


def build(
    script_path: Path, params: dict[str, Any], quality: Quality = "draft"
) -> MeshData:
    """Run a CadQuery script via CQGI and tessellate the first result."""
    source = script_path.read_text(encoding="utf-8")
    parsed = cqgi.parse(source)  # type: ignore[no-untyped-call]
    result = parsed.build(params)
    if not result.success:
        exc = result.exception
        raise BuildError(f"{type(exc).__name__}: {exc}" if exc else "build failed")
    if not result.results:
        raise BuildError("script produced no show_object() result")

    shape = result.results[0].shape
    if isinstance(shape, cq.Workplane):
        shape = shape.val()

    linear, angular = TOLERANCE[quality]
    return _shape_to_mesh(shape, linear, angular)


def _shape_to_mesh(
    shape: cq.Shape, tolerance: float, angular_tolerance: float = 0.1
) -> MeshData:
    """OCP tessellation → flat-shaded mesh (no vertex sharing)."""
    verts, tris = shape.tessellate(tolerance, angular_tolerance)

    vertices: list[float] = []
    indices: list[int] = []
    normals: list[float] = []
    bbox_min = [float("inf")] * 3
    bbox_max = [float("-inf")] * 3

    for i, j, k in tris:
        a, b, c = verts[i], verts[j], verts[k]
        # 面法線（外積）
        ux, uy, uz = b.x - a.x, b.y - a.y, b.z - a.z
        vx, vy, vz = c.x - a.x, c.y - a.y, c.z - a.z
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        n_len = (nx * nx + ny * ny + nz * nz) ** 0.5
        if n_len > 0:
            nx, ny, nz = nx / n_len, ny / n_len, nz / n_len

        for v in (a, b, c):
            base = len(vertices) // 3
            vertices.extend([v.x, v.y, v.z])
            normals.extend([nx, ny, nz])
            indices.append(base)
            for axis, val in enumerate((v.x, v.y, v.z)):
                if val < bbox_min[axis]:
                    bbox_min[axis] = val
                if val > bbox_max[axis]:
                    bbox_max[axis] = val

    if not vertices:  # 退化ケース
        bbox_min = [0.0, 0.0, 0.0]
        bbox_max = [0.0, 0.0, 0.0]

    return MeshData(
        vertices=vertices,
        indices=indices,
        normals=normals,
        bbox={"min": bbox_min, "max": bbox_max},
    )


@dataclass
class BuildJob:
    """Single build request flowing through the worker."""

    request_id: str
    script_path: Path | None
    params: dict[str, Any]
    quality: Quality = "draft"
    # 通知用キュー: ジョブのライフサイクル中に accepted / result / error / cancelled を put する。
    notify: asyncio.Queue[dict[str, Any]] = field(default_factory=asyncio.Queue)


class BuildWorker:
    """In-process build worker with `latest-only` semantics.

    `submit()` するたびに保持中ジョブを破棄し、最新の 1 件だけを実行する。
    実行中ジョブは中断しない（OCC 側を停められないため）。
    """

    def __init__(self, *, build_timeout_sec: float = DEFAULT_BUILD_TIMEOUT_SEC) -> None:
        self._queue: asyncio.Queue[BuildJob] = asyncio.Queue(maxsize=1)
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._build_timeout_sec = build_timeout_sec

    async def start(self) -> None:
        if self._task is None:
            self._stop.clear()
            self._task = asyncio.create_task(self._run_loop(), name="build-worker")

    async def stop(self) -> None:
        self._stop.set()
        if self._task is not None:
            # キューに偽ジョブを入れて _run_loop を解放
            with contextlib.suppress(asyncio.QueueFull):
                self._queue.put_nowait(
                    BuildJob(request_id="__sentinel__", script_path=None, params={})
                )
            await self._task
            self._task = None

    async def submit(self, job: BuildJob) -> None:
        """Enqueue a job. If a queued (not yet running) job exists, cancel it."""
        # キュー満杯なら捨てる（実行待ちのみ。実行中は触れない）
        try:
            stale = self._queue.get_nowait()
        except asyncio.QueueEmpty:
            stale = None
        if stale is not None and stale.request_id != "__sentinel__":
            await stale.notify.put({"type": "cancelled", "request_id": stale.request_id})

        await job.notify.put({"type": "accepted", "request_id": job.request_id})
        await self._queue.put(job)

    async def _run_loop(self) -> None:
        while not self._stop.is_set():
            job = await self._queue.get()
            if self._stop.is_set() or job.request_id == "__sentinel__":
                break
            try:
                result = await self._execute(job)
                await job.notify.put(
                    {"type": "result", "request_id": job.request_id, "data": result}
                )
            except Exception as e:  # noqa: BLE001
                log.exception("build failed: %s", job.request_id)
                await job.notify.put(
                    {
                        "type": "error",
                        "request_id": job.request_id,
                        "message": f"{type(e).__name__}: {e}",
                        "traceback": traceback.format_exc(),
                    }
                )

    async def _execute(self, job: BuildJob) -> dict[str, Any]:
        """Run the actual CadQuery build (offloaded to a thread).

        `script_path` が None ならモック動作にフォールバック（T3.1 のテスト互換）。
        ビルドが `build_timeout_sec` を超えたら BuildTimeout を送出する。
        """
        if job.script_path is None:
            await asyncio.sleep(0)
            return {"echo": True, "params": dict(job.params), "quality": job.quality}

        loop = asyncio.get_running_loop()
        future = loop.run_in_executor(
            None, build, job.script_path, job.params, job.quality
        )
        try:
            mesh = await asyncio.wait_for(future, timeout=self._build_timeout_sec)
        except TimeoutError as e:
            # スレッド側の関数は止められないが（OCC は中断不可）、
            # 「諦めて次のジョブを受ける」design.md 6.3 の方針通り例外で抜ける。
            raise BuildTimeoutError(
                f"build exceeded {self._build_timeout_sec:.1f}s"
            ) from e
        return {"mesh": mesh.model_dump(), "quality": job.quality}
