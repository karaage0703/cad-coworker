"""Frontend-format adapters.

Bridges the neutral `MeshData` to the structures expected by external viewers.
Currently only `three-cad-viewer` (bernhard-42) is supported.

Reference: https://github.com/bernhard-42/three-cad-viewer/blob/master/Data%20Format.md
"""

from __future__ import annotations

from typing import Any

from .models import MeshData

VIEWER_PROTOCOL_VERSION = 3
DEFAULT_COLOR = "#e8b024"


def mesh_to_three_cad_viewer(
    mesh: MeshData, *, name: str = "part", group_name: str = "model"
) -> dict[str, Any]:
    """Wrap a flat-shaded `MeshData` into the viewer's hierarchical Shapes object.

    生成される構造は「ルートグループ + 1 葉ノード」のミニマム構成。M4 で複数 result
    を扱う必要が出てきたら parts に複数葉を追加して使う。
    """
    bb_min = mesh.bbox.get("min", [0.0, 0.0, 0.0])
    bb_max = mesh.bbox.get("max", [0.0, 0.0, 0.0])
    bb = {
        "xmin": bb_min[0],
        "xmax": bb_max[0],
        "ymin": bb_min[1],
        "ymax": bb_max[1],
        "zmin": bb_min[2],
        "zmax": bb_max[2],
    }

    triangle_count = len(mesh.indices) // 3

    leaf: dict[str, Any] = {
        "version": VIEWER_PROTOCOL_VERSION,
        "id": f"/{group_name}/{name}",
        "name": name,
        "type": "shapes",
        "subtype": "solid",
        "state": [1, 1],
        "color": DEFAULT_COLOR,
        "alpha": 1.0,
        "renderback": False,
        "texture": None,
        "accuracy": None,
        "bb": None,
        "loc": [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]],
        "shape": {
            "vertices": mesh.vertices,
            "normals": mesh.normals,
            "triangles": mesh.indices,
            # 全三角形を 1 つの face にまとめる（topology 情報は MVP では持たない）
            "triangles_per_face": [triangle_count] if triangle_count else [],
            "edges": [],
            "segments_per_edge": [],
            "obj_vertices": [],
            "face_types": [0] if triangle_count else [],
            "edge_types": [],
        },
    }

    return {
        "version": VIEWER_PROTOCOL_VERSION,
        "id": f"/{group_name}",
        "name": group_name,
        "loc": [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]],
        "normal_len": 0,
        "bb": bb,
        "parts": [leaf],
    }
