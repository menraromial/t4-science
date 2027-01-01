"""Problems of a compilation, read in the log of LaTeX and told in plain words with their line."""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, Final, Literal

from t4science.figures.explanation import SEPARATORS
from t4science.i18n import Language, translate

MAX_PROBLEMS: Final = 60
TOO_WIDE_PT: Final = 3.0  # below, the eye does not see it

MESSAGES: Final = {
    "command": "Unknown command {name}. Check its spelling, or load the package that defines it.",
    "environment": "Unknown environment {name}. Check its spelling, or load the package that "
    "defines it.",
    "package": "{name} is not installed. Add this file to the document, or install the TeX Live "
    "package that holds it.",
    "file": "File not found: {name}",
    "eps": "{name} could not be converted to be shown: EPS files need Ghostscript. Install it, or "
    "put a PDF in place of this file.",
    "dollar": "A symbol such as _ or ^ is outside a formula. Write the formula between dollar "
    "signs, or \\_ for the character itself.",
    "open": "A closing brace is missing after {name}.",
    "close": "There is a closing brace too many, or a dollar sign is missing.",
    "pair": "The environment {opened} is closed by {closed}.",
    "character": "The character {name} has no LaTeX equivalent here. Replace it with a command, or "
    "compile with LuaLaTeX.",
    "cells": "This row of the table has more cells than the table has columns.",
    "ampersand": "The character & is outside a table. Write \\& for the character itself.",
    "option": "Unknown TikZ option {name}. Check its spelling, or load the library that "
    "defines it.",
    "node": "No node has the name {name}.",
    "semicolon": "This drawing command is not understood. Check that the one before ends with a "
    "semicolon.",
    "colour": "Unknown colour {name}.",
    "pages": "A diagram is a single page, and this source makes {count}.",
    "other": "LaTeX: {text}",
    "reference": "Nothing has the label {name}.",
    "citation": "The bibliography has no entry {name}.",
    "label": "Several elements have the label {name}.",
    "wide": "The text goes {size} mm beyond the margin.",
    "high": "The content goes {size} mm beyond the bottom of the page.",
    "glyph": "The font has no character {name}: it is missing in the PDF.",
    "bibliography": "Bibliography: {text}",
    "font": "The font {name} is not on this machine. {other} is used instead.",
    "face": "The font {name} is not on this machine. The nearest one of its family is used "
    "instead.",
    "engine": "This document asks for {name}, which this machine does not have. {used} is used "
    "instead.",
    "biber": "The bibliography needs Biber, which this machine does not have.",
    "offline": "Tectonic could not download the packages that this document needs. Check the "
    "connection to the internet, then compile again.",
    "late": "The compilation was stopped after {count} s.",
    "empty": "LaTeX produced no page.",
    "value": "No figure gives the value {name}.",
    "figure": "There is no figure {name} in this project.",
    "drawing": "The figure {name} could not be drawn with the style of this document. It is shown "
    "as in the project.",
}


@dataclass(frozen=True)
class Problem:
    """Something to fix. `line` is 0 when it is unknown."""

    code: str
    level: Literal["error", "warning"] = "error"
    file: str = ""
    line: int = 0
    values: dict[str, Any] = field(default_factory=dict)

    def told(self, language: Language) -> str:
        values = {
            name: str(value).replace(".", SEPARATORS[language]) if type(value) is float else value
            for name, value in self.values.items()
        }
        return translate(MESSAGES[self.code], language, **values)

    def view(self, language: Language) -> dict[str, Any]:
        return {
            "level": self.level,
            "file": self.file,
            "line": self.line,
            "text": self.told(language),
        }


_Values = Callable[[re.Match[str]], dict[str, Any]]


def _name(match: re.Match[str]) -> dict[str, Any]:
    return {"name": match.group(1)}


def _nothing(_: re.Match[str]) -> dict[str, Any]:
    return {}


ERRORS: Final[tuple[tuple[str, re.Pattern[str], _Values], ...]] = (
    ("environment", re.compile(r"Environment (\S+) undefined"), _name),
    ("package", re.compile(r"File [`']([^'`]+\.(?:sty|cls|ldf|def|bst))' not found"), _name),
    (
        "file",
        re.compile(r"(?:File [`'](.+?)'|file [`'](.+?)'.*) not found"),
        lambda m: {"name": m.group(1) or m.group(2)},
    ),
    ("file", re.compile(r"Unable to load picture or PDF file '(.+?)'"), _name),
    ("dollar", re.compile(r"Missing \$ inserted"), _nothing),
    ("open", re.compile(r"Paragraph ended before (\\\S+) was complete"), _name),
    ("open", re.compile(r"File ended while scanning use of (\\\S+?)\.?$"), _name),
    ("close", re.compile(r"Extra \}, or forgotten|Too many \}'s"), _nothing),
    (
        "pair",
        re.compile(r"\\begin\{(.+?)\} on input line \d+ ended by \\end\{(.+?)\}"),
        lambda m: {"opened": m.group(1), "closed": m.group(2)},
    ),
    ("option", re.compile(r"I do not know the key '(?:/tikz/|/pgf/)?(.+?)'"), _name),
    ("node", re.compile(r"No shape named [`'](.+?)' is known"), _name),
    ("semicolon", re.compile(r"Giving up on this path|Cannot parse this coordinate"), _nothing),
    ("colour", re.compile(r"Undefined color [`'](.+?)'"), _name),
    ("character", re.compile(r"Unicode character (\S+)"), _name),
    ("cells", re.compile(r"Extra alignment tab"), _nothing),
    ("ampersand", re.compile(r"Misplaced alignment tab character"), _nothing),
)
ERROR: Final = re.compile(r"^(?:\./)?(?P<file>[^\s:()][^:()]*\.\w+):(?P<line>\d+): (?P<text>.+)$")
ALONE: Final = re.compile(r"^! (?P<text>.+)$")
CONTEXT: Final = re.compile(r"(\\[A-Za-z@]+|\\[^A-Za-z\s])\s*$")
# what follows another error, and says nothing more
ECHOES: Final = re.compile(r"Emergency stop|==> Fatal error|That makes 100 errors|no output PDF")
UNDEFINED: Final = re.compile(
    r"Warning: (Reference|Citation) [`'\"](.+?)['\"].*?undefined(?:.*?on input line (\d+))?"
)
TWICE: Final = re.compile(r"Warning: Label [`'](.+?)' multiply defined")
OVERFULL: Final = re.compile(
    r"^Overfull \\([hv])box \(([\d.]+)pt too (?:wide|high)\)(?:.*?lines? (\d+))?"
)
BOX: Final = re.compile(r"(?:Over|Under)full \\hbox")  # the next line of the log is its text
GLYPH: Final = re.compile(r"^Missing character: There is no (\S+)")
FONT: Final = re.compile(r"^T4 font ([^|]+)\|(.*)")  # written by fonts.tex
VALUE: Final = re.compile(r"Package figvalue Warning: (.+?) on input line (\d+)")


def _classified(text: str, after: Iterable[str]) -> tuple[str, dict[str, Any]]:
    if "Undefined control sequence" in text:
        for line in after:
            last = CONTEXT.search(line)
            if last is not None:
                return "command", {"name": last.group(1)}
    for code, pattern, values in ERRORS:
        match = pattern.search(text)
        if match is not None:
            return code, values(match)
    return "other", {"text": re.sub(r"^(?:LaTeX|Package \S+) Error: ", "", text).strip()[:300]}


class _Files:
    """Which file LaTeX is reading: its log opens a parenthesis at the start of each of them."""

    OPENING: Final = re.compile(r"\((?P<path>\.?/[^\s(){}]+)?|\)")

    def __init__(self, sources: Iterable[str], main: str) -> None:
        self._sources = set(sources)
        self._main = main
        self._stack: list[str] = []

    def read(self, line: str) -> None:
        for mark in self.OPENING.finditer(line):
            if mark.group(0) == ")":
                del self._stack[-1:]
            else:
                self._stack.append(mark.group("path") or "")

    @property
    def current(self) -> str:
        for path in reversed(self._stack):
            name = self.known(path)
            if name:
                return name
        return self._main

    def known(self, path: str) -> str:
        """Name of a source of the document, or "" for a file of TeX."""
        name = posixpath.normpath(path.removeprefix("/document/"))
        return name if name in self._sources else ""


def read_log(log: str, sources: Iterable[str], main: str) -> list[Problem]:
    """Errors first, then what LaTeX could not place, without repetitions."""
    files = _Files(sources, main)
    lines = log.splitlines()
    found: list[Problem] = []
    for index, line in enumerate(lines):
        error = ERROR.match(line) or ALONE.match(line)
        if error is not None:
            if not ECHOES.search(error["text"]):
                where = error.groupdict()
                file = files.known(where.get("file") or "")
                # an error inside a package comes from the source that is being read
                number = int(where.get("line") or 0) if file else _line_after(lines[index + 1 :])
                code, values = _classified(error["text"], lines[index + 1 : index + 12])
                found.append(Problem(code, "error", file or files.current, number, values))
            continue
        problem = _warning(line, files.current)
        if problem is not None:
            found.append(problem)
        if not line.startswith(("Overfull", "Underfull")) and not (
            index and BOX.match(lines[index - 1])
        ):
            files.read(line)  # the text of a full line can hold any parenthesis
    unique = list({(p.code, p.file, p.line, str(p.values)): p for p in found}.values())
    unique.sort(key=lambda p: p.level != "error")
    return unique[:MAX_PROBLEMS]


def _line_after(lines: list[str]) -> int:
    for line in lines[:12]:
        match = re.match(r"l\.(\d+) ", line)
        if match is not None:
            return int(match.group(1))
    return 0


def _warning(line: str, file: str) -> Problem | None:
    match = UNDEFINED.search(line)
    if match is not None:
        code = "reference" if match.group(1) == "Reference" else "citation"
        return Problem(code, "warning", file, int(match.group(3) or 0), {"name": match.group(2)})
    match = TWICE.search(line)
    if match is not None:
        return Problem("label", "warning", file, 0, {"name": match.group(1)})
    match = VALUE.search(line)
    if match is not None:
        return Problem("value", "warning", file, int(match.group(2)), {"name": match.group(1)})
    match = FONT.match(line)
    if match is not None:
        name, other = match.groups()
        if other:
            return Problem("font", "warning", file, 0, {"name": name, "other": other})
        return Problem("face", "warning", file, 0, {"name": name})
    match = GLYPH.match(line)
    if match is not None:
        return Problem("glyph", "warning", file, 0, {"name": match.group(1)})
    match = OVERFULL.match(line)
    if match is not None and float(match.group(2)) >= TOO_WIDE_PT:
        size = round(float(match.group(2)) * 25.4 / 72.27, 1)
        code = "wide" if match.group(1) == "h" else "high"
        return Problem(code, "warning", file, int(match.group(3) or 0), {"size": size})
    return None


BIB_ERROR: Final = re.compile(r"^(?P<text>.+?)---line (?P<line>\d+) of file (?P<file>\S+)", re.M)
BIBER_ERROR: Final = re.compile(r"^ERROR - (?P<text>.+)$", re.M)


def read_bibliography(log: str, sources: Iterable[str]) -> list[Problem]:
    """Errors of BibTeX or Biber."""
    known = set(sources)
    found = []
    for match in (*BIB_ERROR.finditer(log), *BIBER_ERROR.finditer(log)):
        where = match.groupdict()
        file = posixpath.normpath(where.get("file") or "")
        found.append(
            Problem(
                "bibliography",
                "error",
                file if file in known else "",
                int(where.get("line") or 0),
                {"text": match["text"].strip().replace("/document/", "")[:300]},
            )
        )
    return found[:10]
