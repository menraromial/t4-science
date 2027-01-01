"""Defects of a diagram, measured in its PDF: texts that are too small, hidden or crossed."""

from __future__ import annotations

import ctypes
import itertools
import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Final

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from t4science.figures.report import Defect

Box = tuple[float, float, float, float]  # left, bottom, right, top, in points
Point = tuple[float, float]

MAX_CHARS: Final = 20_000
MAX_OBJECTS: Final = 20_000
CURVE_STEPS: Final = 8
OVERLAP: Final = 0.2  # part of the smaller text that the other one covers
MARGIN: Final = 0.15  # of the height of a text: a line may touch its edge
QUOTED: Final = 4  # words of a same size named in the report
TOLERANCE_PT: Final = 0.06
OPAQUE: Final = 250


@dataclass
class Word:
    """Characters written together, and what the drawing does to them."""

    text: str = ""
    size: float = 0  # of the largest character: an index is smaller than its symbol
    box: Box = (math.inf, math.inf, -math.inf, -math.inf)
    upright: bool = True
    written: bool = field(default=False, compare=False)
    crossed: bool = field(default=False, compare=False)
    covered: bool = field(default=False, compare=False)

    def add(self, character: str, size: float, box: Box, *, upright: bool) -> None:
        self.text += character
        self.size = max(self.size, size)
        self.upright = self.upright and upright
        a, b = self.box, box
        self.box = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def words(page: pdfium.PdfPage) -> list[Word]:
    """Words of a page, with their size and their place."""
    text = page.get_textpage()
    found = [Word()]
    for i in range(min(text.count_chars(), MAX_CHARS)):
        character = chr(raw.FPDFText_GetUnicode(text, i))
        matrix = raw.FS_MATRIX()
        if character.isspace() or not raw.FPDFText_GetMatrix(text, i, matrix):
            if found[-1].text:
                found.append(Word())
            continue
        scale = math.sqrt(abs(matrix.a * matrix.d - matrix.b * matrix.c))
        size = raw.FPDFText_GetFontSize(text, i) * scale
        upright = min(abs(matrix.a), abs(matrix.b)) < 1e-3 * max(abs(matrix.a), abs(matrix.b), 1e-9)
        found[-1].add(character, size, text.get_charbox(i), upright=upright)
    return [word for word in found if word.text]


def defects(
    page: pdfium.PdfPage, text_pt: tuple[float, float] | None, scale: float = 1
) -> list[Defect]:
    """What a reader would not see well, once the page is reduced to this scale.

    `text_pt` is what the style allows.
    """
    found = words(page)
    listed = []
    smallest, largest = text_pt or (0.0, math.inf)
    sizes: dict[tuple[str, str], list[str]] = {}
    for word in found:
        size = word.size * scale
        if not smallest - TOLERANCE_PT <= size <= largest + TOLERANCE_PT:
            code = "text_small" if size < smallest else "text_large"
            sizes.setdefault((code, f"{size:.1f} pt"), []).append(f"\u201c{word.text}\u201d")
    for (code, told), texts in sizes.items():
        listed.append(Defect(code=code, detail=f"{_quoted(texts)} ({told})"))
    over: list[str] = []
    for one, other in itertools.combinations([w for w in found if w.upright], 2):
        if _common(one.box, other.box) > OVERLAP * min(_area(one.box), _area(other.box)):
            over.append(f"\u201c{one.text}\u201d / \u201c{other.text}\u201d")
    if over:
        listed.append(Defect(code="overlap", detail=_quoted(over)))
    _follow(page, found)
    hidden = [w for w in found if w.covered]
    crossed = [w for w in found if w.crossed and not w.covered]
    for code, those in (("covered", hidden), ("line_on_text", crossed)):
        if those:
            quoted = _quoted([f"\u201c{w.text}\u201d" for w in those])
            listed.append(Defect(code=code, detail=quoted))
    return listed


def _quoted(texts: list[str]) -> str:
    """The first ones are enough to find the place."""
    return ", ".join(texts[:QUOTED]) + ("\u2026" if len(texts) > QUOTED else "")


def _area(box: Box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _common(a: Box, b: Box) -> float:
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def _holds(outer: Box, inner: Box) -> bool:
    middle = ((inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2)
    return _common(outer, inner) > 0.9 * _area(inner) and (
        outer[0] <= middle[0] <= outer[2] and outer[1] <= middle[1] <= outer[3]
    )


def _follow(page: pdfium.PdfPage, found: list[Word]) -> None:
    """Go through the drawing in its order: a shape hides what is under it, lines included."""
    for shape in itertools.islice(page.get_objects(max_depth=6), MAX_OBJECTS):
        if shape.type == raw.FPDF_PAGEOBJ_TEXT:
            place = _bounds(shape)
            for word in found:
                if _holds(place, word.box):
                    word.written, word.covered = True, False
        elif shape.type == raw.FPDF_PAGEOBJ_PATH:
            filled, stroked = ctypes.c_int(), ctypes.c_int()
            raw.FPDFPath_GetDrawMode(shape, filled, stroked)
            if filled.value and _alpha(shape, raw.FPDFPageObj_GetFillColor) >= OPAQUE:
                place = _bounds(shape)
                for word in found:
                    if _holds(place, word.box):
                        word.covered, word.crossed = word.written, False
            if stroked.value and _alpha(shape, raw.FPDFPageObj_GetStrokeColor) >= OPAQUE:
                lines = list(_segments(shape))
                for word in found:
                    inside = _shrunk(word.box)
                    if any(_crosses(start, end, inside) for start, end in lines):
                        word.crossed = True


def _alpha(shape: pdfium.PdfObject, read: Any) -> int:
    values = [ctypes.c_uint() for _ in range(4)]
    return values[3].value if read(shape, *values) else 255  # a pattern has no colour


def _matrix(shape: pdfium.PdfObject, *, own: bool) -> pdfium.PdfMatrix:
    matrix = shape.get_matrix() if own else pdfium.PdfMatrix()
    holder = shape.container
    while holder is not None:
        matrix = matrix.multiply(holder.get_matrix())
        holder = holder.container
    return matrix


def _bounds(shape: pdfium.PdfObject) -> Box:
    left, bottom, right, top = _matrix(shape, own=False).on_rect(*shape.get_bounds())
    return left, bottom, right, top


def _segments(shape: pdfium.PdfObject) -> Iterator[tuple[Point, Point]]:
    """Straight pieces of a path. The curves are cut."""
    matrix = _matrix(shape, own=True)
    first = last = (0.0, 0.0)
    controls: list[Point] = []
    for i in range(raw.FPDFPath_CountSegments(shape)):
        segment = raw.FPDFPath_GetPathSegment(shape, i)
        x, y = ctypes.c_float(), ctypes.c_float()
        raw.FPDFPathSegment_GetPoint(segment, x, y)
        point = matrix.on_point(x.value, y.value)
        kind = raw.FPDFPathSegment_GetType(segment)
        if kind == raw.FPDF_SEGMENT_MOVETO:
            first = last = point
        elif kind == raw.FPDF_SEGMENT_LINETO:
            yield last, point
            last = point
        else:
            controls.append(point)
            if len(controls) == 3:
                for end in _curve(last, *controls):
                    yield last, end
                    last = end
                controls = []
        if raw.FPDFPathSegment_GetClose(segment):
            yield last, first
            last = first


def _curve(a: Point, b: Point, c: Point, d: Point) -> Iterator[Point]:
    for step in range(1, CURVE_STEPS + 1):
        t = step / CURVE_STEPS
        weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3)
        yield (
            sum(w * p[0] for w, p in zip(weights, (a, b, c, d), strict=True)),
            sum(w * p[1] for w, p in zip(weights, (a, b, c, d), strict=True)),
        )


def _shrunk(box: Box) -> Box:
    room = MARGIN * min(box[2] - box[0], box[3] - box[1])
    return box[0] + room, box[1] + room, box[2] - room, box[3] - room


def _crosses(start: Point, end: Point, box: Box) -> bool:
    """Whether a segment goes through a box (Liang and Barsky)."""
    enter, leave = 0.0, 1.0
    for axis in (0, 1):
        step = end[axis] - start[axis]
        low, high = box[axis] - start[axis], box[axis + 2] - start[axis]
        if abs(step) < 1e-9:
            if low > 0 or high < 0:
                return False
            continue
        near, far = sorted((low / step, high / step))
        enter, leave = max(enter, near), min(leave, far)
        if enter > leave:
            return False
    return True
