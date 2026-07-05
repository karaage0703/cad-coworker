"""examples/ の組み込みスクリプトがパーサで解析できることを保証する。"""

from __future__ import annotations

from pathlib import Path

from cad_coworker.parser import parse_script

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def test_simple_box_parses_cleanly() -> None:
    params, info = parse_script(EXAMPLES_DIR / "simple_box.py")
    assert info.error is None
    assert info.name == "simple_box"

    by_name = {p.name: p for p in params}
    assert set(by_name) == {"WIDTH", "DEPTH", "HEIGHT"}

    width = by_name["WIDTH"]
    assert width.label == "幅"
    assert width.unit == "mm"
    assert width.type == "float"
    assert width.value == 100.0
    assert width.min == 20.0
    assert width.max == 200.0
    assert width.step == 0.5
    assert width.group == "サイズ"

    height = by_name["HEIGHT"]
    assert height.value == 30.0
    assert height.min == 5.0
    assert height.max == 100.0


def test_enclosure_parses_with_groups() -> None:
    params, info = parse_script(EXAMPLES_DIR / "enclosure.py")
    assert info.error is None
    by_name = {p.name: p for p in params}
    assert set(by_name) == {"W", "D", "H", "WALL", "FILLET", "HOLE", "HOLE_INSET"}
    # グループ分けがディレクティブ通りに反映されること
    groups = {p.name: p.group for p in params}
    assert groups["W"] == "外形"
    assert groups["HOLE"] == "取り付け"
    # 単位の抽出
    assert by_name["WALL"].unit == "mm"
    assert by_name["WALL"].step == 0.5
