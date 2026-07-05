"""CadQuery script parser: CQGI + extended-comment directives."""

from __future__ import annotations

import ast
import io
import logging
import re
import tokenize
from pathlib import Path

from cadquery import cqgi

from .models import ParamSpec, ParamType, ParamValue, ScriptInfo

log = logging.getLogger(__name__)

# `@key=value` または `@key`（無値）を 1 トークンとして取る。
# - 直前が空白か行頭であることを要求（`foo@example.com` のような誤検出を避ける）。
# - value は空白までを許容（クォートは MVP 仕様外）。
_DIRECTIVE_RE = re.compile(r"(?:^|(?<=\s))@([A-Za-z_][A-Za-z0-9_]*)(?:=(\S+))?")
_UNIT_RE = re.compile(r"\[([^\]]+)\]")

# サポート済みディレクティブ（unknown は warning）
_KNOWN_DIRECTIVES = {
    "min",
    "max",
    "step",
    "group",
    "label",
    "unit",
    "type",
    "hidden",
    "choices",
}


def parse_directives(comment: str) -> dict[str, str | bool]:
    """Extract `@key=value` directives from an inline comment.

    例: ``# 幅 [mm] @min=50 @max=200 @step=0.5 @group=本体`` →
    ``{"min": "50", "max": "200", "step": "0.5", "group": "本体"}``

    値の付かない ``@hidden`` のようなフラグは値を ``True`` で返す。
    """
    out: dict[str, str | bool] = {}
    for m in _DIRECTIVE_RE.finditer(comment):
        key, value = m.group(1), m.group(2)
        out[key] = value if value is not None else True
    return out


def _split_label_unit(comment: str) -> tuple[str, str | None]:
    """インラインコメント全体からラベル文字列と unit を抽出する。

    - `# 幅 [mm] @min=50` → ("幅", "mm")
    - `# 幅 @min=50`      → ("幅", None)
    - `# @min=50`         → ("", None)
    """
    text = comment.lstrip("# ").rstrip()
    text = re.split(r"(?:^|\s)@", text, maxsplit=1)[0].strip()

    unit: str | None = None
    m = _UNIT_RE.search(text)
    if m:
        unit = m.group(1)
        text = _UNIT_RE.sub(" ", text).strip()

    return text, unit


def _comments_by_line(source: str) -> dict[int, str]:
    """Map `line_no -> raw comment string` for the whole source."""
    out: dict[int, str] = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                out[tok.start[0]] = tok.string
    except (tokenize.TokenError, IndentationError):
        # 構文崩れがあっても得られた範囲だけ返す
        pass
    return out


def _toplevel_assign_lines(source: str) -> dict[str, int]:
    """Return `{name: line_no}` for top-level `name = expr` assignments."""
    out: dict[str, int] = {}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return out
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    out[target.id] = node.lineno
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            out[node.target.id] = node.lineno
    return out


def _infer_type(value: ParamValue) -> ParamType:
    # `bool` は `int` のサブクラスなので先に判定する。
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    return "str"


def _coerce_number(s: str | bool | None) -> float | None:
    if s is None or isinstance(s, bool):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _fill_defaults(
    *,
    value: ParamValue,
    ptype: ParamType,
    pmin: float | None,
    pmax: float | None,
    pstep: float | None,
) -> tuple[float | None, float | None, float | None]:
    """min/max/step を指定がなければ value から補填する（数値型のみ）。"""
    if ptype not in ("int", "float"):
        return pmin, pmax, pstep

    v = float(value)  # bool/int/float のいずれか
    if pmin is None:
        pmin = v * 0.5 if v >= 0 else v * 1.5
    if pmax is None:
        pmax = v * 1.5 if v >= 0 else v * 0.5
    if pmin > pmax:
        pmin, pmax = pmax, pmin
    if pstep is None:
        span = pmax - pmin
        pstep = span / 100.0 if span > 0 else 1.0
        if ptype == "int":
            pstep = max(1.0, round(pstep))
    return pmin, pmax, pstep


def _build_param_spec(
    *,
    name: str,
    cqgi_value: ParamValue,
    comment: str | None,
) -> ParamSpec:
    raw_directives = parse_directives(comment) if comment else {}

    label_text, unit_from_comment = (
        _split_label_unit(comment) if comment else ("", None)
    )

    # ディレクティブで明示された値を優先
    label_dir = raw_directives.get("label")
    label = label_dir if isinstance(label_dir, str) else (label_text or name)

    unit_dir = raw_directives.get("unit")
    unit = unit_dir if isinstance(unit_dir, str) else unit_from_comment

    group_dir = raw_directives.get("group")
    group = group_dir if isinstance(group_dir, str) else "default"

    pmin = _coerce_number(raw_directives.get("min"))
    pmax = _coerce_number(raw_directives.get("max"))
    pstep = _coerce_number(raw_directives.get("step"))

    type_dir = raw_directives.get("type")
    if isinstance(type_dir, str) and type_dir in ("float", "int", "bool", "enum", "str"):
        ptype: ParamType = type_dir  # type: ignore[assignment]
    else:
        ptype = _infer_type(cqgi_value)
        if ptype == "int" and pstep is not None and not pstep.is_integer():
            ptype = "float"

    pmin, pmax, pstep = _fill_defaults(
        value=cqgi_value, ptype=ptype, pmin=pmin, pmax=pmax, pstep=pstep
    )

    hidden = bool(raw_directives.get("hidden", False))

    choices: list[str] | None = None
    choices_raw = raw_directives.get("choices")
    if isinstance(choices_raw, str):
        choices = [c for c in choices_raw.split(",") if c]

    # warn unknown directives
    for k in raw_directives:
        if k not in _KNOWN_DIRECTIVES:
            log.warning("unknown directive @%s on parameter %s", k, name)

    # raw_directives は前方互換のため文字列キー / 値そのままで保持
    raw_str: dict[str, str | bool] = dict(raw_directives)

    return ParamSpec(
        name=name,
        label=label,
        type=ptype,
        value=cqgi_value,
        min=pmin,
        max=pmax,
        step=pstep,
        unit=unit,
        group=group,
        choices=choices,
        hidden=hidden,
        raw_directives=raw_str,
    )


def _format_value(value: ParamValue) -> str:
    """新しいパラメータ値を Python ソースのリテラル文字列に整形する。"""
    # bool は int のサブクラスなので先に判定
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        # repr は 12.5 / 100.0 を素直に出す（整数値の float も .0 を保つ）
        return repr(value)
    return repr(str(value))


def _is_safe_literal(node: ast.expr) -> bool:
    """右辺が書き換え可能なリテラル（定数 / 単項マイナス定数）か判定する。"""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, (int, float, bool, str))
    return (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, (int, float))
    )


def _literal_value_span(node: ast.expr) -> tuple[int, int, int, int] | None:
    """代入の右辺がリテラルなら位置スパンを返す。

    計算式 (`A * 2`) や関数呼び出しを誤って潰さないよう、安全なリテラルだけ
    対象にする。戻り値は (lineno, col_offset, end_lineno, end_col_offset)。
    """
    if not _is_safe_literal(node):
        return None
    if node.end_lineno is None or node.end_col_offset is None:
        return None
    return (node.lineno, node.col_offset, node.end_lineno, node.end_col_offset)


def update_script_params(
    path: str | Path, values: dict[str, ParamValue]
) -> list[str]:
    """元スクリプトのトップレベル代入の右辺値だけを書き換えて上書き保存する。

    コメント / `@min @max` ディレクティブ / インデント / 計算式は保全し、
    リテラル代入の値部分のみを差し替える。書き換えた変数名のリストを返す。
    """
    p = Path(path)
    source = p.read_text(encoding="utf-8")
    tree = ast.parse(source)

    # 各行の先頭絶対オフセットを事前計算（lineno は 1 始まり）
    line_starts = [0]
    for line in source.splitlines(keepends=True):
        line_starts.append(line_starts[-1] + len(line))

    def abs_off(lineno: int, col: int) -> int:
        return line_starts[lineno - 1] + col

    edits: list[tuple[int, int, str, str]] = []  # (start, end, new_text, name)
    for node in tree.body:
        targets: list[str] = []
        value_node: ast.expr | None = None
        if isinstance(node, ast.Assign):
            value_node = node.value
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            value_node = node.value
            targets = [node.target.id]
        if value_node is None:
            continue
        for name in targets:
            if name not in values:
                continue
            span = _literal_value_span(value_node)
            if span is None:
                log.warning("skip non-literal param on save: %s", name)
                continue
            start = abs_off(span[0], span[1])
            end = abs_off(span[2], span[3])
            edits.append((start, end, _format_value(values[name]), name))

    # 後ろから適用してオフセットずれを防ぐ
    edits.sort(key=lambda e: e[0], reverse=True)
    out = source
    updated: list[str] = []
    for start, end, new_text, name in edits:
        out = out[:start] + new_text + out[end:]
        updated.append(name)

    if out != source:
        p.write_text(out, encoding="utf-8")
    updated.reverse()
    return updated


def parse_script(path: str | Path) -> tuple[list[ParamSpec], ScriptInfo]:
    """Parse a CadQuery script file and return (params, info).

    構文エラー時は params=[] / info.error にメッセージを格納して返す。
    """
    p = Path(path)
    source = p.read_text(encoding="utf-8")
    info = ScriptInfo(id=p.stem, name=p.stem, path=str(p.resolve()))

    try:
        parsed = cqgi.parse(source)  # type: ignore[no-untyped-call]
    except SyntaxError as e:
        info.error = f"SyntaxError: {e}"
        return [], info
    except Exception as e:  # CQGI 自身のエラー
        info.error = f"{type(e).__name__}: {e}"
        return [], info

    comments = _comments_by_line(source)
    assign_lines = _toplevel_assign_lines(source)

    params: list[ParamSpec] = []
    for name, ip in parsed.metadata.parameters.items():
        cqgi_value = ip.default_value
        line = assign_lines.get(name)
        comment = comments.get(line) if line else None
        try:
            params.append(
                _build_param_spec(name=name, cqgi_value=cqgi_value, comment=comment)
            )
        except Exception as e:
            log.warning("failed to build ParamSpec for %s: %s", name, e)

    return params, info
