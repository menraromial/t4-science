"""Reads the SyncTeX file of a PDF, which tells the source line of each box of a page."""

from __future__ import annotations

import gzip
import posixpath
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Final

POINT: Final = 65536 * 72.27 / 72  # units of TeX in a point of a PDF
RECORD: Final = re.compile(r"[(hvxkg$](\d+),(\d+):(-?\d+),(-?\d+)(?::(-?\d+),(-?\d+),(-?\d+))?")
MAX_SIZE: Final = 200_000_000


@dataclass(frozen=True)
class Place:
    """A place on a page, in points from its top left corner."""

    page: int
    x: float
    y: float
    width: float
    height: float


@dataclass
class _Line:
    """A line of text on a page, with the sources of what it holds."""

    place: Place
    marks: list[tuple[str, int, float]] = field(default_factory=list)  # file, line, x


def place_of(produced: Path, root: str, file: str, line: int) -> Place | None:
    """Where a line of a source is printed, or the nearest one that is."""
    found = [
        (abs(number - line), index, text.place)
        for index, text in enumerate(_lines(produced, root))
        for name, number, _ in text.marks
        if name == file
    ]
    return min(found, key=lambda f: f[:2])[2] if found else None


def source_of(produced: Path, root: str, page: int, x: float, y: float) -> tuple[str, int] | None:
    """File and line that made what is at this place of a page."""

    def distance(text: _Line) -> tuple[float, float]:
        place = text.place
        across = max(place.x - x, 0, x - place.x - place.width)
        down = max(place.y - y, 0, y - place.y - place.height)
        return across + down, place.width * place.height  # the smallest of nested boxes

    lines = [t for t in _lines(produced, root) if t.place.page == page and t.marks]
    if not lines:
        return None
    name, number, _ = min(min(lines, key=distance).marks, key=lambda mark: abs(mark[2] - x))
    return name, number


def _lines(produced: Path, root: str) -> tuple[_Line, ...]:
    """Lines of text of a PDF. `root` is the folder of its sources when it was made."""
    try:
        return _read(produced, root, produced.stat().st_mtime_ns)
    except (OSError, EOFError, ValueError):  # no such file, or a damaged one
        return ()


@lru_cache(maxsize=4)
def _read(produced: Path, root: str, _changed: int) -> tuple[_Line, ...]:
    with gzip.open(produced, "rt", encoding="utf-8", errors="replace") as stream:
        text = stream.read(MAX_SIZE)
    files: dict[str, str] = {}
    found: list[_Line] = []
    opened: list[_Line | None] = []  # None for a vertical box, whose own line says little
    page = 0
    for record in text.splitlines():
        kind = record[:1]
        if kind == "{":
            page = int(record[1:])
        elif kind == "[":
            opened.append(None)
        elif kind in {")", "]"}:
            del opened[-1:]
        elif record.startswith("Input:"):
            _, tag, path = record.split(":", 2)
            name = posixpath.relpath(path, root) if path.startswith("/") else ""
            files[tag] = "" if name.startswith("..") else name
        else:
            match = RECORD.match(record)
            if match is None:
                continue
            tag, number, across, down, width, height, depth = match.groups(default="0")
            x, y = int(across) / POINT, int(down) / POINT
            if kind == "(":
                high, low = int(height) / POINT, int(depth) / POINT
                line = _Line(Place(page, x, y - high, int(width) / POINT, high + low))
                found.append(line)
                opened.append(line)
            elif opened and opened[-1] is not None and files.get(tag):
                opened[-1].marks.append((files[tag], int(number), x))
    return tuple(line for line in found if line.marks)
