"""Tests for cad_coworker.worker.build (T3.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cad_coworker.worker import BuildError, BuildJob, BuildWorker, build

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_build_simple_box_returns_mesh() -> None:
    mesh = build(
        EXAMPLES_DIR / "simple_box.py",
        {"WIDTH": 80.0, "DEPTH": 60.0, "HEIGHT": 20.0},
        "draft",
    )
    assert len(mesh.vertices) > 0
    assert len(mesh.vertices) % 3 == 0
    # 三角形ごとに 3 頂点を展開する実装なので、indices と vertices/3 は一致する
    assert len(mesh.indices) == len(mesh.vertices) // 3
    assert len(mesh.normals) == len(mesh.vertices)
    # 80x60x20 の直方体 → bbox は ±half-size
    bb_min = mesh.bbox["min"]
    bb_max = mesh.bbox["max"]
    assert bb_min == pytest.approx([-40.0, -30.0, -10.0], abs=0.01)
    assert bb_max == pytest.approx([40.0, 30.0, 10.0], abs=0.01)


def test_build_high_quality_has_at_least_as_many_triangles() -> None:
    draft = build(
        EXAMPLES_DIR / "simple_box.py",
        {"WIDTH": 50.0, "DEPTH": 50.0, "HEIGHT": 50.0},
        "draft",
    )
    high = build(
        EXAMPLES_DIR / "simple_box.py",
        {"WIDTH": 50.0, "DEPTH": 50.0, "HEIGHT": 50.0},
        "high",
    )
    # 平面で構成された box は draft / high で同じ三角形数になることもあるが、
    # high が draft より少ないことは無いはず。
    assert len(high.vertices) >= len(draft.vertices)


def test_build_raises_on_script_with_no_show_object(tmp_path: Path) -> None:
    p = tmp_path / "no_show.py"
    p.write_text("import cadquery as cq\nresult = cq.Workplane('XY').box(1, 1, 1)\n")
    with pytest.raises(BuildError):
        build(p, {}, "draft")


class TestWorkerWithRealBuild:
    async def test_worker_returns_real_mesh_for_simple_box(self) -> None:
        w = BuildWorker()
        await w.start()
        try:
            job = BuildJob(
                request_id="r1",
                script_path=EXAMPLES_DIR / "simple_box.py",
                params={"WIDTH": 30.0, "DEPTH": 20.0, "HEIGHT": 10.0},
                quality="draft",
            )
            await w.submit(job)
            # accepted を読み飛ばす
            msg = await job.notify.get()
            assert msg["type"] == "accepted"
            msg = await job.notify.get()
            assert msg["type"] == "result", msg
            data = msg["data"]
            assert "mesh" in data
            assert len(data["mesh"]["vertices"]) > 0
        finally:
            await w.stop()
