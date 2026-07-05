"""Tests for cad_coworker.parser.parse_script (CQGI ラッパ)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cad_coworker.parser import parse_script


def _write(tmp_path: Path, source: str, name: str = "script.py") -> Path:
    p = tmp_path / name
    p.write_text(source, encoding="utf-8")
    return p


class TestParseScriptBasics:
    def test_simple_floats(self, tmp_path: Path) -> None:
        src = (
            "import cadquery as cq\n"
            "WIDTH = 100.0  # 幅 [mm] @min=50 @max=200 @step=0.5 @group=本体\n"
            "HEIGHT = 30.0  # 高さ [mm] @min=10 @max=100 @group=本体\n"
            "result = cq.Workplane('XY').box(WIDTH, HEIGHT, 10)\n"
            "show_object(result)\n"
        )
        path = _write(tmp_path, src)
        params, info = parse_script(path)

        assert info.error is None
        assert info.name == "script"
        assert {p.name for p in params} == {"WIDTH", "HEIGHT"}

        width = next(p for p in params if p.name == "WIDTH")
        assert width.label == "幅"
        assert width.unit == "mm"
        assert width.type == "float"
        assert width.value == 100.0
        assert width.min == 50.0
        assert width.max == 200.0
        assert width.step == 0.5
        assert width.group == "本体"

    def test_int_type_inferred(self, tmp_path: Path) -> None:
        src = "N = 4  # 個数 @min=1 @max=10\n"
        params, info = parse_script(_write(tmp_path, src))
        assert info.error is None
        n = params[0]
        assert n.type == "int"
        assert n.value == 4
        assert n.step is not None and n.step >= 1.0  # 整数なら step は最低 1

    def test_int_literal_with_fractional_step_is_float(self, tmp_path: Path) -> None:
        src = "PIN_D = 2  # ガイドピン径 [mm] @min=1.0 @max=4.0 @step=0.1\n"
        params, info = parse_script(_write(tmp_path, src))
        assert info.error is None
        pin_d = params[0]
        assert pin_d.type == "float"
        assert pin_d.value == 2
        assert pin_d.step == 0.1

    def test_default_min_max_filled_when_missing(self, tmp_path: Path) -> None:
        src = "X = 10.0  # 何か\n"
        params, info = parse_script(_write(tmp_path, src))
        assert info.error is None
        x = params[0]
        # 値の ±50% が補填される
        assert x.min == 5.0
        assert x.max == 15.0
        assert x.step is not None and 0 < x.step <= 1.0

    def test_label_and_unit_via_directive_overrides_comment(self, tmp_path: Path) -> None:
        src = "Y = 1.0  # 旧ラベル [px] @label=新ラベル @unit=mm @min=0 @max=2\n"
        params, _ = parse_script(_write(tmp_path, src))
        y = params[0]
        assert y.label == "新ラベル"
        assert y.unit == "mm"

    def test_hidden_flag(self, tmp_path: Path) -> None:
        src = "DEBUG_X = 0.0  # @hidden\n"
        params, _ = parse_script(_write(tmp_path, src))
        assert params[0].hidden is True

    def test_no_inline_comment_uses_name_as_label(self, tmp_path: Path) -> None:
        src = "FOO = 5.0\n"
        params, info = parse_script(_write(tmp_path, src))
        assert info.error is None
        assert params[0].label == "FOO"
        assert params[0].unit is None

    def test_label_has_no_unit_brackets(self, tmp_path: Path) -> None:
        # `# 幅 [mm]` の `[mm]` 部分はラベルから除去されること
        src = "W = 100.0  # 幅 [mm] @min=50 @max=200\n"
        params, _ = parse_script(_write(tmp_path, src))
        assert params[0].label == "幅"

    def test_zero_value_default_range(self, tmp_path: Path) -> None:
        # 0 のときも min/max が縮退しないこと（step は 1.0 にフォールバック）
        # ※ CQGI は unary minus（`-2.0`）の代入を拾わないため、負数の振る舞いは
        #    `_fill_defaults` の単体テストで確認する。
        src = "Z = 0.0  # オフセット\n"
        params, _ = parse_script(_write(tmp_path, src))
        z = params[0]
        assert z.min == 0.0
        assert z.max == 0.0
        assert z.step == 1.0


class TestParseScriptErrors:
    def test_syntax_error(self, tmp_path: Path) -> None:
        src = "WIDTH = 100.0\ndef broken(:\n    pass\n"
        params, info = parse_script(_write(tmp_path, src))
        assert params == []
        assert info.error is not None
        assert "Error" in info.error

    def test_unknown_directive_warns_and_keeps_raw(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        src = "W = 1.0  # @unknown_thing=42 @min=0 @max=2\n"
        with caplog.at_level("WARNING", logger="cad_coworker.parser"):
            params, info = parse_script(_write(tmp_path, src))
        assert info.error is None
        # 未知ディレクティブも raw_directives には残す（前方互換）
        assert params[0].raw_directives.get("unknown_thing") == "42"
        # 既知ディレクティブは通常通り解釈される
        assert params[0].min == 0.0
        assert params[0].max == 2.0
        # 警告ログが出ること
        assert any(
            "unknown directive" in r.message and "unknown_thing" in r.message
            for r in caplog.records
        )

    def test_invalid_min_value_is_ignored(self, tmp_path: Path) -> None:
        # @min=abc のような数値変換できない値は黙って捨てて補填にフォールバック
        src = "W = 10.0  # @min=abc @max=50\n"
        params, info = parse_script(_write(tmp_path, src))
        assert info.error is None
        assert params[0].max == 50.0
        # min は補填で 5.0
        assert params[0].min == 5.0

    def test_empty_file(self, tmp_path: Path) -> None:
        params, info = parse_script(_write(tmp_path, ""))
        assert info.error is None
        assert params == []

    def test_no_parameters_only_logic(self, tmp_path: Path) -> None:
        # トップレベル代入が無くてもエラーにはならない
        src = "import cadquery as cq\nresult = cq.Workplane('XY').box(1, 1, 1)\nshow_object(result)\n"
        params, info = parse_script(_write(tmp_path, src))
        assert info.error is None
        assert params == []
