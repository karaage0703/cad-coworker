"""Tests for cad_coworker.exporter (T6.1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cad_coworker.exporter import build_and_export_stl, export_stl

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_export_stl_writes_binary_file(tmp_path: Path) -> None:
    import cadquery as cq

    box = cq.Workplane("XY").box(20, 10, 5)
    out = tmp_path / "box.stl"
    written = export_stl(box, out)
    assert written == out
    assert out.exists()
    assert out.stat().st_size > 80  # 最低でも STL ヘッダ 80B


def test_build_and_export_stl_for_simple_box(tmp_path: Path) -> None:
    out = tmp_path / "simple_box.stl"
    written = build_and_export_stl(
        EXAMPLES / "simple_box.py",
        {"WIDTH": 30.0, "DEPTH": 20.0, "HEIGHT": 10.0},
        out,
    )
    assert written == out
    size = out.stat().st_size
    assert size > 100  # 12 三角形 → ヘッダ + 50 * 12 = 680B 程度
    # binary STL の特徴: 先頭 80B はヘッダ、その後 4B が三角形数（uint32 LE）
    with out.open("rb") as f:
        f.seek(80)
        n_tris = int.from_bytes(f.read(4), "little")
    assert n_tris == 12  # 直方体は 6 面 × 2 三角形


def test_build_and_export_raises_on_no_show_object(tmp_path: Path) -> None:
    bad = tmp_path / "noshow.py"
    bad.write_text("import cadquery as cq\nresult = cq.Workplane('XY').box(1,1,1)\n")
    with pytest.raises(RuntimeError):
        build_and_export_stl(bad, {}, tmp_path / "out.stl")
