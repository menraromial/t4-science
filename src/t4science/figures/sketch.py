"""Where the blocks and the lines of a diagram are on its image, to change them by hand.

The log of LaTeX holds the position of each node and the route of each line, written by
diagram-nodes.tex. They are matched here with the statements of the source.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from t4science.figures import tikz
from t4science.figures.templates import KIT_DIR, Look

FILE: Final = "sketch.json"
POINT: Final = 72 / 72.27  # of TeX, in points of a PDF
MM: Final = 25.4 / 72
CORNERS: Final = r"\|([-\d.]+)pt" * 4
NODE: Final = re.compile(rf"^T4 node (\d+){CORNERS}\|([-\d.]+)pt\|([-\d.]+)pt\|(.*)$", re.M)
PATH: Final = re.compile(r"^T4 path (\d+)\|(.*)$", re.M)
PICTURE: Final = re.compile(rf"^T4 picture {CORNERS}\|([-\d.]+)\|([-\d.]+)", re.M)
TOKEN: Final = re.compile(r"syssoftpath@(\w+)token\s*\{([-\d.]+)pt\}\s*\{([-\d.]+)pt\}")
MACRO: Final = re.compile(r"\\[A-Za-z]+\s*")
ANONYMOUS: Final = "tikz@f@"
STEPS: Final = 6  # segments that stand for a curve

Point = tuple[float, float]
Place = Callable[[str | float, str | float], Point]


class Shape(BaseModel):
    """Place of an element, in millimetres from the top left corner of the image."""

    model_config = ConfigDict(extra="ignore")

    id: int
    """Rank of the element in the source, -1 when only its line is known."""
    line: int
    name: str = ""
    """Name of this block, when a loop draws several of them."""
    box: tuple[float, float, float, float] | None = None  # left, top, width, height
    drawing: tuple[float, float] | None = None
    """Size of a drawn object, whose box also holds its text."""
    routes: list[list[Point]] = Field(default_factory=list)


class Sketch(BaseModel):
    """Geometry of a drawn diagram, in the millimetres of its source."""

    model_config = ConfigDict(extra="ignore")

    width: float
    height: float
    left: float  # coordinates of the top left corner in the source, upwards
    top: float
    count: int = 0  # number of elements in the source that was drawn
    colours: dict[str, str] = Field(default_factory=dict)
    objects: list[str] = Field(default_factory=list)
    """Names of the objects that the source draws itself."""
    shapes: list[Shape] = Field(default_factory=list)


def read(out: Path) -> Sketch | None:
    try:
        return Sketch.model_validate_json((out / FILE).read_bytes())
    except (FileNotFoundError, ValidationError):
        return None


def make(log: str, source: str, page: Point, look: Look) -> Sketch | None:
    """Sketch of a page of this size. Its margin is the same on each side of the picture."""
    pictures = PICTURE.findall(log)
    if len(pictures) != 1:
        return None
    *corners, across, up = (float(v) for v in pictures[0])
    if across <= 0 or up <= 0:  # a picture drawn upside down
        return None
    left, bottom, right, top = (v * POINT for v in corners)
    left -= (page[0] - (right - left)) / 2
    top += (page[1] - (top - bottom)) / 2
    # the millimetres of a picture drawn with a scale are smaller
    scale = MM / across, MM / up

    def place(x: str | float, y: str | float) -> Point:
        across_mm = (float(x) * POINT - left) * scale[0]
        return round(across_mm, 2), round((top - float(y) * POINT) * scale[1], 2)

    parts = tikz.parts(source)
    return Sketch(
        width=round(page[0] * scale[0], 2),
        height=round(page[1] * scale[1], 2),
        left=round(left * scale[0], 2),
        top=round(top * scale[1], 2),
        colours=palette(look.colors, look.ink),
        count=len(parts),
        objects=tikz.own_objects(source),
        shapes=_shapes(log, parts, place),
    )


def _shapes(log: str, parts: list[tikz.Part], place: Place) -> list[Shape]:
    nodes = []
    for line, x0, y0, x1, y1, wide, high, name in NODE.findall(log):
        (left, top), (right, bottom) = place(x0, y1), place(x1, y0)
        box = (left, top, round(right - left, 2), round(bottom - top, 2))
        known = "" if name.startswith(ANONYMOUS) else name
        drawing = None
        if float(wide):
            (a, b), (c, d) = place(0, high), place(wide, 0)
            drawing = round(c - a, 2), round(d - b, 2)
        nodes.append(Shape(id=-1, line=int(line), name=known, box=box, drawing=drawing))
    lines = []
    for line, tokens in PATH.findall(log):
        if routes := _routes(tokens, place):
            lines.append(Shape(id=-1, line=int(line), routes=routes))
    _name(nodes, parts)
    _count(nodes, [(i, p) for i, p in enumerate(parts) if p.kind == "node"])
    _count(lines, [(i, p) for i, p in enumerate(parts) if p.kind == "line"])
    # the symbols that a style draws in a node are not lines of the source
    return nodes + [line for line in lines if line.id >= 0]


def _name(nodes: list[Shape], parts: list[tikz.Part]) -> None:
    """Match the nodes that have a name. A loop gives one to each of its copies."""
    exact = {p.name: i for i, p in enumerate(parts) if p.name and not MACRO.search(p.name)}
    patterns = [
        (re.compile(".+?".join(map(re.escape, MACRO.split(p.name)))), p.line, i)
        for i, p in enumerate(parts)
        if p.name and MACRO.search(p.name)
    ]
    # `in\name` before `\name`, which would take its copies
    patterns.sort(key=lambda p: -len(p[0].pattern))
    for node in nodes:
        if not node.name:
            continue
        node.id = exact.get(node.name, -1)
        if node.id < 0:
            found = (i for p, line, i in patterns if line == node.line and p.fullmatch(node.name))
            node.id = next(found, -1)


def _count(shapes: list[Shape], parts: list[tuple[int, tikz.Part]]) -> None:
    """Match the others by their line and their order, when the numbers agree."""
    waiting: dict[int, list[int]] = defaultdict(list)
    left: dict[int, list[Shape]] = defaultdict(list)
    for rank, part in parts:
        if part.kind == "line" or not part.name:
            waiting[part.line].append(rank)
    for shape in shapes:
        if shape.id < 0 and not shape.name:
            left[shape.line].append(shape)
    for line, ranks in waiting.items():
        found = left[line]
        if len(found) % len(ranks) == 0:
            for index, shape in enumerate(found):
                shape.id = ranks[index % len(ranks)]


def _routes(tokens: str, place: Place) -> list[list[Point]]:
    """Broken lines that follow a path."""
    routes: list[list[Point]] = []
    control: list[Point] = []
    corner = (0.0, 0.0)
    for kind, x, y in TOKEN.findall(tokens):
        if kind == "rectcorner":
            corner = float(x), float(y)
            continue
        if kind == "rectsize":
            x0, y0 = corner
            x1, y1 = x0 + float(x), y0 + float(y)
            corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
            routes.append([place(*c) for c in corners])
            continue
        point = place(x, y)
        if kind == "moveto":
            routes.append([point])
        elif not routes:
            continue
        elif kind in {"lineto", "closepath"}:
            routes[-1].append(point)
        elif kind.startswith("curvetosupport"):
            control.append(point)
        elif kind == "curveto":
            if len(control) == 2:
                routes[-1] += _curve(routes[-1][-1], control[0], control[1], point)
            control = []
    return [r for r in routes if len(r) > 1]


def _curve(a: Point, b: Point, c: Point, d: Point) -> list[Point]:
    found = []
    for step in range(1, STEPS + 1):
        t = step / STEPS
        weights = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3
        x = sum(w * p[0] for w, p in zip(weights, (a, b, c, d), strict=True))
        y = sum(w * p[1] for w, p in zip(weights, (a, b, c, d), strict=True))
        found.append((round(x, 2), round(y, 2)))
    return found


def palette(colours: list[str] | None, ink: str | None = None) -> dict[str, str]:
    """Colours that a source can name, as the drawing library makes them."""
    library = (KIT_DIR / "t4diagram.sty").read_text(encoding="utf-8")
    found = {"white": "#ffffff"}
    for name, value in re.findall(r"^\\definecolor\{(\w+)\}\{HTML\}\{(\w+)\}", library, re.M):
        found[name] = f"#{value.lower()}"
    if ink:
        found["ink"] = ink.lower()
    if not colours:
        given = re.search(r"^\\diagramcolors\{([^}]+)\}", library, re.M)
        colours = [f"#{c}" for c in given.group(1).split(",")] if given else []
    for number in range(1, 9 if colours else 1):
        colour = colours[(number - 1) % len(colours)]
        found[f"series{number}"] = colour.lower()
        found[f"tint{number}"] = _mixed(colour, 0.24, 255)
        found[f"deep{number}"] = _mixed(colour, 0.75, 0)
    return found


def _mixed(colour: str, share: float, other: int) -> str:
    parts = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(share * p + (1 - share) * other):02x}" for p in parts)
