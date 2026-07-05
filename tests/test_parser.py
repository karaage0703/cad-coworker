"""Tests for cad_coworker.parser."""

from __future__ import annotations

from cad_coworker.parser import parse_directives


class TestParseDirectives:
    def test_single_kv(self) -> None:
        assert parse_directives("# @min=50") == {"min": "50"}

    def test_multiple_kv(self) -> None:
        assert parse_directives("# @min=50 @max=200 @step=0.5") == {
            "min": "50",
            "max": "200",
            "step": "0.5",
        }

    def test_with_label_and_unit(self) -> None:
        # @ の前にあるラベル / unit は無視される
        assert parse_directives("# 幅 [mm] @min=50 @max=200 @step=0.5 @group=本体") == {
            "min": "50",
            "max": "200",
            "step": "0.5",
            "group": "本体",
        }

    def test_flag_without_value(self) -> None:
        # @hidden のような無値フラグは True
        assert parse_directives("# @hidden") == {"hidden": True}

    def test_flag_mixed_with_kv(self) -> None:
        assert parse_directives("# @min=0 @hidden @group=advanced") == {
            "min": "0",
            "hidden": True,
            "group": "advanced",
        }

    def test_no_directives(self) -> None:
        assert parse_directives("# 何のディレクティブもないコメント") == {}

    def test_empty_string(self) -> None:
        assert parse_directives("") == {}

    def test_email_in_comment_not_treated_as_directive(self) -> None:
        # 識別子は [A-Za-z_] 始まりに限定するので、@ の直後が数字や記号なら拾わない
        assert parse_directives("# contact: foo@example.com") == {}

    def test_japanese_value(self) -> None:
        assert parse_directives("# @group=本体 @label=幅") == {
            "group": "本体",
            "label": "幅",
        }

    def test_negative_and_decimal_values(self) -> None:
        assert parse_directives("# @min=-10 @max=10.5 @step=0.05") == {
            "min": "-10",
            "max": "10.5",
            "step": "0.05",
        }

    def test_duplicate_key_last_wins(self) -> None:
        assert parse_directives("# @min=0 @min=5") == {"min": "5"}

    def test_directive_in_middle_of_text(self) -> None:
        # コメント途中に説明文が混ざってもよい
        assert parse_directives("# 説明 @min=0 さらに説明 @max=100") == {
            "min": "0",
            "max": "100",
        }
