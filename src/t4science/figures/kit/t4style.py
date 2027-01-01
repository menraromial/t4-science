"""t4style: style edits applied after the script, without touching the data.

The edits come from the style.json file next to the script, written by the application. A series
groups every element with the same original colour: curve, points, band and legend handle change
together, in every panel.

    figure    {height, text, lines, font, fonts: {title, labels, ticks, legend, annotations}}
    axes      {grid, grid_line, grid_color, grid_width, frame, ticks, color, width}
    legends   {"legend1": {visible, frame, columns, position}}
    series    {"#2f6db5": {color, width, line, marker, size, opacity, fill}}
    elements  {"p1.curve2": same content as series, plus colormap for a colour map}
    texts     {"p1.x_label": {text, size, bold, italic, font, color, offset}}
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import matplotlib as mpl
import numpy as np
from matplotlib import font_manager
from matplotlib.collections import Collection, LineCollection, PathCollection
from matplotlib.colors import to_hex, to_rgba, to_rgba_array
from matplotlib.container import BarContainer, ErrorbarContainer
from matplotlib.legend import Legend
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.offsetbox import VPacker
from matplotlib.text import Annotation, Text
from matplotlib.transforms import Bbox, ScaledTranslation

PREFIX = "t4-"
LINES = ("-", "--", ":", "-.")
ROLE_FONTS = {  # kind of font of each role of a text
    "title": "title",
    "x_label": "labels",
    "y_label": "labels",
    "legend": "legend",
    "legend_title": "legend",
    "annotation": "annotations",
    "figure_text": "annotations",
}
missing_fonts: set[str] = set()


@dataclass
class Element:
    """Part of the figure that can be picked with the mouse."""

    id: str
    kind: str  # curve, points, band, bars, shape, map, handle, text, legend
    panel: int
    artists: list[Any]
    colors: list[str] = field(default_factory=list)  # original colours, the main one first
    role: str = ""
    name: str = ""


# --- colours ------------------------------------------------------------------


def _accessors(artist: Any) -> list[tuple[Callable[[], Any], Callable[[Any], None]]]:
    """Getters and setters of the colours of an element, the main one first."""
    if isinstance(artist, Line2D):
        pairs = [("color", _has_line(artist))]
        pairs += [(f"marker{n}color", _has_marker(artist)) for n in ("face", "edge")]
        names = [name for name, wanted in pairs if wanted]
    elif isinstance(artist, Text):
        names = ["color"]
    elif isinstance(artist, LineCollection):
        names = ["edgecolor"]
    else:
        names = ["facecolor", "edgecolor"]
    return [
        (getattr(artist, f"get_{n}"), getattr(artist, f"set_{n}"))
        for n in names
        if hasattr(artist, f"get_{n}")
    ]


def _hex(rgba: Any) -> str:
    return to_hex(rgba, keep_alpha=False).lower()


def _as_array(value: Any) -> np.ndarray:
    if isinstance(value, str) and value in ("none", "None", "face"):
        return np.empty((0, 4))
    return to_rgba_array(value)


def _colors(artists: list[Any]) -> list[str]:
    """Visible colours without white, which is used for backgrounds and outlines."""
    found: dict[str, None] = {}
    for artist in artists:
        for read, _ in _accessors(artist):
            for rgba in _as_array(read()):
                if rgba[3] > 0 and _hex(rgba) != "#ffffff":
                    found[_hex(rgba)] = None
    return list(found)


def _recolor(artist: Any, old: str, new: str) -> None:
    """Replace a colour with another and keep the transparency."""
    for read, write in _accessors(artist):
        rgba = _as_array(read()).copy()
        targets = np.array([_hex(c) == old and c[3] > 0 for c in rgba], dtype=bool)
        if targets.any():
            rgba[targets, :3] = to_rgba(new)[:3]
            write(rgba if isinstance(artist, Collection) else tuple(rgba[0]))


# --- fonts --------------------------------------------------------------------


def _index() -> dict[str, list[str]]:
    """Files of each font of the machine, written by the application. "" gives the usual font."""
    file = Path(os.environ.get("MPLCONFIGDIR", "")) / "fonts.json"
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # script run without the application
        return {}


def kit_font() -> str:
    """Font of a figure whose style names none."""
    return _index().get("", ["Liberation Sans"])[0]


def find_font(name: str) -> bool:
    """Make a font of the machine known to matplotlib. One that is absent is remembered."""
    manager = font_manager.fontManager
    if any(f.name == name for f in manager.ttflist):
        return True
    index = _index()
    for file in index.get(name, []):
        _add_font(file, name)
    if not index:
        known = {f.fname for f in manager.ttflist}
        for file in font_manager.findSystemFonts():
            if file not in known:
                _add_font(file)
    found = any(f.name == name for f in manager.ttflist)
    if not found:
        missing_fonts.add(name)
    return found


def _add_font(file: str, name: str = "") -> None:
    """Add a file, also under the name that the user chose if matplotlib reads another one."""
    fonts = font_manager.fontManager
    before = len(fonts.ttflist)
    try:
        fonts.addfont(file)
    except (OSError, RuntimeError):
        return
    added = fonts.ttflist[before:]  # several for a collection, or a face with two names
    if name and added and all(f.name != name for f in added):
        fonts.ttflist.append(replace(added[0], name=name))


def font_family(name: str) -> list[str]:
    """Font of a text, and the one that draws the characters it lacks."""
    former = {"sans": kit_font(), "serif": "Liberation Serif"}
    name = former.get(name, name)
    return [name if find_font(name) else kit_font(), "DejaVu Sans"]


def _font_role(fig: Any, e: Element) -> str:
    """Which font of `fonts` a text takes."""
    for sub in _subfigures(fig):
        if e.artists[0] is sub._suptitle:
            return "title"
        if e.artists[0] in (sub._supxlabel, sub._supylabel):
            return "labels"
    return ROLE_FONTS[e.role]


def _set_ticks_font(fig: Any, family: list[str]) -> None:
    for ax in fig.axes:
        ax.tick_params(which="both", labelfontfamily=family)
        for axis in (ax.xaxis, ax.yaxis):
            axis.get_offset_text().set_fontfamily(family)


def _apply_fonts(fig: Any, elements: list[Element], r: dict[str, Any]) -> None:
    """Font of the whole figure, then those of some of its texts."""
    texts = [(_font_role(fig, e), e.artists[0]) for e in elements if e.kind == "text"]
    for ax in fig.axes:
        if _is_colorbar(ax):
            texts += [("labels", ax.xaxis.label), ("labels", ax.yaxis.label)]
    if r.get("font"):
        family = font_family(r["font"])
        styles = {"rm": "", "sf": "", "cal": "", "it": ":italic", "bf": ":bold"}
        mpl.rcParams.update({f"mathtext.{k}": family[0] + end for k, end in styles.items()})
        mpl.rcParams.update({"font.family": family, "font.sans-serif": family})
        for _, text in texts:
            text.set_fontfamily(family)
        _set_ticks_font(fig, family)
    for role, name in (r.get("fonts") or {}).items():
        family = font_family(name)
        if role == "ticks":
            _set_ticks_font(fig, family)
        for kind, text in texts:
            if kind == role:
                text.set_fontfamily(family)


# --- inventory ----------------------------------------------------------------


def _has_line(line: Line2D) -> bool:
    return line.get_linestyle() not in ("None", "none", "", " ") and line.get_linewidth() > 0


def _has_marker(line: Line2D) -> bool:
    return line.get_marker() not in ("None", "none", "", " ", None)


def _subfigures(fig: Any) -> Iterator[Any]:
    yield fig
    for sub in fig.subfigs:
        yield from _subfigures(sub)


def _is_colorbar(ax: Any) -> bool:
    return ax.get_label() == "<colorbar>"


def _axes(fig: Any) -> list[Any]:
    """Data panels, without colour bars or hidden axes."""
    return [a for a in fig.axes if a.get_visible() and a.axison and not _is_colorbar(a)]


def _kind(artist: Any) -> str:
    if isinstance(artist, Line2D):
        return "curve" if _has_line(artist) else "points"
    if getattr(artist, "get_array", lambda: None)() is not None:
        return "map"
    if isinstance(artist, PathCollection):
        return "points"
    if isinstance(artist, LineCollection):
        return "curve"
    return "band" if isinstance(artist, Collection) else "shape"


def _marks(ax: Any) -> Iterator[tuple[str, list[Any]]]:
    """Marks of a panel. A curve keeps its error bars with it."""
    taken: set[int] = set()
    for container in ax.containers:
        if isinstance(container, ErrorbarContainer):
            line, caps, bars = container.lines
            group = [a for a in (line, *caps, *bars) if a is not None]
            taken.update(map(id, group))
            yield _kind(group[0]), group
        elif isinstance(container, BarContainer):
            taken.update(map(id, container.patches))
            by_color: dict[str, list[Any]] = {}
            for bar in container.patches:
                by_color.setdefault(next(iter(_colors([bar])), ""), []).append(bar)
            for same_color in by_color.values():
                yield "bars", same_color
    for artist in [*ax.lines, *ax.collections, *ax.images, *ax.patches]:
        if id(artist) not in taken:
            yield _kind(artist), [artist]


def _axes_texts(ax: Any) -> Iterator[tuple[str, str, Text]]:
    """Identifier, role and object of each text of a panel."""
    yield "title", "title", ax.title
    yield "title_left", "title", ax._left_title
    yield "title_right", "title", ax._right_title
    if ax.axison:
        yield "x_label", "x_label", ax.xaxis.label
        yield "y_label", "y_label", ax.yaxis.label
    for j, text in enumerate(ax.texts, 1):
        yield f"text{j}", "annotation", text


def legends(fig: Any) -> list[Legend]:
    """Legends of the figure and of its panels."""
    found = [leg for sub in _subfigures(fig) for leg in sub.legends]
    for ax in fig.axes:
        candidates = [ax.get_legend(), *ax.artists]
        found += [a for a in candidates if isinstance(a, Legend) and a not in found]
    return found


def inventory(fig: Any) -> list[Element]:
    """Elements of the figure, in an order that is stable from one run to the next."""
    elements: list[Element] = []
    for i, ax in enumerate(fig.axes, 1):
        if not ax.get_visible() or _is_colorbar(ax):
            continue
        count: dict[str, int] = {}
        for kind, artists in _marks(ax):
            count[kind] = count.get(kind, 0) + 1
            colors = [] if kind == "map" else _colors(artists)
            name = str(artists[0].get_label() or "")
            elements.append(
                Element(
                    f"p{i}.{kind}{count[kind]}",
                    kind,
                    i,
                    artists,
                    colors,
                    name="" if name.startswith("_") else name,
                )
            )
        for key, role, text in _axes_texts(ax):
            if text.get_text().strip():
                colors = _colors([text])
                elements.append(Element(f"p{i}.{key}", "text", i, [text], colors, role))
    for sub in _subfigures(fig):
        for j, text in enumerate((t for t in sub.texts if t.get_text().strip()), 1):
            elements.append(
                Element(f"fig.text{j}", "text", 0, [text], _colors([text]), "figure_text")
            )
    for k, leg in enumerate(legends(fig), 1):
        elements.append(Element(f"legend{k}", "legend", 0, [leg]))
        for j, (handle, text) in enumerate(zip(leg.legend_handles, leg.texts, strict=False), 1):
            if handle is not None and hasattr(handle, "get_visible"):
                elements.append(
                    Element(
                        f"legend{k}.handle{j}",
                        "handle",
                        0,
                        [handle],
                        _colors([handle]),
                        name=text.get_text(),
                    )
                )
            colors = _colors([text])
            elements.append(Element(f"legend{k}.text{j}", "text", 0, [text], colors, "legend"))
        title = leg.get_title()
        if title.get_text().strip():
            elements.append(Element(f"legend{k}.title", "text", 0, [title], role="legend_title"))
    return elements


def _ink(fig: Any) -> set[str]:
    """Colours of texts and axes, which do not denote a series when a text has them."""
    return {_hex(mpl.rcParams[c]) for c in ("text.color", "axes.labelcolor")} | {"#000000"}


# --- application ----------------------------------------------------------------


def apply(fig: Any, edits: dict[str, Any], fonts: dict[str, str] | None = None) -> list[Element]:
    """Apply the edits, over the fonts of the style. Those without a target are ignored."""
    elements = inventory(fig)
    ink = _ink(fig)
    _apply_fonts(fig, elements, {"fonts": fonts})
    _apply_figure(fig, elements, edits.get("figure") or {})
    _apply_axes(fig, edits.get("axes") or {})
    for key, trace in (edits.get("series") or {}).items():
        targets = [e for e in elements if key in e.colors]
        _apply_trace([e for e in targets if e.kind != "text"], key, trace)
        if trace.get("color") and key not in ink:
            for e in targets:
                if e.kind == "text":
                    _recolor(e.artists[0], key, trace["color"])
    by_id = {e.id: e for e in elements}
    for key, trace in (edits.get("elements") or {}).items():
        if key in by_id:
            _apply_trace([by_id[key]], None, trace)
    for key, settings in (edits.get("texts") or {}).items():
        if key in by_id:
            _apply_text(fig, by_id[key].artists[0], settings)
    for key, settings in (edits.get("legends") or {}).items():
        if key in by_id:
            _apply_legend(fig, by_id[key].artists[0], settings)
    return elements


def _apply_figure(fig: Any, elements: list[Element], r: dict[str, Any]) -> None:
    if r.get("height"):
        fig.set_figheight(r["height"])
    if r.get("lines"):
        for e in elements:
            for a in e.artists:
                if e.kind not in ("text", "legend", "map"):
                    a.set_linewidth(np.asarray(a.get_linewidth()) * r["lines"])
    texts = [e.artists[0] for e in elements if e.kind == "text"]
    _apply_fonts(fig, elements, r)
    if r.get("text"):
        for t in texts:
            t.set_fontsize(t.get_fontsize() * r["text"])
        for ax in fig.axes:
            for name, axis in (("x", ax.xaxis), ("y", ax.yaxis)):
                axis.get_offset_text().set_fontsize(
                    axis.get_offset_text().get_fontsize() * r["text"]
                )
                if ticks := axis.get_ticklabels():
                    size = ticks[0].get_fontsize() * r["text"]
                    ax.tick_params(axis=name, which="both", labelsize=size)


def _apply_axes(fig: Any, r: dict[str, Any]) -> None:
    if not r:
        return
    for ax in _axes(fig):
        _apply_grid(ax, r)
        if r.get("frame"):
            sides = {
                "open": ("left", "bottom"),
                "closed": ("left", "bottom", "top", "right"),
                "none": (),
            }[r["frame"]]
            for side, spine in ax.spines.items():
                if r["frame"] == "closed":
                    _reattach(spine)
                spine.set_visible(side in sides)
        if r.get("ticks") == "none":
            ax.tick_params(which="both", length=0)
        elif r.get("ticks"):
            direction = {"out": "out", "in": "in"}[r["ticks"]]
            ax.tick_params(which="both", direction=direction)
        if r.get("color"):
            ax.tick_params(which="both", colors=r["color"])
            for spine in ax.spines.values():
                spine.set_edgecolor(r["color"])
            for axis in (ax.xaxis, ax.yaxis):
                axis.label.set_color(r["color"])
        if r.get("width"):
            ax.tick_params(which="both", width=r["width"])
            for spine in ax.spines.values():
                spine.set_linewidth(r["width"])


def _reattach(spine: Any) -> None:
    """Bring a detached or clipped spine back to the edge of the panel."""
    spine._bounds = None
    if spine.axis is None or spine._position in (None, ("outward", 0.0)):
        return
    # moving the spine creates new ticks: the label rotation is restored afterwards
    properties = ("rotation", "horizontalalignment", "rotation_mode", "fontstyle")
    ticks = spine.axis.get_ticklabels()
    before = [{p: getattr(t, f"get_{p}")() for p in properties} for t in ticks]
    spine.set_position(("outward", 0.0))
    for text, saved in zip(spine.axis.get_ticklabels(), before, strict=False):
        text.set(**saved)


def _current_grid(ax: Any) -> str:
    """Visible grid: none, x (vertical lines), y (horizontal lines) or xy."""
    visible = [
        name
        for name, axis in (("x", ax.xaxis), ("y", ax.yaxis))
        if any(g.get_visible() for g in axis.get_gridlines())
    ]
    return "".join(visible) or "none"


def _apply_grid(ax: Any, r: dict[str, Any]) -> None:
    if not any(key.startswith("grid") for key in r):
        return
    wanted = r.get("grid") or _current_grid(ax)
    options = {
        "color": r.get("grid_color") or "#e0e0e0",
        "linestyle": r.get("grid_line") or "-",
        "linewidth": r.get("grid_width") or 0.5,
    }
    for name in "xy":
        ax.grid(visible=False, which="both", axis=name)
        if name in wanted and wanted != "none":
            ax.grid(visible=True, which="major", axis=name, **options)
    ax.set_axisbelow(True)


def _apply_trace(elements: list[Element], series: str | None, r: dict[str, Any]) -> None:
    """Edit a series (`series` is its original colour) or a single element."""
    artists = [a for e in elements for a in e.artists]
    lines = [a for a in artists if isinstance(a, Line2D)]
    if r.get("color"):
        for e in elements:
            old = series or next(iter(_colors(e.artists)), None)
            for a in e.artists:
                if old:
                    _recolor(a, old, r["color"])
    drawn = [a for a in lines if _has_line(a)]
    drawn += [e.artists[0] for e in elements if isinstance(e.artists[0], LineCollection)]
    for a in drawn:
        if r.get("width"):
            a.set_linewidth(r["width"])
        if r.get("line"):
            a.set_linestyle(r["line"])
    clouds = [a for a in artists if isinstance(a, PathCollection) and a.get_array() is None]
    if r.get("marker"):
        _change_marker(elements, clouds, r["marker"])
    if r.get("size"):
        for a in lines:
            a.set_markersize(r["size"])
        for a in clouds:
            # a scatter with varying sizes keeps its proportions
            a.set_sizes(a.get_sizes() * r["size"] ** 2 / np.median(a.get_sizes()))
    for e in elements:
        key = "fill" if e.kind == "band" else "opacity"
        if r.get(key) is not None:
            for a in e.artists:
                a.set_alpha(r[key])
        if r.get("colormap") and e.kind == "map":
            e.artists[0].set_cmap(r["colormap"])


def _change_marker(elements: list[Element], clouds: list[Any], marker: str) -> None:
    main_artists = [e.artists[0] for e in elements if isinstance(e.artists[0], Line2D)]
    marked = [a for a in main_artists if _has_marker(a)]
    if marker == "none":
        for a in marked:
            if _has_line(a):  # without line or marker, the series would disappear
                a.set_marker("None")
        return
    for a in marked or ([] if clouds else main_artists):
        a.set_marker(marker)
    shape = MarkerStyle(marker)
    for a in clouds:
        a.set_paths([shape.get_path().transformed(shape.get_transform())])


def _apply_text(fig: Any, t: Text, r: dict[str, Any]) -> None:
    if r.get("text") is not None:
        t.set_text(r["text"])
    if r.get("size"):
        t.set_fontsize(r["size"])
    if r.get("bold") is not None:
        t.set_fontweight("bold" if r["bold"] else "normal")
    if r.get("italic") is not None:
        t.set_fontstyle("italic" if r["italic"] else "normal")
    if r.get("font"):
        t.set_fontfamily(font_family(r["font"]))
    if r.get("color"):
        t.set_color(r["color"])
    if r.get("offset"):
        shift = ScaledTranslation(0, 0, fig.dpi_scale_trans)
        dx, dy = r["offset"]
        fig._t4_shifts = [*_shifts(fig), (shift, (dx / 72, dy / 72))]
        if t.axes is not None and t in (t.axes.title, t.axes._left_title, t.axes._right_title):
            # matplotlib lifts a title that touches the panel: not once it has been placed by hand
            fig._t4_titles = [*getattr(fig, "_t4_titles", []), (t.axes, t.axes._autotitlepos)]
        if isinstance(t, Annotation):
            handle = t.anncoords
            t.anncoords = lambda renderer: t._get_xy_transform(renderer, handle) + shift
        else:
            t.set_transform(t.get_transform() + shift)


def _shifts(fig: Any) -> list[tuple[ScaledTranslation, tuple[float, float]]]:
    return getattr(fig, "_t4_shifts", [])


def shift_texts(fig: Any, active: bool) -> None:
    """Put moved texts at their original place or at the chosen one.

    The layout is computed with the texts at their original place. Otherwise it would move the
    panels to compensate, and the text would not stay where the user dropped it."""
    for shift, chosen in _shifts(fig):
        shift._t = chosen if active else (0.0, 0.0)
        shift.invalidate()
    for ax, automatic in getattr(fig, "_t4_titles", []):
        ax._autotitlepos = False if active else automatic


def _apply_legend(fig: Any, leg: Legend, r: dict[str, Any]) -> None:
    if r.get("visible") is not None:
        leg.set_visible(r["visible"])
    if r.get("frame") is not None:
        leg.set_frame_on(r["frame"])
        leg.get_frame().set(facecolor="white", alpha=0.9, edgecolor="#bdbdbd", linewidth=0.5)
    if r.get("columns"):
        _set_columns(leg, r["columns"])
    if r.get("position"):
        _place(fig, leg, r["position"])


def _set_columns(leg: Legend, number: int) -> None:
    box = leg._legend_handle_box
    columns = box.get_children()
    entries = [e for column in columns for e in column.get_children()]
    model = columns[0]
    created = [
        VPacker(pad=0, sep=model.sep, align=model.align, children=list(part))
        for part in np.array_split(np.array(entries, dtype=object), min(number, len(entries)))
    ]
    for column in created:
        column.set_figure(leg.get_figure(root=False))
    box._children = created


def plot_area(fig: Any) -> Bbox:
    """Rectangle around all panels, in pixels."""
    return Bbox.union([ax.get_window_extent() for ax in _axes(fig) or fig.axes])


def _place(fig: Any, leg: Legend, position: tuple[float, float]) -> None:
    """Centre the legend on a point of the plot area (0 to 1, may lie outside)."""

    def corner(width: float, height: float, dx: float, dy: float, _renderer: Any) -> Any:
        area = plot_area(fig)
        x = area.x0 + position[0] * area.width - width / 2
        y = area.y0 + position[1] * area.height - height / 2
        return x + dx, y + dy

    leg._legend_box.set_offset(corner)
    leg.set_in_layout(False)  # otherwise the layout reserves room for it elsewhere


def moved_legends(fig: Any) -> list[Legend]:
    """Legends placed by hand, to be counted in the final size."""
    return [leg for leg in legends(fig) if leg.get_visible() and not leg.get_in_layout()]


# --- description for the interface ------------------------------------------------


def tag(fig: Any, elements: list[Element]) -> None:
    """Name the elements in the SVG, so the interface knows what is under the mouse."""
    for ax in fig.axes:
        ax.patch.set_gid(f"{PREFIX}axes")
        for part in (ax.xaxis, ax.yaxis, *ax.spines.values()):
            part.set_gid(f"{PREFIX}axes")
    for e in elements:
        for a in e.artists:
            a.set_gid(PREFIX + e.id)


def describe(fig: Any, elements: list[Element], frame: Bbox) -> dict[str, Any]:
    """Current settings of each element, read on the edited figure."""
    names = _series_names(elements, _ink(fig))
    area = plot_area(fig)
    scale = fig.dpi / 72

    def in_points(b: Bbox) -> list[float]:
        """Rectangle in points from the top left corner, as in the SVG."""
        x, y = b.x0 / scale - frame.x0 * 72, frame.y1 * 72 - b.y1 / scale
        return [round(v, 2) for v in (x, y, b.width / scale, b.height / scale)]

    axes = _axes(fig)
    return {
        "elements": [
            _describe(e)
            | ({"box": in_points(e.artists[0].get_window_extent())} if e.kind == "text" else {})
            for e in elements
        ],
        "series": [{"key": c} | found for c, found in names.items()],
        "axes": _describe_axes(axes[0]) if axes else None,
        "legends": [
            {
                "id": e.id,
                "visible": e.artists[0].get_visible(),
                "frame": e.artists[0].get_frame_on(),
                "columns": len(e.artists[0]._legend_handle_box.get_children()),
                "entries": len(e.artists[0].texts),
                "box": in_points(e.artists[0].get_window_extent()),
            }
            for e in elements
            if e.kind == "legend"
        ],
        "height": round(fig.get_figheight(), 3),
        "font": _generic(mpl.rcParams["font.family"][0]),
        "area": in_points(area),
    }


def _series_names(elements: list[Element], ink: set[str]) -> dict[str, dict[str, Any]]:
    """Name of each colour: legend entry, else label, else a text of the same colour.

    Failing that, the title or the number of the panel, and the rank of the colour in it. The
    interface turns them into a sentence in the language of the user."""
    names: dict[str, str] = {}
    panels: dict[str, int] = {}
    texts = {e.colors[0]: e for e in elements if e.kind == "text" and e.colors}
    titles = {
        e.panel: e.artists[0].get_text()
        for e in elements
        if e.kind == "text" and e.role == "title" and e.panel
    }
    marks = [e for e in elements if e.kind not in ("text", "legend", "map")]
    for e in sorted(marks, key=lambda e: e.kind != "handle"):  # the legend first
        for color in e.colors:
            if e.name and color == e.colors[0]:
                known = names.get(color, "")
                if e.kind == "handle" and known:
                    if e.name not in known.split(" / "):
                        names[color] = f"{known} / {e.name}"
                elif not known:
                    names[color] = e.name
            if e.panel:
                panels.setdefault(color, e.panel)
    found: dict[str, dict[str, Any]] = {}
    ranks: dict[int, int] = {}
    for color, panel in panels.items():
        ranks[panel] = ranks.get(panel, 0) + 1
        if color in names:
            found[color] = {"name": names[color]}
        elif color in texts and color not in ink:
            found[color] = {"name": texts[color].artists[0].get_text()}
        else:
            alone = list(panels.values()).count(panel) == 1
            rank = 0 if alone else ranks[panel]
            found[color] = {"name": titles.get(panel, ""), "panel": panel, "rank": rank}
    return found | {color: {"name": name} for color, name in names.items() if color not in found}


def _generic(family: str) -> str:
    """First font of a generic family such as "sans-serif"."""
    return mpl.rcParams[f"font.{family}"][0] if f"font.{family}" in mpl.rcParams else family


def _font_name(t: Text) -> str:
    return _generic(t.get_fontfamily()[0])


def _describe(e: Element) -> dict[str, Any]:
    a = e.artists[0]
    sheet: dict[str, Any] = {
        "id": e.id,
        "kind": e.kind,
        "panel": e.panel,
        "series": [] if e.kind == "text" else e.colors,
        "color": next(iter(_colors(e.artists)), None) if e.kind != "map" else None,
    }
    if e.kind == "text":
        return sheet | {
            "role": e.role,
            "text": a.get_text(),
            "size": round(a.get_fontsize(), 2),
            "bold": a.get_fontweight() in ("bold", 700),
            "italic": a.get_fontstyle() == "italic",
            "font": _font_name(a),
        }
    if e.kind in ("legend", "shape", "bars", "band"):
        return sheet | ({} if e.kind == "legend" else {"opacity": _opacity(a)})
    if e.kind == "map":
        return sheet | {"colormap": a.get_cmap().name}
    if isinstance(a, Line2D):
        return sheet | {
            "width": round(float(a.get_linewidth()), 2) if _has_line(a) else None,
            "line": _line_name(a) if _has_line(a) else None,
            "marker": str(a.get_marker()) if _has_marker(a) else "none",
            "size": round(float(a.get_markersize()), 2) if _has_marker(a) else None,
            "opacity": _opacity(a),
        }
    if isinstance(a, PathCollection):
        sizes = a.get_sizes()
        size = round(float(np.sqrt(np.median(sizes))), 2) if len(sizes) else None
        return sheet | {"marker": "", "size": size, "opacity": _opacity(a)}
    if isinstance(a, LineCollection):
        widths = np.atleast_1d(a.get_linewidth())
        return sheet | {
            "width": round(float(widths[0]), 2) if len(widths) else None,
            "line": "",
            "opacity": _opacity(a),
        }
    return sheet | {"opacity": _opacity(a)}


def _opacity(a: Any) -> float:
    alpha = a.get_alpha()
    if alpha is None and hasattr(a, "get_facecolor") and len(fills := _as_array(a.get_facecolor())):
        alpha = fills[0][3]
    return round(float(np.max(alpha)), 2) if alpha is not None else 1.0


def _line_name(line: Line2D) -> str:
    """A dash pattern set to the point is presented as dashes."""
    line_style = line.get_linestyle()
    return line_style if line_style in LINES else "--"


def _describe_axes(ax: Any) -> dict[str, Any]:
    visible = {side for side, spine in ax.spines.items() if spine.get_visible()}
    grid = [g for axis in (ax.xaxis, ax.yaxis) for g in axis.get_gridlines() if g.get_visible()]
    ticks = ax.yaxis.get_major_ticks() or ax.xaxis.get_major_ticks()
    direction = {"out": "out", "in": "in"}.get(ticks[0].get_tickdir(), "") if ticks else ""
    without = not ticks or not ticks[0].tick1line.get_markersize()
    return {
        "grid": _current_grid(ax),
        "grid_line": _line_name(grid[0]) if grid else "-",
        "grid_color": _hex(grid[0].get_color()) if grid else "#e0e0e0",
        "grid_width": round(grid[0].get_linewidth(), 2) if grid else 0.5,
        "frame": "closed" if len(visible) == 4 else "open" if visible else "none",
        "ticks": "none" if without else direction,
        "color": _hex(ax.spines["left"].get_edgecolor()),
        "width": round(ax.spines["left"].get_linewidth(), 2),
    }
