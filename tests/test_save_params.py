"""Tests for cad_coworker.parser.update_script_params (上書き保存)."""

from __future__ import annotations

from pathlib import Path

from cad_coworker.parser import update_script_params


def _write(tmp_path: Path, source: str, name: str = "script.py") -> Path:
    p = tmp_path / name
    p.write_text(source, encoding="utf-8")
    return p


class TestUpdateScriptParams:
    def test_rewrites_literal_values(self, tmp_path: Path) -> None:
        src = (
            "import cadquery as cq\n"
            "WIDTH = 100.0  # 幅 [mm] @min=50 @max=200 @step=0.5 @group=本体\n"
            "COUNT = 4      # 個数 @min=1 @max=10\n"
            "result = cq.Workplane('XY').box(WIDTH, WIDTH, COUNT)\n"
        )
        path = _write(tmp_path, src)
        updated = update_script_params(path, {"WIDTH": 123.5, "COUNT": 7})

        assert sorted(updated) == ["COUNT", "WIDTH"]
        out = path.read_text(encoding="utf-8")
        assert "WIDTH = 123.5" in out
        assert "COUNT = 7" in out
        # コメント / ディレクティブは保全される
        assert "# 幅 [mm] @min=50 @max=200 @step=0.5 @group=本体" in out
        assert "# 個数 @min=1 @max=10" in out

    def test_preserves_bool_str_and_negative(self, tmp_path: Path) -> None:
        src = (
            "ENABLE = True   # 有効化\n"
            "NAME = 'box'    # 名前\n"
            "OFFSET = -3.5   # オフセット [mm]\n"
        )
        path = _write(tmp_path, src)
        updated = update_script_params(
            path, {"ENABLE": False, "NAME": "lid", "OFFSET": 2.0}
        )

        assert sorted(updated) == ["ENABLE", "NAME", "OFFSET"]
        out = path.read_text(encoding="utf-8")
        assert "ENABLE = False" in out
        assert "NAME = 'lid'" in out
        assert "OFFSET = 2.0" in out

    def test_skips_computed_expressions(self, tmp_path: Path) -> None:
        src = "A = 10.0\nDERIVED = A * 2  # 計算式\n"
        path = _write(tmp_path, src)
        updated = update_script_params(path, {"A": 20.0, "DERIVED": 999})

        assert updated == ["A"]
        out = path.read_text(encoding="utf-8")
        assert "A = 20.0" in out
        # 計算式はそのまま
        assert "DERIVED = A * 2  # 計算式" in out

    def test_ignores_unknown_names(self, tmp_path: Path) -> None:
        src = "WIDTH = 100.0\n"
        path = _write(tmp_path, src)
        updated = update_script_params(path, {"WIDTH": 50.0, "NOPE": 1})

        assert updated == ["WIDTH"]
        assert "WIDTH = 50.0" in path.read_text(encoding="utf-8")

    def test_no_op_when_nothing_matches(self, tmp_path: Path) -> None:
        src = "WIDTH = 100.0\n"
        path = _write(tmp_path, src)
        before = path.read_text(encoding="utf-8")
        updated = update_script_params(path, {"NOPE": 1})

        assert updated == []
        assert path.read_text(encoding="utf-8") == before
