"""The changes made on the image of a figure, as lines of its script.

    t4.change("p1.curve2", color="#c0392b", width=1.6)
    t4.add("arrow", panel=1, start=(120, 3.5), end=(150, 4.2))

The application reads and writes the lines whose values are constants, at the top level of the
script. A line that computes its values belongs to the script: it is drawn, but never rewritten.
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from pydantic import ValidationError

from t4science.errors import InvalidInputError
from t4science.figures.style import Style

HEADER: Final = "# Changes made on the image. These lines can be edited, moved or removed."
WIDTH: Final = 96  # of a line of code
TEXT: Final = re.compile(r".*\.(title(_left|_right)?|[xy]_label|text\d+)")
AXIS: Final = re.compile(r"p\d+\.[xy]")


@dataclass(frozen=True)
class _Line:
    """A statement of the script that holds a change. Lines start at 1."""

    first: int
    last: int
    part: str
    target: str
    settings: dict[str, Any]


def part_of(target: str) -> str:
    """Part of a style that a target belongs to. The kit has the same rule."""
    if target in ("figure", "axes"):
        return target
    if target.startswith("#"):
        return "series"
    if AXIS.fullmatch(target):
        return "scales"
    if "." in target:
        return "texts" if TEXT.fullmatch(target) else "elements"
    return "legends" if target.startswith("legend") else "panels"


def merged(base: Mapping[str, Any], over: Mapping[str, Any]) -> dict[str, Any]:
    """Two styles as JSON. The settings of the second win, and the marks are all kept."""
    found = dict(base)
    for key, value in over.items():
        before = found.get(key)
        if isinstance(value, Mapping) and isinstance(before, Mapping):
            found[key] = merged(before, value)
        elif key == "marks" and isinstance(before, list):
            found[key] = [*before, *value]
        else:
            found[key] = value
    return found


def _alias(tree: ast.Module) -> str:
    """Name that the script gives to the kit."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                if name.name == "t4fig":
                    return name.asname or name.name
    return ""


def _called(node: ast.AST, alias: str) -> str:
    """Name of the function of the kit that a statement calls, or ""."""
    if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)):
        return ""
    function = node.value.func
    if isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
        return function.attr if function.value.id == alias else ""
    return ""


def _as_style(part: str, target: str, settings: dict[str, Any]) -> dict[str, Any]:
    if part == "marks":
        return {"marks": [settings]}
    return {part: settings if part in ("figure", "axes") else {target: settings}}


def _read(node: ast.stmt, alias: str) -> tuple[str, str, dict[str, Any]] | None:
    """Part, target and settings of a change, if it is one that the application can rewrite."""
    name = _called(node, alias)
    if name not in ("change", "add"):
        return None
    call = node.value  # type: ignore[attr-defined]
    try:
        given = [ast.literal_eval(a) for a in call.args]
        settings = {str(k.arg): ast.literal_eval(k.value) for k in call.keywords if k.arg}
    except ValueError:
        return None
    if len(given) != 1 or not isinstance(given[0], str) or len(settings) != len(call.keywords):
        return None
    target = given[0]
    part = "marks" if name == "add" else part_of(target)
    if name == "add":
        settings = {"kind": target, **settings}
    try:
        Style.model_validate(_as_style(part, target, settings))
    except ValidationError:
        return None  # the kit says what is wrong when the script runs
    return part, target, settings


def _lines(script: str) -> tuple[list[_Line], ast.Module | None, str]:
    try:
        tree = ast.parse(script)
    except (SyntaxError, ValueError):
        return [], None, ""
    alias = _alias(tree)
    text = script.split("\n")
    found = []
    for node in tree.body if alias else ():
        last = node.end_lineno or node.lineno
        # alone on its lines: nothing else would be lost with it
        before = text[node.lineno - 1].encode()[: node.col_offset].decode().strip()
        after = text[last - 1].encode()[node.end_col_offset :].decode().strip()
        if before or (after and not after.startswith("#")):
            continue
        if (read := _read(node, alias)) is not None:
            found.append(_Line(node.lineno, last, *read))
    return found, tree, alias


def read(script: str) -> Style:
    """Changes that the script holds and that the application can rewrite."""
    style: dict[str, Any] = {}
    for line in _lines(script)[0]:
        style = merged(style, _as_style(line.part, line.target, line.settings))
    return Style.model_validate(style)


def _numbers(script: str, lines: list[_Line]) -> set[int]:
    taken = {n for line in lines for n in range(line.first, line.last + 1)}
    return taken | {n for n, t in enumerate(script.split("\n"), 1) if t.strip() == HEADER}


def blanked(script: str) -> str:
    """The script without its changes, whose other lines keep their number."""
    taken = _numbers(script, _lines(script)[0])
    return "\n".join("" if n in taken else t for n, t in enumerate(script.split("\n"), 1))


def without(script: str) -> str:
    """The script without its changes: the same one as before they were made."""
    taken = _numbers(script, _lines(script)[0])
    return "\n".join(t for n, t in enumerate(script.split("\n"), 1) if n not in taken)


def content(script: str) -> str:
    """What the data, the computations and the drawing depend on, whatever was changed by hand."""
    return "\n".join(t for t in blanked(script).split("\n") if t.strip())


def of(script: str) -> list[str]:
    """The lines of the script that hold a change, one statement each."""
    text = script.split("\n")
    return ["\n".join(text[line.first - 1 : line.last]) for line in _lines(script)[0]]


def write(script: str, style: Style) -> str:
    """The script with these changes, in place of those it holds."""
    lines, tree, alias = _lines(script)
    if tree is None:
        raise InvalidInputError("The code has an error: correct it before changing the image.")
    block = statements(style, alias or "t4")
    if not block and not lines:
        return script
    if not alias:
        raise InvalidInputError("This script does not use the kit: its image cannot be changed.")
    taken = _numbers(script, lines)
    place = min(taken) if taken else _before_export(tree, alias)
    rows = [(n, t) for n, t in enumerate(script.split("\n"), 1) if n not in taken]
    start, end = [t for n, t in rows if n < place], [t for n, t in rows if n >= place]
    return "\n".join([*start, *([HEADER, *block] if block else []), *end])


def _before_export(tree: ast.Module, alias: str) -> int:
    """Line of the statement that draws the figure: the changes are read before it."""
    for node in tree.body:
        if _called(node, alias) in ("export", "exporter"):
            return node.lineno
    definitions = (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)
    runs = [n for n in tree.body if not isinstance(n, definitions)]
    return runs[-1].lineno if runs else tree.body[-1].lineno


# --- writing ------------------------------------------------------------------


def statements(style: Style, alias: str = "t4") -> list[str]:
    """Lines of code of a style."""
    parts = style.as_json()
    found = []
    for part in ("figure", "axes"):
        if settings := parts.get(part):
            found.append(_call(alias, "change", part, settings))
    for part in ("panels", "scales", "series", "elements", "texts", "legends"):
        for target, settings in parts.get(part, {}).items():
            if settings:
                found.append(_call(alias, "change", target, settings))
    for settings in parts.get("marks", []):
        kind = settings.pop("kind")
        found.append(_call(alias, "add", kind, settings))
    return [line for statement in found for line in statement.split("\n")]


def _call(alias: str, name: str, target: str, settings: dict[str, Any]) -> str:
    start = f"{alias}.{name}("
    given = [_value(target), *(f"{k}={_value(v)}" for k, v in settings.items())]
    alone = f"{start}{', '.join(given)})"
    if len(alone) <= WIDTH:
        return alone
    rows: list[str] = []
    for argument in given:
        if rows and len(rows[-1]) + len(argument) + 2 <= WIDTH:
            rows[-1] += f" {argument},"
        else:
            rows.append(f"    {argument},")
    return "\n".join([start, *rows, ")"])


def _value(value: Any) -> str:
    if isinstance(value, float):
        return number(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_value(k)}: {_value(v)}" for k, v in value.items()) + "}"
    if isinstance(value, (list, tuple)):
        inside = ", ".join(map(_value, value))
        # a place is a pair of numbers, a line drawn by hand is a list of them
        pair = len(value) == 2 and not isinstance(value[0], (list, tuple))
        return f"({inside})" if pair else f"[{inside}]"
    return repr(value)


def number(value: float) -> str:
    """Shortest way to write a number, to nine digits: a date needs them."""
    short = float(f"{value:.9g}")
    return str(int(short)) if short.is_integer() and abs(short) < 1e15 else repr(short)


def masked(style: Style) -> Style:
    """The changes without the words typed by the user, which may quote the data."""
    return style.model_copy(
        update={
            "texts": {k: v.model_copy(update={"text": None}) for k, v in style.texts.items()},
            "scales": {k: v.model_copy(update={"names": None}) for k, v in style.scales.items()},
            "marks": [
                m.model_copy(update={"text": "(hidden)"}) if m.text else m for m in style.marks
            ],
        }
    )


def kept(before: str, after: str) -> str:
    """A script written by the agent, with the changes that the user made on the former one.

    Those that it repeats or sets again are its own.
    """
    former = read(before)
    if not former.as_json():
        return after
    try:
        ast.parse(after)
    except (SyntaxError, ValueError) as error:
        raise InvalidInputError("The script was not saved: {error}", error=str(error)) from error
    fresh = read(after)
    marks = [m for m in former.marks if m not in fresh.marks]
    style = merged(former.model_copy(update={"marks": marks}).as_json(), fresh.as_json())
    return write(after, Style.model_validate(style))


def mark_lines(script: str) -> list[int]:
    """Lines of the annotations that the application can change."""
    return [line.first for line in _lines(script)[0] if line.part == "marks"]


def places(script: str) -> dict[str, int]:
    """Line that holds the changes of each target. A mark is named by its rank: "mark2"."""
    lines = _lines(script)[0]
    found = {f"mark{rank}": line for rank, line in enumerate(mark_lines(script), 1)}
    return found | {line.target: line.first for line in lines if line.part != "marks"}
