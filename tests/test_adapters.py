"""Tests for cad_coworker.adapters (T3.3)."""

from __future__ import annotations

from pathlib import Path

from cad_coworker.adapters import VIEWER_PROTOCOL_VERSION, mesh_to_three_cad_viewer
from cad_coworker.models import MeshData
from cad_coworker.worker import build

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def _trivial_mesh() -> MeshData:
    return MeshData(
        vertices=[0, 0, 0, 1, 0, 0, 0, 1, 0],
        indices=[0, 1, 2],
        normals=[0, 0, 1, 0, 0, 1, 0, 0, 1],
        bbox={"min": [0, 0, 0], "max": [1, 1, 0]},
    )


class TestMeshToThreeCadViewer:
    def test_top_level_shape(self) -> None:
        out = mesh_to_three_cad_viewer(_trivial_mesh(), name="tri", group_name="g")
        assert out["version"] == VIEWER_PROTOCOL_VERSION
        assert out["name"] == "g"
        assert out["id"] == "/g"
        assert out["loc"] == [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
        assert out["bb"] == {"xmin": 0, "xmax": 1, "ymin": 0, "ymax": 1, "zmin": 0, "zmax": 0}
        assert isinstance(out["parts"], list) and len(out["parts"]) == 1

    def test_leaf_node(self) -> None:
        out = mesh_to_three_cad_viewer(_trivial_mesh(), name="tri", group_name="g")
        leaf = out["parts"][0]
        assert leaf["version"] == VIEWER_PROTOCOL_VERSION
        assert leaf["id"] == "/g/tri"
        assert leaf["type"] == "shapes"
        assert leaf["subtype"] == "solid"
        assert leaf["state"] == [1, 1]
        # shape 内のフィールド
        s = leaf["shape"]
        assert s["vertices"] == [0, 0, 0, 1, 0, 0, 0, 1, 0]
        assert s["triangles"] == [0, 1, 2]
        assert s["triangles_per_face"] == [1]  # 1 三角形 = 1 face にまとめる
        assert s["normals"] == [0, 0, 1, 0, 0, 1, 0, 0, 1]
        assert s["edges"] == []
        assert s["segments_per_edge"] == []

    def test_empty_mesh_does_not_crash(self) -> None:
        empty = MeshData(vertices=[], indices=[], normals=[], bbox={"min": [0, 0, 0], "max": [0, 0, 0]})
        out = mesh_to_three_cad_viewer(empty)
        leaf = out["parts"][0]
        assert leaf["shape"]["triangles_per_face"] == []
        assert leaf["shape"]["face_types"] == []

    def test_wraps_real_simple_box_mesh(self) -> None:
        # 実 build → adapter まで通すスモークテスト
        mesh = build(EXAMPLES_DIR / "simple_box.py", {"WIDTH": 10.0, "DEPTH": 10.0, "HEIGHT": 10.0}, "draft")
        out = mesh_to_three_cad_viewer(mesh, name="simple_box")
        leaf = out["parts"][0]
        # bb の整合性（box 中心で対称なので xmax == -xmin が成り立つはず）
        bb = out["bb"]
        assert bb["xmax"] == -bb["xmin"]
        # 三角形数の整合
        assert len(leaf["shape"]["triangles"]) == len(mesh.indices)
        assert leaf["shape"]["triangles_per_face"] == [len(mesh.indices) // 3]
