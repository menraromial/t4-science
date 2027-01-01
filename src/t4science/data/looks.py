"""Measures the look of an existing figure: its colours, and in a PDF its fonts and lines too.

A model that looks at a picture guesses these values. They are read here, so that a style made from
a figure has its real colours and sizes.
"""

from __future__ import annotations

import ctypes
import math
from collections import Counter
from collections.abc import Iterable
from typing import Any, Final

import pypdfium2 as pdfium
import pypdfium2.raw as raw
from PIL import Image

type Box = tuple[float, float, float, float]
type Colour = tuple[int, int, int]

SAMPLED_PIXELS: Final = 1000
SAME_COLOUR: Final = 28.0  # distance under which two colours of a picture are one
TINT: Final = 14.0  # distance to the line between a colour and the background
FEWEST: Final = 0.0004  # part of the picture under which a colour is ignored
COMPARED: Final = 4000
LISTED: Final = 12
LISTED_TINTS: Final = 8
LISTED_LINES: Final = 24  # a curve is a single line: it comes after the ticks
MAX_CHARS: Final = 20_000
MAX_LINES: Final = 20_000
MM_PER_POINT: Final = 25.4 / 72


def _hex(colour: Iterable[int]) -> str:
    return "#" + "".join(f"{v:02x}" for v in colour)


def _between(colour: Colour, start: Colour, end: Colour) -> bool:
    """True for a mix of two colours, as on the edge of a line."""
    way = [e - s for s, e in zip(start, end, strict=True)]
    length = sum(w * w for w in way)
    if not length:
        return False
    part = sum((c - s) * w for c, s, w in zip(colour, start, way, strict=True)) / length
    nearest = [s + part * w for s, w in zip(start, way, strict=True)]
    return 0 < part < 1 and math.dist(colour, nearest) < TINT


def _groups(image: Image.Image) -> list[tuple[Colour, int]]:
    """Colours with their number of pixels, those that nobody would tell apart counted as one."""
    counted: Any = image.getcolors(image.width * image.height) or []
    close: dict[Colour, tuple[Colour, int]] = {}
    for count, colour in sorted(counted, reverse=True):
        key = (colour[0] >> 3, colour[1] >> 3, colour[2] >> 3)
        known, size = close.get(key, (colour, 0))
        close[key] = known, size + count
    groups: list[tuple[Colour, int]] = []
    for colour, count in sorted(close.values(), key=lambda g: -g[1])[:COMPARED]:
        for i, (known, size) in enumerate(groups):
            if math.dist(known, colour) < SAME_COLOUR:
                groups[i] = known, size + count
                break
        else:
            groups.append((colour, count))
    return sorted(groups, key=lambda g: -g[1])


def colours(image: Image.Image) -> list[dict[str, Any]]:
    """Main colours of a picture, the background first, with the part of the surface they cover.

    `tint_of` marks a mix of another colour and the background: a light line or area, or only the
    blurred edge of a line or a letter.
    """
    image = image.convert("RGB")
    largest = max(image.size)
    if largest > SAMPLED_PIXELS:
        # the nearest pixel, because an average would invent colours
        width, height = (max(1, round(side * SAMPLED_PIXELS / largest)) for side in image.size)
        image = image.resize((width, height), Image.Resampling.NEAREST)
    total = image.width * image.height
    found = [(c, n) for c, n in _groups(image) if n >= FEWEST * total]
    background = found[0][0]
    plain, tints = [], []
    for colour, count in found:
        entry = {"colour": _hex(colour), "percent": round(100 * count / total, 2)}
        source = next((c for c, _ in found if _between(colour, background, c)), None)
        if source is None:
            plain.append(entry)
        else:
            tints.append(entry | {"tint_of": _hex(source)})
    return plain[:LISTED] + tints[:LISTED_TINTS]


def _scale(matrix: Any) -> float:
    return math.sqrt(abs(matrix.a * matrix.d - matrix.b * matrix.c))


def _fonts(text: pdfium.PdfTextPage, box: Box | None) -> list[dict[str, Any]]:
    found: Counter[tuple[str, float]] = Counter()
    name = ctypes.create_string_buffer(256)
    for i in range(min(text.count_chars(), MAX_CHARS)):
        if box is not None:
            left, bottom, right, top = text.get_charbox(i)
            if not _holds(box, (left + right) / 2, (bottom + top) / 2):
                continue
        flags, matrix = ctypes.c_int(), raw.FS_MATRIX()
        size = raw.FPDFText_GetFontInfo(text, i, name, len(name), flags)
        if size <= 1 or not raw.FPDFText_GetMatrix(text, i, matrix):
            continue  # a space added by the reader has no font
        points = raw.FPDFText_GetFontSize(text, i) * _scale(matrix)
        family = name.value.decode("utf-8", "replace").rpartition("+")[2]
        found[family, round(points, 1)] += 1
    return [
        {"font": family, "pt": points, "characters": count}
        for (family, points), count in found.most_common(LISTED)
    ]


def _lines(page: pdfium.PdfPage, box: Box | None) -> list[dict[str, Any]]:
    found: Counter[tuple[float, str]] = Counter()
    shapes = page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH], max_depth=5)
    for _, shape in zip(range(MAX_LINES), shapes, strict=False):
        fill, stroked, width = ctypes.c_int(), ctypes.c_int(), ctypes.c_float()
        raw.FPDFPath_GetDrawMode(shape, fill, stroked)
        if not stroked.value or not raw.FPDFPageObj_GetStrokeWidth(shape, width):
            continue
        matrix = shape.get_matrix()
        holder = shape.container
        while holder is not None:
            matrix = matrix.multiply(holder.get_matrix())
            holder = holder.container
        if box is not None:
            left, bottom, right, top = _placed(shape)
            if not _holds(box, (left + right) / 2, (bottom + top) / 2):
                continue
        values = [ctypes.c_uint() for _ in range(4)]
        raw.FPDFPageObj_GetStrokeColor(shape, *values)
        found[round(width.value * _scale(matrix), 2), _hex(v.value for v in values[:3])] += 1
    return [
        {"pt": points, "colour": colour, "count": count}
        for (points, colour), count in found.most_common(LISTED_LINES)
    ]


def _placed(shape: pdfium.PdfObject) -> Box:
    """Bounds of a shape on the page, when it is inside a group."""
    left, bottom, right, top = shape.get_bounds()
    holder = shape.container
    while holder is not None:
        left, bottom, right, top = holder.get_matrix().on_rect(left, bottom, right, top)
        holder = holder.container
    return left, bottom, right, top


def _holds(box: Box, x: float, y: float) -> bool:
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def of_page(page: pdfium.PdfPage, area: Box | None) -> dict[str, Any]:
    """Size, fonts and lines of a page, or of a part of it given from 0 to 1 from the top left."""
    left, bottom, right, top = page.get_bbox()
    width, height = right - left, top - bottom
    box = None
    if area is not None and not page.get_rotation():
        box = (
            left + area[0] * width,
            top - area[3] * height,
            left + area[2] * width,
            top - area[1] * height,
        )
        width, height = box[2] - box[0], box[3] - box[1]
    return {
        "size_mm": [round(width * MM_PER_POINT, 1), round(height * MM_PER_POINT, 1)],
        "fonts": _fonts(page.get_textpage(), box),
        "lines": _lines(page, box),
    }
