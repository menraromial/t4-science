"""t4marks: annotations drawn over a figure, for `t4.add`.

Every mark is placed by a transform that is read again at each drawing: it stays on its data when
the figure changes size, or when the limits or the scale of an axis change. Its lines, its texts
and its rounded corners are in points.
"""

from __future__ import annotations

import colorsys
import functools
import json
import math
from collections.abc import Callable
from pathlib import Path as File
from typing import Any

import matplotlib as mpl
import numpy as np
from matplotlib.colors import to_hex, to_rgb
from matplotlib.patches import FancyArrowPatch, Patch
from matplotlib.path import Path
from matplotlib.text import Annotation, Text
from matplotlib.transforms import IdentityTransform, Transform, blended_transform_factory

OBJECTS = File(__file__).resolve().parent / "t4objects.json"
HEADS = {"end": "-|>", "both": "<|-|>", "none": "-"}
OBJECT_SIZE = 20.0  # height of an object, in points
FAR = 3.0  # widths of a panel: what is further away no longer shows after a change of limits

# corners in a square from -1 to 1
FORMS = {
    "box": [(-1, -1), (1, -1), (1, 1), (-1, 1)],
    "triangle": [(-1, -1), (1, -1), (0, 1)],
    "diamond": [(0, -1), (1, 0), (0, 1), (-1, 0)],
    "hexagon": [(-0.5, -1), (0.5, -1), (1, 0), (0.5, 1), (-0.5, 1), (-1, 0)],
    "star": [
        (radius * math.sin(k * math.pi / 5), radius * math.cos(k * math.pi / 5))
        for k, radius in enumerate([1, 0.42] * 5)
    ],
}


class Area(Transform):
    """From 0 to 1 in the area of all the panels, whose place is known once they are laid out."""

    input_dims = output_dims = 2

    def __init__(self, area: Callable[[], Any]) -> None:
        super().__init__()
        self._area = area

    def transform_non_affine(self, values: Any) -> Any:
        area = self._area()
        return np.asarray(values, float) * area.size + area.min


class Shape(Patch):
    """Outline computed in pixels at each drawing."""

    def __init__(self, outline: Callable[[], Path], **settings: Any) -> None:
        super().__init__(**settings)
        self._outline = outline

    def get_path(self) -> Path:
        return self._outline()

    def get_transform(self) -> Transform:
        return IdentityTransform()


def draw(fig: Any, marks: list[dict], area: Callable[[], Any], font: Callable) -> list[list]:
    """Add the marks to a figure. Gives the artists of each one, none if it cannot be seen."""
    return [_draw(fig, mark, area, font) for mark in marks]


def _draw(fig: Any, mark: dict, area: Callable[[], Any], font: Callable) -> list:
    panel = mark.get("panel", 1)
    if panel > len(fig.axes):
        return []
    ax = fig.axes[panel - 1] if panel else None
    place = Area(area)
    if ax is not None:
        data = mark.get("units") != "panel" and ax.name == "rectilinear"
        place = ax.transData if data else ax.transAxes
        given = [mark[k] for k in ("at", "start", "end") if k in mark] + mark.get("points", [])
        if data and given:
            with np.errstate(all="ignore"):
                there = (ax.transData - ax.transAxes).transform(np.asarray(given, float))
            if not np.isfinite(there).all() or (np.abs(there - 0.5) > FAR).all(axis=0).any():
                return []
    artists = _KINDS[mark["kind"]](fig, ax, mark, place, font)
    front = mark.get("order") != "back"
    for artist in artists:
        artist.set_zorder(50 if front else (0.5 if ax is not None else -1))
        artist.set_clip_on(False)
        # added as it is: neither the limits of the axes nor the layout depend on it
        (ax if ax is not None else fig).add_artist(artist)
        artist.set_clip_on(False)
        artist.set_in_layout(False)
    return artists


def _ink() -> str:
    return mpl.rcParams["text.color"]


def _pen(mark: dict, width: float) -> dict:
    found = {
        "edgecolor": mark.get("color", _ink()),
        "linewidth": mark.get("width", width),
        "linestyle": mark.get("line", "-"),
        "joinstyle": "round",
    }
    return found | ({"alpha": mark["opacity"]} if "opacity" in mark else {})


def _pixels(fig: Any, points: float) -> float:
    return points * fig.get_figure(root=True).dpi / 72


def _arrow(fig: Any, _ax: Any, mark: dict, place: Transform, _font: Callable) -> list:
    width = mark.get("width", 1)
    head = mark.get("head", "end" if mark["kind"] == "arrow" else "none")
    tip = ",head_length=.45,head_width=.2" if head != "none" else ""
    arrow = FancyArrowPatch(
        mark["start"],
        mark["end"],
        arrowstyle=HEADS[head] + tip,
        connectionstyle=f"arc3,rad={mark.get('bend', 0)}",
        mutation_scale=8 + 3 * width,
        shrinkA=0,
        shrinkB=0,
        transform=place,
        **_pen(mark, 1),
        facecolor=mark.get("color", _ink()) if head != "none" else "none",
        capstyle="butt",
    )
    return [arrow]


def _corners(fig: Any, mark: dict, place: Transform) -> tuple[np.ndarray, np.ndarray]:
    """Centre and half sizes of the rectangle between two places, in pixels."""
    ends = place.transform(np.asarray([mark["start"], mark["end"]], float))
    return ends.mean(axis=0), np.abs(ends[1] - ends[0]) / 2


def _turned(points: np.ndarray, degrees: float) -> np.ndarray:
    angle = math.radians(degrees)
    turn = np.array([[math.cos(angle), math.sin(angle)], [-math.sin(angle), math.cos(angle)]])
    return points @ turn


def _form(fig: Any, _ax: Any, mark: dict, place: Transform, _font: Callable) -> list:
    def outline() -> Path:
        centre, half = _corners(fig, mark, place)
        if mark["kind"] == "ellipse":
            circle = Path.unit_circle()
            vertices = _turned(circle.vertices * half, mark.get("rotation", 0))
            return Path(vertices + centre, circle.codes)
        corners = np.array(FORMS[mark["kind"]], float) * half
        path = _rounded(corners, _pixels(fig, mark.get("round", 0)))
        return Path(_turned(path.vertices, mark.get("rotation", 0)) + centre, path.codes)

    return [Shape(outline, facecolor=mark.get("fill", "none"), **_pen(mark, 1))]


def _rounded(corners: np.ndarray, radius: float) -> Path:
    """Closed line through the corners, each one rounded."""
    vertices: list[Any] = []
    codes: list[int] = []
    count = len(corners)
    for i, corner in enumerate(corners):
        before, after = corners[i - 1] - corner, corners[(i + 1) % count] - corner
        lengths = np.hypot(*before), np.hypot(*after)
        cut = min(radius, *(length / 2 for length in lengths))
        if cut <= 0:
            vertices.append(corner)
            codes.append(Path.LINETO)
            continue
        enter, leave = corner + before / lengths[0] * cut, corner + after / lengths[1] * cut
        vertices += [enter, corner, leave]
        codes += [Path.LINETO, Path.CURVE3, Path.CURVE3]
    codes[0] = Path.MOVETO
    return Path([*vertices, vertices[0]], [*codes, Path.CLOSEPOLY])


def _bracket(fig: Any, _ax: Any, mark: dict, place: Transform, _font: Callable) -> list:
    """Line with two short ends, on the left of its direction."""

    def outline() -> Path:
        start, end = place.transform(np.asarray([mark["start"], mark["end"]], float))
        along = (end - start) / max(np.hypot(*(end - start)), 1e-9)
        side = np.array([along[1], -along[0]]) * _pixels(fig, mark.get("size", 4))
        return Path([start + side, start, end, end + side])

    return [Shape(outline, facecolor="none", capstyle="butt", **_pen(mark, 0.8))]


def _across(ax: Any, mark: dict, place: Transform) -> tuple[str, Transform]:
    """Axis of a band or a rule, and the places along it and across the panel."""
    name = "x" if mark.get("x") is not None else "y"
    if ax is None:
        return name, place
    pair = (place, ax.transAxes) if name == "x" else (ax.transAxes, place)
    return name, blended_transform_factory(*pair)


def _band(_fig: Any, ax: Any, mark: dict, place: Transform, _font: Callable) -> list:
    name, across = _across(ax, mark, place)
    low, high = sorted(mark[name])

    def outline() -> Path:
        first, last = ((low, 0), (high, 1)) if name == "x" else ((0, low), (1, high))
        ends = across.transform(np.array([first, last], float))
        if ax is not None:
            box = ax.get_window_extent()
            ends = np.clip(ends, box.min, box.max)
        (left, bottom), (right, top) = ends
        around = [(left, bottom), (right, bottom), (right, top), (left, top), (left, bottom)]
        return Path(around, closed=True)

    edge = _pen(mark, 0.8) if "color" in mark else {"linewidth": 0, "alpha": mark.get("opacity", 1)}
    return [Shape(outline, facecolor=mark.get("fill", "#eceff4"), **edge)]


def _rule(_fig: Any, ax: Any, mark: dict, place: Transform, _font: Callable) -> list:
    name, across = _across(ax, mark, place)

    def outline() -> Path:
        value = mark[name]
        ends = ((value, 0), (value, 1)) if name == "x" else ((0, value), (1, value))
        found = across.transform(np.array(ends, float))
        if ax is not None:
            box = ax.get_window_extent()
            axis = 0 if name == "x" else 1
            if not box.min[axis] - 1 <= found[0][axis] <= box.max[axis] + 1:
                found[:] = box.min
        return Path(found)

    return [Shape(outline, facecolor="none", capstyle="butt", **_pen(mark, 0.8))]


def _drawn_by_hand(_fig: Any, _ax: Any, mark: dict, place: Transform, _font: Callable) -> list:
    """Curve through the points (Catmull and Rom)."""

    def outline() -> Path:
        points = place.transform(np.asarray(mark["points"], float))
        if len(points) < 3:
            return Path(points)
        around = np.vstack([points[:1], points, points[-1:]])
        vertices, codes = [points[0]], [Path.MOVETO]
        for i in range(1, len(around) - 2):
            vertices += [
                around[i] + (around[i + 1] - around[i - 1]) / 6,
                around[i + 1] - (around[i + 2] - around[i]) / 6,
                around[i + 1],
            ]
            codes += [Path.CURVE4] * 3
        return Path(vertices, codes)

    return [Shape(outline, facecolor=mark.get("fill", "none"), capstyle="round", **_pen(mark, 1))]


def _text(_fig: Any, _ax: Any, mark: dict, place: Transform, font: Callable) -> list:
    look: dict[str, Any] = {
        "color": mark.get("color", _ink()),
        "fontsize": mark.get("size", mpl.rcParams["legend.fontsize"]),
        "fontweight": "bold" if mark.get("bold") else "normal",
        "fontstyle": "italic" if mark.get("italic") else "normal",
        "rotation": mark.get("rotation", 0),
        "ha": "center",
        "va": "center",
    }
    if "opacity" in mark:
        look["alpha"] = mark["opacity"]
    if mark.get("font"):
        look["fontfamily"] = font(mark["font"])
    # the width of a text that points at something is the one of its arrow
    edge = mark.get("width", 0) if "to" not in mark or "round" in mark else 0
    if edge or mark.get("fill", "none") != "none":
        look["bbox"] = {
            "boxstyle": f"round,pad=0.35,rounding_size={mark.get('round', 2) / 8}",
            "facecolor": mark.get("fill", "none"),
            "edgecolor": mark.get("color", _ink()) if edge else "none",
            "linewidth": edge,
            "linestyle": mark.get("line", "-"),
        }
    if "to" not in mark:
        return [Text(*mark["at"], mark["text"], transform=place, **look)]
    arrow = {
        "arrowstyle": "-|>,head_length=.35,head_width=.16",
        "color": mark.get("color", _ink()),
        "linewidth": mark.get("width", 0.8),
        "connectionstyle": f"arc3,rad={mark.get('bend', 0)}",
        "shrinkA": 1,
        "shrinkB": 1,
        "mutation_scale": 10,
    }
    return [
        Annotation(
            mark["text"], mark["to"], mark["at"], xycoords=place, textcoords=place,
            arrowprops=arrow, annotation_clip=False, **look,
        )
    ]  # fmt: skip


@functools.cache
def _objects() -> dict[str, Any]:
    return json.loads(OBJECTS.read_text(encoding="utf-8"))


def objects() -> list[str]:
    return list(_objects())


def _shades(color: str) -> dict[str, str]:
    """Colours of a drawn object, mixed as in the library of the diagrams."""

    def mix(share: float, with_: str) -> str:
        pairs = zip(to_rgb(color), to_rgb(with_), strict=True)
        return to_hex([share * a + (1 - share) * b for a, b in pairs])

    ink = "#1a1a1a"
    return {
        "face": to_hex(color), "lit": mix(0.45, "white"), "dim": mix(0.84, ink),
        "deep": mix(0.45, ink), "ink": ink,
    }  # fmt: skip


def pale(color: str) -> str:
    """The same hue, light enough for the inside of an object."""
    hue, light, full = colorsys.rgb_to_hls(*to_rgb(color))
    return to_hex(colorsys.hls_to_rgb(hue, max(light, 0.84), full))


def _object(fig: Any, _ax: Any, mark: dict, place: Transform, _font: Callable) -> list:
    if mark["name"] not in _objects():
        raise ValueError(f"unknown object: {mark['name']}")
    wide, high, own, parts = _objects()[mark["name"]]
    shades = _shades(pale(mark["color"]) if "color" in mark else own)
    size = mark.get("size", OBJECT_SIZE)

    def outline(vertices: np.ndarray, codes: list[int]) -> Callable[[], Path]:
        def built() -> Path:
            centre = place.transform(np.asarray([mark["at"]], float))[0]
            moved = (vertices - (wide / 2, high / 2)) * (1, -1) * _pixels(fig, size) / high
            return Path(_turned(moved, mark.get("rotation", 0)) + centre, codes)

        return built

    drawn = []
    for fill, stroke, width, dash, vertices, codes in parts:
        pen: dict[str, Any] = {"linewidth": 0}
        if stroke:
            pen = {
                "edgecolor": shades.get(stroke, stroke),
                "linewidth": width * size / high,
                "capstyle": "round",
                "joinstyle": "round",
            }
            if dash:
                pen["linestyle"] = (0, [d / width for d in dash])
        if "opacity" in mark:
            pen["alpha"] = mark["opacity"]
        color = shades.get(fill, fill) if fill else "none"
        points = np.array(vertices, float).reshape(-1, 2)
        drawn.append(Shape(outline(points, codes), facecolor=color, **pen))
    return drawn


_KINDS: dict[str, Callable[..., list]] = {
    "text": _text,
    "object": _object,
    "arrow": _arrow,
    "line": _arrow,
    "bracket": _bracket,
    **dict.fromkeys(("box", "ellipse", "triangle", "diamond", "hexagon", "star"), _form),
    "band": _band,
    "rule": _rule,
    "pen": _drawn_by_hand,
}
KINDS = tuple(_KINDS)
