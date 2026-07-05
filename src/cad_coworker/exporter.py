"""STL export wrapper.

design.md 8 章準拠。MVP では STL のみ。STEP / 3MF は将来追加。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import cadquery as cq
from cadquery import cqgi

log = logging.getLogger(__name__)

DEFAULT_STL_TOLERANCE = 0.05


def export_stl(
    shape: cq.Shape | cq.Workplane,
    out_path: Path,
    *,
    tolerance: float = DEFAULT_STL_TOLERANCE,
) -> Path:
    """Write `shape` to `out_path` as binary STL. Returns the resolved path."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(shape, str(out_path), exportType="STL", tolerance=tolerance)
    log.info("exported STL: %s (%d bytes)", out_path, out_path.stat().st_size)
    return out_path


def build_and_export_stl(
    script_path: Path,
    params: dict[str, Any],
    out_path: Path,
    *,
    tolerance: float = DEFAULT_STL_TOLERANCE,
) -> Path:
    """Convenience: CQGI build → export_stl. Used by the /api/export endpoint."""
    source = script_path.read_text(encoding="utf-8")
    parsed = cqgi.parse(source)  # type: ignore[no-untyped-call]
    result = parsed.build(params)
    if not result.success:
        exc = result.exception
        raise RuntimeError(f"build failed: {type(exc).__name__}: {exc}")
    if not result.results:
        raise RuntimeError("script produced no show_object() result")
    shape = result.results[0].shape
    return export_stl(shape, out_path, tolerance=tolerance)
