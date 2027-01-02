"""t4fig: link between a figure script, the chosen publication template and the exports.

The script can be run again without the application. It only needs the `kit/` folder and the
figure.json file next to it.

    import t4fig as t4
    import paperfig as fp

    t4.style()
    fig, ax = t4.figure(1, 1, height=2.4)
    data = pandas.read_csv(t4.path("measurements.csv.gz"))
    ...
    t4.result("median", data.latency.median(), "ms")
    t4.change("p1.curve1", color="#c0392b", width=1.6)
    t4.add("arrow", panel=1, start=(120, 3.5), end=(150, 4.2))
    t4.export(fig)
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import os
import re
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

import matplotlib
import paperfig as fp

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import t4marks
import t4style
from cycler import cycler
from matplotlib.collections import PathCollection
from matplotlib.text import Text
from matplotlib.transforms import Bbox

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent.parent  # data folder opened in the application
FOLDER = Path(sys.argv[0]).resolve().parent  # folder of the figure
TEMPLATES = json.loads((KIT / "templates.json").read_text(encoding="utf-8"))
MARGIN = 0.02  # margin around the drawing, in inches
OVERLAP_TOLERANCE = 0.12  # share of the smaller text covered before a defect is reported

MAX_RESULTS = 40

_read_files: set[str] = set()
_results: dict[tuple[str, str], dict] = {}
_fonts: dict[str, str] = {}  # fonts of some texts, by role
_captured: list | None = None  # figures kept by the worker instead of being written
_changes: dict = {}  # asked by the script with `change` and `add`
_wanted_width: float | None = None  # of this figure, in inches, in place of the one of its style


def _settings() -> dict:
    file = FOLDER / "figure.json"
    read = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    return {"template": "sigmetrics", "width": "full", "decimal_comma": False} | read


def _template() -> dict:
    """Style of the figure, or the general one if it is no longer there.

    `drawn_as` holds the style of a copy made for a document."""
    settings = _settings()
    return settings.get("drawn_as") or TEMPLATES.get(settings["template"]) or TEMPLATES["article"]


def _look() -> dict:
    return _template().get("look") or {}


def _drawing_mark() -> str:
    """Tells the application whether the style has changed since the drawing."""
    told = ("name", "kind", "notes", "source", "sources", "read_on")
    drawn = {k: v for k, v in _template().items() if k not in told}
    return hashlib.sha256(json.dumps(drawn, sort_keys=True).encode()).hexdigest()[:12]


def width() -> float:
    """Final width of the figure, in inches: the one of its style unless it has its own."""
    if _wanted_width and not _settings().get("drawn_as"):
        return _wanted_width
    widths = _template()["widths_in"]
    return widths.get(_settings()["width"], widths["full"])


def __getattr__(name: str):
    """Former French function names, kept for the scripts written before version 0.2."""
    if name.startswith("_"):
        raise AttributeError(name)
    import figpapier

    if name not in figpapier.T4_FUNCTIONS:
        raise AttributeError(f"t4fig has no function {name}")
    return globals()[name]


# before the script reads fp.SERIES, which can come before the call to `style`
if _look().get("colors"):
    fp.use_colors(_look()["colors"])
if _look().get("ink"):
    fp.INK = _look()["ink"]


# --- data ---------------------------------------------------------------------


def _locate(name: str) -> tuple[str, Path, str]:
    """Prefix, folder and rest of a name: "@alias/file" is in a folder added to the project."""
    if not name.startswith("@"):
        return "", ROOT, name
    alias, _, rest = name[1:].partition("/")
    folders = json.loads((KIT.parent / "folders.json").read_text(encoding="utf-8"))
    if alias not in folders:
        raise FileNotFoundError(name)
    return f"@{alias}/", Path(folders[alias]), rest


def path(name: str) -> Path:
    """Absolute path of a project file, such as "runs.csv" or "@other-folder/runs.csv".
    "archive.zip::member" extracts the member."""
    archive, _, member = name.partition("::")
    _, folder, rest = _locate(archive)
    file = folder / rest
    if not file.exists():
        raise FileNotFoundError(name)
    _read_files.add(name)
    return _extract(file, member) if member else file


def paths(pattern: str) -> list[Path]:
    """Sorted paths of the project files that match a pattern, such as "profiles/*.yaml" or
    "@other-folder/*.csv"."""
    prefix, folder, rest = _locate(pattern)
    found = sorted(p for p in folder.glob(rest) if p.is_file() and not p.is_relative_to(KIT.parent))
    if not found:
        raise FileNotFoundError(pattern)
    _read_files.update(f"{prefix}{p.relative_to(folder)}" for p in found)
    return found


def _extract(archive: Path, member: str) -> Path:
    target = Path(tempfile.mkdtemp()) / Path(member).name
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            target.write_bytes(z.read(member))
    else:
        with tarfile.open(archive) as t:
            stream = t.extractfile(member)
            if stream is None:
                raise FileNotFoundError(member)
            target.write_bytes(stream.read())
    return target


# --- results ------------------------------------------------------------------


def result(key: str, value: float, unit: str = "", group: str = "") -> None:
    """Record a computed number, quoted in the explanation of the figure. `key`: lowercase letters
    without accents, digits and underscores ("median_latency"). `group`: the category concerned,
    which may come from the data."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", key) or key == "group":
        raise ValueError(f"invalid result key: {key}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"result {key} is not a finite number")
    identity = (key, str(group)[:120])
    if identity not in _results and len(_results) >= MAX_RESULTS:
        raise ValueError(f"more than {MAX_RESULTS} results")
    _results[identity] = {
        "key": key,
        "value": number,
        "unit": str(unit)[:30],
        "group": identity[1],
    }


# --- layout -------------------------------------------------------------------


LOOKS = (
    "colors", "ink", "background", "line_width", "marker_size", "axis_width", "frame", "ticks",
    "grid", "grid_line", "grid_color", "legend_frame",
)  # fmt: skip


def style(fonts: dict | None = None, **kw) -> None:
    """Apply the style of the figure (font, sizes, lines, colours). What is given here is for this
    figure only: `size` of the text in points, `font="Name"`, `fonts={"title": ..., "labels": ...,
    "ticks": ..., "legend": ..., "annotations": ...}`, `colors=[...]` (then fp.SERIES holds them),
    `ink`, `background`, `line_width`, `marker_size`, `axis_width`, `frame` ("open", "closed",
    "none"), `ticks` ("out", "in", "none"), `grid` ("none", "x", "y", "xy"), `grid_line`,
    `grid_color`, `legend_frame`."""
    global _fonts
    g = _template()
    own = {k: kw.pop(k) for k in LOOKS if k in kw}
    look = _look() | own
    if "colors" in own:
        fp.use_colors(own["colors"])
    if "ink" in own:
        fp.INK = own["ink"]
    options = {
        "size": g["size"],
        "font": look.get("font") or t4style.kit_font(),
        "template": g["style"],
        "decimal_comma": _settings()["decimal_comma"],
    }
    options |= kw
    # a font given for the whole figure also replaces those of the style
    _fonts = ({} if kw.get("font") else look.get("fonts") or {}) | (fonts or {})
    fp.style(**options)
    # matplotlib only looks for a missing character in the fonts that are named here
    plt.rcParams["font.family"] = t4style.font_family(plt.rcParams["font.sans-serif"][0])
    _apply_look(look)
    plt.rcParams["savefig.bbox"] = None  # the final size is set by export()
    plt.rcParams["svg.hashsalt"] = "t4"  # same SVG from one run to the next


def _apply_look(look: dict) -> None:
    """Settings of a style that go further than those of `paperfig.style`."""
    rc = plt.rcParams
    if look.get("colors"):
        rc["axes.prop_cycle"] = cycler(color=look["colors"])
    if look.get("ink"):
        for key in ("text.color", "axes.labelcolor", "axes.edgecolor", "xtick.color"):
            rc[key] = look["ink"]
        rc["ytick.color"] = look["ink"]
    if look.get("background"):
        rc["axes.facecolor"] = look["background"]
    if look.get("line_width"):
        rc["lines.linewidth"] = look["line_width"]
    if look.get("marker_size"):
        rc["lines.markersize"] = look["marker_size"]
    if look.get("axis_width"):
        for key in ("axes.linewidth", "xtick.major.width", "ytick.major.width"):
            rc[key] = look["axis_width"]
    if look.get("frame"):
        for side in ("left", "bottom", "right", "top"):
            shown = {"closed": True, "none": False, "open": side in ("left", "bottom")}
            rc[f"axes.spines.{side}"] = shown[look["frame"]]
    for axis in ("xtick", "ytick"):
        if look.get("ticks") == "none":
            rc[f"{axis}.major.size"] = rc[f"{axis}.minor.size"] = 0
        elif look.get("ticks"):
            rc[f"{axis}.direction"] = look["ticks"]
    if look.get("grid"):
        rc["axes.grid"] = look["grid"] != "none"
        if look["grid"] != "none":
            rc["axes.grid.axis"] = {"xy": "both"}.get(look["grid"], look["grid"])
        rc["axes.axisbelow"] = True
    if look.get("grid_line"):
        rc["grid.linestyle"] = look["grid_line"]
    if look.get("grid_color"):
        rc["grid.color"] = look["grid_color"]
    if look.get("legend_frame") is not None:
        rc["legend.frameon"] = look["legend_frame"]


def figure(
    rows: int = 1, cols: int = 1, height: float | None = None, width: float | None = None, **kw
):
    """Grid of panels. `height` in inches. The width is the one of the style; give `width`, in
    inches, only for a figure whose form needs another one."""
    global _wanted_width
    _wanted_width = width or _wanted_width
    return fp.figure(rows, cols, width=globals()["width"](), height=height, **kw)


# --- changes ------------------------------------------------------------------


def change(target: str, /, **settings) -> None:
    """Change the look of a part of the figure once it is drawn. `target`: "figure", "axes" (every
    panel), "p1" (a panel), "p1.x" (an axis), "#2f6db5" (the series of this colour), "p1.curve2",
    "p1.x_label", "legend1". The user's changes on the image are written with it."""
    part = t4style.part_of(target)
    known = t4style.SETTINGS[part].split()
    if unknown := [k for k in settings if k not in known]:
        raise TypeError(f"{target} has no setting {unknown[0]}, but {', '.join(known)}")
    _record({part: settings if part in ("figure", "axes") else {target: settings}})


def add(kind: str, /, **settings) -> None:
    """Draw an annotation over the figure: "text", "arrow", "line", "bracket", "box", "ellipse",
    "triangle", "diamond", "hexagon", "star", "band", "rule", "pen" or "object". A place is in the
    units of the axes of `panel` (1 by default), from 0 to 1 in it with `units="panel"`, or from 0
    to 1 over all the panels with `panel=0`. `at` and `text` (and `to`, what an arrow points at),
    `start` and `end`, `x` or `y` for a rule (a value) and a band (two), `points`, or `at` and
    `name`. Look: color, fill, width, line, opacity, head ("end", "both", "none"), bend, round,
    size, bold, italic, font, rotation, order ("front", "back")."""
    if kind not in t4marks.KINDS:
        raise ValueError(f"unknown annotation: {kind}. Known: {', '.join(t4marks.KINDS)}")
    # the application changes those whose values are constants, and says which lines they are on
    lines = os.environ.get("T4_MARKS")
    line = str(sys._getframe(1).f_lineno)
    computed = _captured is not None or (lines is not None and line not in lines.split())
    _record({"marks": [{"kind": kind} | settings | ({"computed": True} if computed else {})]})


def _record(asked: dict) -> None:
    global _changes, _wanted_width
    _changes = t4style.merged(_changes, asked)
    _wanted_width = (_changes.get("figure") or {}).get("width") or _wanted_width


def _box(fig) -> Bbox:
    """Extent of the drawing in inches, including legends moved by hand."""
    renderer = fig.canvas.get_renderer()
    free = [leg.get_window_extent(renderer) for leg in t4style.moved_legends(fig)]
    for artist in itertools.chain.from_iterable(_marks(fig)):
        box = artist.get_window_extent(renderer)
        if np.isfinite(box.get_points()).all():
            free.append(box)
    in_inches = fig.dpi_scale_trans.inverted()
    return Bbox.union([fig.get_tightbbox(renderer), *(b.transformed(in_inches) for b in free)])


def _marks(fig) -> list[list]:
    """Annotations drawn over the figure."""
    return getattr(fig, "_t4_marks", [])


def _fit(fig) -> Bbox:
    """Adjust the width until the drawing, legends included, has the wanted width."""
    target = width()
    layout = fig.get_layout_engine()
    for _ in range(8):
        t4style.shift_texts(fig, active=False)
        if layout is not None:
            layout.execute(fig)
        t4style.shift_texts(fig, active=True)
        box = _box(fig)
        shift = target - (box.width + 2 * MARGIN)
        if abs(shift) < 0.004:
            break
        fig.set_figwidth(max(fig.get_figwidth() + shift, 0.5))
    fig.set_layout_engine("none")  # the layout is done, the exports reuse it as it is
    fig.canvas.draw()  # places the legend texts, whose position the check reads
    center = (box.x0 + box.x1) / 2
    return Bbox([[center - target / 2, box.y0 - MARGIN], [center + target / 2, box.y1 + MARGIN]])


def export(fig) -> None:
    """Write out/figure.{pdf,svg,png}, the report, the list of files read and the results."""
    if _captured is not None:
        _captured.append(fig)
        return
    prepare(fig)  # same starting point as in the worker, for an identical drawing
    file = FOLDER / "style.json"  # changes of the versions before 0.6.1, now in the script
    former = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    write(fig, t4style.merged(former, _changes))


def capture(run):
    """Run a script and return its figure without writing it."""
    global _captured
    _captured = []
    run()
    if not _captured:
        raise RuntimeError("The script ended without calling t4.export(fig).")
    return _captured[-1]


def prepare(fig) -> None:
    """Give the figure its width and load the fonts, so that copies are fast."""
    layout = fig.get_layout_engine()
    _fit(fig)
    fig.set_layout_engine(layout)


def recorded() -> dict:
    """Changes that the script computes, which the application leaves to it."""
    return _changes


def write(fig, edits: dict, *, full: bool = True) -> None:
    """Apply the changes, then write the preview and, if `full`, the exports."""
    global _wanted_width
    out = FOLDER / "out"
    out.mkdir(exist_ok=True)
    _wanted_width = (edits.get("figure") or {}).get("width") or _wanted_width
    elements = t4style.apply(fig, edits, _fonts)
    marks = edits.get("marks") or []
    fig._t4_marks = t4marks.draw(
        fig, marks, lambda: t4style.plot_area(fig), lambda name: t4style.font_family(name)
    )
    frame = _fit(fig)
    report = _check(fig, frame)
    drawn = zip(marks, _marks(fig), strict=True)
    own = [artists for mark, artists in drawn if not mark.get("computed")]
    description = t4style.describe(fig, elements, frame) | {
        "fonts": _fonts,
        "marks": _describe_marks(fig, frame, own),
    }
    (out / "elements.json").write_text(
        json.dumps(description, ensure_ascii=False), encoding="utf-8"
    )
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    t4style.tag(fig, elements)
    for rank, artists in enumerate(own, 1):
        for artist in artists:
            artist.set_gid(f"{t4style.PREFIX}mark{rank}")
    paper = (edits.get("figure") or {}).get("background") or "white"
    with plt.rc_context({"svg.fonttype": "path"}):  # same drawing on every screen
        fig.savefig(
            out / "preview.svg", bbox_inches=frame, facecolor=paper, metadata={"Date": None}
        )
    if not full:
        return
    undated = {"pdf": {"CreationDate": None}, "svg": {"Date": None}, "png": {}}
    for ext, meta in undated.items():
        fig.savefig(
            out / f"figure.{ext}", bbox_inches=frame, facecolor=paper, dpi=300, metadata=meta
        )
    (out / "data.json").write_text(
        json.dumps(sorted(_read_files), ensure_ascii=False), encoding="utf-8"
    )
    (out / "results.json").write_text(
        json.dumps(list(_results.values()), ensure_ascii=False), encoding="utf-8"
    )


def _describe_marks(fig, frame: Bbox, marks: list[list]) -> list[dict]:
    """Box of each annotation that the application can change, in points from the top left."""
    found = []
    scale = fig.dpi / 72
    for rank, artists in enumerate(marks, 1):
        boxes = [a.get_window_extent() for a in artists]
        boxes = [b for b in boxes if np.isfinite(b.get_points()).all()]
        if boxes:
            b = Bbox.union(boxes)
            x, y = b.x0 / scale - frame.x0 * 72, frame.y1 * 72 - b.y1 / scale
            box = [round(v, 2) for v in (x, y, b.width / scale, b.height / scale)]
            found.append({"id": f"mark{rank}", "box": box})
    return found


# --- checks -------------------------------------------------------------------


def _subfigures(fig):
    yield fig
    for sub in fig.subfigs:
        yield from _subfigures(sub)


def _axes_texts(ax):
    yield from (("title", t) for t in (ax.title, ax._left_title, ax._right_title))
    if ax.axison:
        for name, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
            if not axis.get_visible():
                continue
            yield f"{name} label", axis.label
            yield f"{name} multiplier", axis.get_offset_text()
            for tick in axis._update_ticks():
                yield from ((f"{name} tick", t) for t in (tick.label1, tick.label2))
    yield from (("annotation", t) for t in ax.texts)
    for legend in [ax.get_legend(), *[a for a in ax.artists if hasattr(a, "get_texts")]]:
        if legend is not None:
            yield from (("legend", t) for t in legend.get_texts())


def _texts(fig):
    """Texts that are really drawn, as (role, panel number, object)."""
    for i, ax in enumerate(fig.axes, 1):
        if ax.get_visible():
            yield from ((role, i, t) for role, t in _axes_texts(ax))
    for sub in _subfigures(fig):
        yield from (("figure text", 0, t) for t in sub.texts)
        for legend in sub.legends:
            yield from (("legend", 0, t) for t in legend.get_texts())
    placed = {id(t) for ax in fig.axes for t in ax.texts} | {
        id(t) for sub in _subfigures(fig) for t in sub.texts
    }
    for artists in _marks(fig):
        for artist in artists:
            if isinstance(artist, Text) and id(artist) not in placed:
                yield "annotation", 0, artist


def _points(ax) -> np.ndarray:
    """Screen positions of the markers of a panel."""
    blocks = [
        c.get_offset_transform().transform(np.ma.filled(c.get_offsets(), np.nan))
        for c in ax.collections
        if isinstance(c, PathCollection) and c.get_visible() and len(c.get_offsets())
    ]
    blocks += [
        line.get_transform().transform(line.get_xydata())
        for line in ax.lines
        if line.get_visible()
        and line.get_marker() not in ("None", "none", "", " ", None)
        and len(line.get_xydata())
    ]
    return np.vstack(blocks) if blocks else np.empty((0, 2))


def _check(fig, frame: Bbox) -> dict:
    g = _template()
    renderer = fig.canvas.get_renderer()
    texts = [
        (role, panel, t, t.get_window_extent(renderer))
        for role, panel, t in _texts(fig)
        if t.get_visible() and t.get_text().strip()
    ]
    defects: list[dict] = []
    if g.get("max_height_in") and frame.height > g["max_height_in"] + 0.005:
        defects.append({"code": "height"})
    if frame.width > width() + 0.005:
        defects.append({"code": "width"})
    defects += [{"code": "font", "detail": name} for name in sorted(t4style.missing_fonts)]
    smallest, largest = g.get("text_pt") or (0, math.inf)
    for role, panel, t, _ in texts:
        size = t.get_fontsize()
        if size < smallest - 0.01 or size > largest + 0.01:
            code = "text_small" if size < smallest else "text_large"
            defects.append(
                {
                    "code": code,
                    "panel": panel,
                    "roles": [role],
                    "detail": f"“{t.get_text()}”, {size:.1f} pt",
                }
            )
    defects += _overlaps(texts)
    defects += _points_on_text(fig, texts)
    return {
        "width_mm": round(frame.width * 25.4, 1),
        "height_mm": round(frame.height * 25.4, 1),
        "drawn_with": _drawing_mark(),
        "defects": defects,
    }


def _upright(t) -> bool:
    return t.get_rotation() % 90 == 0  # the box of a slanted text is too large to conclude


def _overlaps(texts) -> list[dict]:
    defects = []
    upright = [x for x in texts if _upright(x[2])]
    for (r1, p1, t1, b1), (r2, p2, t2, b2) in itertools.combinations(upright, 2):
        common = Bbox.intersection(b1, b2)
        if common is None:
            continue
        smaller = min(b1.width * b1.height, b2.width * b2.height)
        if smaller > 0 and common.width * common.height / smaller > OVERLAP_TOLERANCE:
            defects.append(
                {
                    "code": "overlap",
                    "panel": p1 or p2,
                    "roles": [r1, r2],
                    "detail": f"“{t1.get_text()}” / “{t2.get_text()}”",
                }
            )
    return defects


def _points_on_text(fig, texts) -> list[dict]:
    defects = []
    for i, ax in enumerate(fig.axes, 1):
        pts = _points(ax)
        for role, panel, t, b in texts:
            if not len(pts) or panel not in (0, i) or role.endswith("tick"):
                continue
            inside = (
                (pts[:, 0] > b.x0) & (pts[:, 0] < b.x1) & (pts[:, 1] > b.y0) & (pts[:, 1] < b.y1)
            )
            if inside.any():
                defects.append(
                    {
                        "code": "point_on_text",
                        "panel": i,
                        "roles": [role],
                        "detail": f"“{t.get_text()}”",
                    }
                )
    return defects
