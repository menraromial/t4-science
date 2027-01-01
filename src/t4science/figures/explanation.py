"""Explanation shown under a figure, and the numerical results it quotes.

The script records its results with `t4.result`. The text quotes them with markers such as
`[[median#1]]`, replaced by the computed values when displayed: no number is copied by hand, and
group names read in the data do not go through the agent.
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from t4science.errors import InvalidInputError
from t4science.files import write_atomic
from t4science.i18n import Language
from t4science.project import Mode

SECTIONS: Final = ("summary", "reading", "data", "transformations", "findings", "limits")
OF_DATA: Final = ("data", "transformations", "findings")
FOLDER: Final = "explanations"
MAX_RESULTS: Final = 40
GROUP: Final = "group"
MARKER: Final = re.compile(r"\[\[([a-z][a-z0-9_]*)(?:#(\d+))?\]\]")
MATH: Final = re.compile(
    r"(?<!\\)\$\$.+?(?<!\\)\$\$|(?<!\\)\$[^$\n]+?(?<!\\)\$|\\\(.+?\\\)|\\\[.+?\\\]", re.DOTALL
)
# a backslash lost on the way to the tool: \times becomes a tab and "imes", \lfloor "lfloor"
CONTROL: Final = re.compile(r"[\x00-\x08\x0b-\x1f]|\t(?=imes|ext|heta|au|ilde)")
WORDS: Final = re.compile(r"\\(?:text|mathrm|operatorname)\s*\{[^{}]*\}")
BARE_COMMAND: Final = re.compile(
    r"(?<![\\A-Za-z])(frac|lfloor|rfloor|lceil|rceil|times|cdot|sum|prod|sqrt|mathrm|text|left|right"
    r"|hat|bar|overline|operatorname|leq|geq|approx|quad|alpha|beta|sigma|Delta)(?![A-Za-z])"
)
SUPERSCRIPTS: Final = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
NBSP: Final = "\u00a0"
THIN: Final = "\u202f"
SEPARATORS: Final[dict[Language, str]] = {"en": ".", "fr": ","}


class Result(BaseModel):
    """Number computed by the script."""

    model_config = ConfigDict(extra="ignore")

    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    value: float = Field(allow_inf_nan=False)
    unit: str = Field(default="", max_length=30)
    group: str = Field(default="", max_length=120)


class Explanation(BaseModel):
    """Text of the explanation, in Markdown with LaTeX formulas."""

    model_config = ConfigDict(extra="ignore")

    title: str = Field(default="", max_length=200)  # used in a report
    summary: str = Field(min_length=1, max_length=2000)
    reading: str = Field(min_length=1, max_length=8000)
    # a diagram shows no data: these three are only for the other figures
    data: str = Field(default="", max_length=8000)
    transformations: str = Field(default="", max_length=8000)
    findings: str = Field(default="", max_length=8000)
    limits: str = Field(default="", max_length=8000)


class Saved(BaseModel):
    """Saved explanation, with the results of that time so that it stays readable later."""

    explanation: Explanation
    results: list[Result]
    appearance: dict[str, Any] = Field(default_factory=dict)


_RESULTS: Final = TypeAdapter(list[Result])


def parse_results(raw: Any) -> list[Result]:
    """Results written by the script. A malformed list is ignored."""
    try:
        return _RESULTS.validate_python(raw)[:MAX_RESULTS]
    except ValidationError:
        return []


# --- markers ------------------------------------------------------------------


def _groups(results: list[Result]) -> list[str]:
    return list(dict.fromkeys(r.group for r in results if r.group))


def _find(results: list[Result], key: str, number: str | None) -> Result | str | None:
    """Result or group name that a marker refers to."""
    groups = _groups(results)
    wanted = ""
    if number is not None:
        if not 1 <= int(number) <= len(groups):
            return None
        wanted = groups[int(number) - 1]
        if key == GROUP:
            return wanted
    return next((r for r in results if r.key == key and r.group == wanted), None)


def describe_results(results: list[Result], script: str, mode: Mode) -> list[dict[str, Any]]:
    """Results passed on to the agent, with values rounded to four significant digits.

    In protected mode, a text is only passed on if it is written as such in the script. A name that
    comes from the data is replaced by its group number, and a key that does is left out.
    """
    known = _literals(script) if mode == "protected" else None
    groups = _groups(results)
    described = []
    for result in results:
        if known is not None and result.key not in known:
            continue
        suffix = f"#{groups.index(result.group) + 1}" if result.group else ""
        item: dict[str, Any] = {
            "marker": f"[[{result.key}{suffix}]]",
            "value": float(f"{result.value:.4g}"),
        }
        if result.unit and (known is None or result.unit in known):
            item["unit"] = result.unit
        if result.group:
            item["group_name"] = (
                result.group
                if known is None or result.group in known
                else f"hidden, quote it with [[{GROUP}{suffix}]]"
            )
        described.append(item)
    return described


def _literals(script: str) -> set[str]:
    try:
        tree = ast.parse(script)
    except (SyntaxError, ValueError):
        return set()
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) is str}


def check_formulas(explanation: Explanation) -> None:
    """Refuse the formulas whose commands have lost their backslash."""
    for text in explanation.model_dump().values():
        formulas = [WORDS.sub("", m.group(0)) for m in MATH.finditer(text)]
        lost = {m.group(1) for formula in formulas for m in BARE_COMMAND.finditer(formula)}
        if lost or CONTROL.search(text):
            raise InvalidInputError(
                "LaTeX commands have lost their backslash ({names}). Escape each backslash.",
                names=", ".join(sorted(lost)) or "\\t, \\f, \\r, \\b",
            )


def check_markers(
    explanation: Explanation, results: list[Result], available: list[dict[str, Any]]
) -> None:
    """Refuse a marker without a result. `available` is the list already given to the agent."""
    unknown = {
        match.group(0)
        for text in explanation.model_dump().values()
        for match in MARKER.finditer(text)
        if _find(results, match.group(1), match.group(2)) is None
    }
    if unknown:
        offered = ", ".join(r["marker"] for r in available) or "none"
        raise InvalidInputError(
            "Unknown markers: {unknown}. Available markers: {offered}.",
            unknown=", ".join(sorted(unknown)),
            offered=offered,
        )


def render(text: str, results: list[Result], language: Language = "en") -> str:
    """Replace the markers with the values, in the text as in the formulas."""

    def in_text(found: Result | str | None) -> str:
        return _in_text(found, language)

    def in_math(found: Result | str | None) -> str:
        return _in_math(found, language)

    parts = []
    position = 0
    for formula in MATH.finditer(text):
        parts.append(_substitute(text[position : formula.start()], results, in_text))
        parts.append(_substitute(formula.group(0), results, in_math))
        position = formula.end()
    parts.append(_substitute(text[position:], results, in_text))
    return "".join(parts)


def _substitute(
    text: str, results: list[Result], write: Callable[[Result | str | None], str]
) -> str:
    return MARKER.sub(lambda m: write(_find(results, m.group(1), m.group(2))), text)


def format_result(result: Result, language: Language = "en") -> str:
    """Value and unit, with the decimal separator of the language."""
    unit = f"{NBSP}{result.unit}" if result.unit else ""
    mantissa, exponent = decimal(result.value)
    power = f"{NBSP}×{NBSP}10{str(exponent).translate(SUPERSCRIPTS)}" if exponent else ""
    number = mantissa.replace("-", "\u2212").replace(".", SEPARATORS[language])
    return f"{number}{power}{unit}"


def _in_text(found: Result | str | None, language: Language) -> str:
    if found is None:
        return "?"
    plain = found if isinstance(found, str) else format_result(found, language)
    return re.sub(r"([\\`*_{}\[\]<>#$|~])", r"\\\1", plain)


def _in_math(found: Result | str | None, language: Language) -> str:
    if found is None:
        return r"\text{?}"
    if isinstance(found, str):
        return f"\\text{{{_tex(found)}}}"
    mantissa, exponent = decimal(found.value)
    separator = SEPARATORS[language].replace(",", "{,}")
    number = mantissa.replace(".", separator).replace(THIN, r"\,")
    power = f" \\times 10^{{{exponent}}}" if exponent else ""
    unit = f"\\,\\mathrm{{{_tex(found.unit)}}}" if found.unit else ""
    return f"{number}{power}{unit}"


def _tex(text: str) -> str:
    """Text placed in a formula, with the active characters of LaTeX neutralised."""
    text = re.sub(r"[\\{}$^~]", " ", text)
    return re.sub(r"([%#&_])", r"\\\1", text).replace("\n", " ")


def decimal(value: float, decimals: int = 0) -> tuple[str, int]:
    """Value with four significant digits (an integer is written in full), and its exponent.

    Without an exponent, it has at least this number of `decimals`.
    """
    size = abs(value)
    if size and not 1e-4 <= size < 1e9:
        exponent = math.floor(math.log10(size))
        return f"{value / 10**exponent:.4g}", exponent
    exact = f"{value:.0f}" if value.is_integer() else f"{value:.4g}"
    whole, dot, rest = format(Decimal(exact), "f").partition(".")
    if len(rest) < decimals:
        whole, dot, rest = f"{value:.{decimals}f}".partition(".")
    if len(whole.lstrip("-")) > 4:
        whole = f"{int(whole):,}".replace(",", THIN)
    return whole + dot + rest, 0


# --- files ----------------------------------------------------------------------


def _path(directory: Path, script: str) -> Path:
    digest = hashlib.sha256(script.encode()).hexdigest()[:16]
    return directory / FOLDER / f"{digest}.json"


def save(
    directory: Path,
    script: str,
    explanation: Explanation,
    results: list[Result],
    appearance: dict[str, Any],
) -> None:
    """Attach the explanation to this exact version of the script and to the look of the figure."""
    (directory / FOLDER).mkdir(exist_ok=True)
    saved = Saved(explanation=explanation, results=results, appearance=appearance)
    write_atomic(
        _path(directory, script), json.dumps(saved.model_dump(), ensure_ascii=False, indent=1)
    )


def load(directory: Path, script: str) -> tuple[Saved | None, bool]:
    """Explanation of this script, else the latest one; true if it describes another script."""
    current = _read(_path(directory, script))
    if current is not None:
        return current, False
    others = sorted(
        (directory / FOLDER).glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    latest = next((saved for path in others if (saved := _read(path)) is not None), None)
    return latest, latest is not None


def _read(path: Path) -> Saved | None:
    try:
        return Saved.model_validate_json(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return None
