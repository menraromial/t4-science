"""paperfig: matplotlib figures in the style of a research article.

Small multiples on a shared grid, one frameless legend on top, row titles on the left, mean with a
±σ band, dotted task boundaries, bold panel letters, open axes, significance stars, grey contour
lines in the background, grey densities with dashed vertical markers.

    import paperfig as fp
    fp.style()
    fig, axes = fp.figure(2, 3, width="double")
    fp.band(ax, x, mean, spread, fp.Q["red"], label="PPO")
    fp.legend_top(fig, ax.get_legend_handles_labels())
    fp.save(fig, "my-name")        # my-name.{pdf,png,svg} next to the script
"""

from __future__ import annotations

import locale
import os
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from cycler import cycler
from matplotlib.lines import Line2D

# --- palette ---------------------------------------------------------------
Q = {
    "green": "#4DAF4A",
    "yellow": "#E9B824",
    "red": "#E4544B",
    "orange": "#F08A3E",
    "brown": "#8C4A2B",
    "purple": "#7A5BA8",
    "magenta": "#B3326B",
    "blue": "#2F6DB5",
    "grey": "#9A9A9A",
}
SERIES = [Q[k] for k in ("green", "yellow", "red", "orange", "brown", "purple", "magenta", "blue")]
# contrasting trio: reference, variant, treatment
TRIO = ("#2F6DB5", "#A8322D", "#E8922E")
INK, GREY, LIGHT_GREY, FILL = "#1A1A1A", "#6B6B6B", "#BDBDBD", "#D9D9D9"

# usual widths in inches: article column, double column, thesis page
WIDTH = {"column": 3.35, "double": 7.0, "page": 6.3}


# --- gabarit Nature (papers/, article 41586-2026-10750) ---------------------
# twelve hues ordered from warm to cold
NATURE = [
    "#F28C3A",
    "#9C2348",
    "#D6325A",
    "#DD5DB6",
    "#9A63AC",
    "#D6B6DE",
    "#A9C3E3",
    "#3A8DC4",
    "#1D5A8A",
    "#2F7D45",
    "#4DAA62",
    "#A8D88E",
]
CONTROL = "#B5B5B5"  # control condition: mid grey
# five contrasting categories
CATEGORIES = ["#3FA58A", "#1F4E6B", "#B3A12E", "#C64E9F", "#7B2F3B"]

_DECIMAL_COMMA = False


def use_colors(colors: Sequence[str]) -> None:
    """Make these the colours of SERIES, NATURE, CATEGORIES and TRIO. The named hues of Q stay."""
    global TRIO
    longest = max(len(NATURE), len(colors))
    repeated = [colors[i % len(colors)] for i in range(longest)]
    for palette in (SERIES, NATURE, CATEGORIES):
        palette[:] = repeated[: max(len(palette), len(colors))]
    TRIO = tuple(repeated[:3])


def _use_french_numbers() -> None:
    """Matplotlib writes the ticks with the locale of the process."""
    try:
        locale.setlocale(locale.LC_NUMERIC, "fr_FR.UTF-8")
    except locale.Error:  # French is not installed on this machine
        french = {"decimal_point": ",", "thousands_sep": "\u202f", "grouping": [3, 0]}
        vars(locale)["_override_localeconv"].update(french)


def style(
    size: float = 7.5,
    font: str = "Liberation Sans",
    template: str = "paper",
    decimal_comma: bool = False,
) -> None:
    """Apply the style. Call it once at the top of the script.

    template="nature": 1.6 pt lines, 5 pt markers with an edge, 0.8 pt axes, capped error bars.
    Complete it with `finish(fig)`, which clips the axes.
    decimal_comma=True: French decimal separator on the ticks and in `format_p`."""
    global _DECIMAL_COMMA
    _DECIMAL_COMMA = decimal_comma
    if decimal_comma:
        _use_french_numbers()
    mpl.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": [font, "Arial", "Helvetica", "DejaVu Sans"],
            "font.size": size,
            "axes.titlesize": size + 0.5,
            "axes.labelsize": size,
            "xtick.labelsize": size - 0.5,
            "ytick.labelsize": size - 0.5,
            "legend.fontsize": size - 0.5,
            "mathtext.fontset": "custom",
            "mathtext.rm": font,
            "mathtext.it": f"{font}:italic",
            "mathtext.bf": f"{font}:bold",
            "mathtext.sf": font,
            "mathtext.cal": font,  # avoids a search for a cursive font
            # open axes, thin lines, ticks pointing outwards
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.linewidth": 0.6,
            "axes.edgecolor": INK,
            "axes.labelcolor": INK,
            "axes.titlepad": 3.0,
            "axes.labelpad": 2.0,
            "axes.prop_cycle": cycler(color=SERIES),
            "axes.grid": False,
            "grid.color": "#E6E6E6",
            "grid.linewidth": 0.5,
            "xtick.direction": "out",
            "ytick.direction": "out",
            "xtick.major.size": 2.5,
            "ytick.major.size": 2.5,
            "xtick.major.width": 0.6,
            "ytick.major.width": 0.6,
            "xtick.major.pad": 1.5,
            "ytick.major.pad": 1.5,
            "xtick.color": INK,
            "ytick.color": INK,
            "text.color": INK,
            "lines.linewidth": 1.2,
            "lines.markersize": 3.5,
            "legend.frameon": False,
            "legend.handlelength": 1.6,
            "legend.handletextpad": 0.4,
            "legend.columnspacing": 1.3,
            "legend.borderaxespad": 0.2,
            "figure.dpi": 150,
            "savefig.dpi": 300,
            "savefig.bbox": "tight",
            "savefig.pad_inches": 0.03,
            "pdf.fonttype": 42,  # embedded fonts, selectable text
            "ps.fonttype": 42,
            "svg.fonttype": "none",
            "axes.formatter.use_locale": decimal_comma,
        }
    )
    if template == "nature":
        mpl.rcParams.update(
            {
                "axes.linewidth": 0.8,
                "xtick.major.width": 0.8,
                "ytick.major.width": 0.8,
                "xtick.major.size": 3.0,
                "ytick.major.size": 3.0,
                "lines.linewidth": 1.6,
                "lines.markersize": 5.0,
                "lines.markeredgewidth": 0.6,
                "errorbar.capsize": 2.2,
                "axes.prop_cycle": cycler(color=NATURE),
                "legend.handlelength": 1.8,
                "legend.labelspacing": 0.35,
            }
        )


def figure(
    rows: int = 1, cols: int = 1, width: str | float = "double", height: float | None = None, **kw
):
    """Grid of small multiples. Default height: 1.45 in per row."""
    l = WIDTH.get(width, width) if isinstance(width, str) else width
    h = height if height is not None else 1.45 * rows
    kw.setdefault("constrained_layout", True)
    return plt.subplots(rows, cols, figsize=(l, h), **kw)


# --- habillage --------------------------------------------------------------
def panel_letter(ax, s: str, x: float = -0.16, y: float = 1.04, size: float | None = None) -> None:
    """Bold panel letter (a, b, c) at the top left, outside the frame."""
    t = size or mpl.rcParams["font.size"] + 3
    ax.text(x, y, s, transform=ax.transAxes, fontsize=t, fontweight="bold", va="bottom", ha="left")


def row_title(ax, text: str, x: float = -0.32) -> None:
    """Vertical title on the left of a row of panels."""
    ax.text(
        x,
        0.5,
        text,
        transform=ax.transAxes,
        rotation=90,
        va="center",
        ha="center",
        fontsize=mpl.rcParams["font.size"],
    )


def handle(
    color: str, label: str, marker: str | None = None, ls: str = "-", lw: float = 1.6
) -> Line2D:
    """Legend entry built by hand (line, marker or both)."""
    return Line2D([], [], color=color, marker=marker, ls=ls, lw=lw, label=label, markersize=4)


def legend_top(
    fig, handles, labels: Sequence[str] | None = None, ncol: int | None = None, y: float = 1.0, **kw
):
    """Shared legend centred above the figure, on one row, without a frame.

    `handles` is a list of Line2D or the pair returned by `ax.get_legend_handles_labels()`."""
    if isinstance(handles, tuple) and len(handles) == 2:
        handles, labels = handles
    if labels is None:
        labels = [p.get_label() for p in handles]
    return fig.legend(
        handles,
        labels,
        loc="lower center",
        bbox_to_anchor=(0.5, y),
        ncol=ncol or len(labels),
        **({"frameon": mpl.rcParams["legend.frameon"]} | kw),
    )


def open_axes(ax, left: bool = True, bottom: bool = True) -> None:
    """Also remove the left or bottom axis (inner panels of small multiples)."""
    ax.spines["left"].set_visible(left)
    ax.spines["bottom"].set_visible(bottom)
    if not left:
        ax.tick_params(left=False, labelleft=False)
    if not bottom:
        ax.tick_params(bottom=False, labelbottom=False)


# --- marks -------------------------------------------------------------------
def band(ax, x, mean, spread, color: str, label: str | None = None, alpha: float = 0.2, **kw):
    """Mean as a solid line with a ±spread band of the same hue."""
    (line,) = ax.plot(x, mean, color=color, label=label, **kw)
    ax.fill_between(
        x, np.asarray(mean) - spread, np.asarray(mean) + spread, color=color, alpha=alpha, lw=0
    )
    return line


def boundaries(ax, xs: Iterable[float], color: str = LIGHT_GREY) -> None:
    """Task or epoch boundaries: thin dashed vertical lines."""
    for x in xs:
        ax.axvline(x, color=color, lw=0.5, ls=(0, (3, 2)), zorder=0)


def shade(ax, x0: float, x1: float, color: str = "#F2F2F2") -> None:
    """Grey background behind a phase, such as an evaluation period."""
    ax.axvspan(x0, x1, color=color, lw=0, zorder=-1)


def stars(p: float) -> str:
    """Usual significance notation."""
    return "***" if p < 1e-3 else "**" if p < 1e-2 else "*" if p < 0.05 else ""


def point_ci(
    ax,
    y: float,
    m: float,
    low: float,
    high: float,
    color: str,
    marker: str = "o",
    filled: bool = True,
    size: float = 4.0,
    **kw,
):
    """Point with a capped horizontal confidence interval (forest plot)."""
    face = color if filled else "white"
    return ax.errorbar(
        [m],
        [y],
        xerr=[[m - low], [high - m]],
        fmt=marker,
        color=color,
        mfc=face,
        mec=color,
        ms=size,
        elinewidth=1.0,
        capsize=2.2,
        capthick=1.0,
        **kw,
    )


def kde(ax, data, grid, color: str = FILL, edge: str = GREY, width=None):
    """Estimated density filled in grey with an outline."""
    from scipy.stats import gaussian_kde

    d = gaussian_kde(data, bw_method=width)(grid)
    ax.fill_between(grid, d, color=color, lw=0)
    ax.plot(grid, d, color=edge, lw=0.9)
    return d


def marker_line(ax, x: float, color: str, **kw) -> None:
    """Thick dashed vertical marker (mean of a condition over a density)."""
    kw.setdefault("lw", 1.3)
    ax.axvline(x, color=color, ls=(0, (4, 2.5)), **kw)


def violin(ax, series, positions, colors, width: float = 0.7):
    """Violins with a light fill and a thick coloured edge, plus mean ± error."""
    parts = ax.violinplot(
        series, positions=positions, widths=width, showextrema=False, showmeans=False
    )
    for body, c in zip(parts["bodies"], colors):
        body.set_facecolor(mpl.colors.to_rgba(c, 0.35))
        body.set_edgecolor(c)
        body.set_linewidth(1.6)
        body.set_alpha(None)
    for s, p in zip(series, positions):
        m, e = np.mean(s), np.std(s) / np.sqrt(len(s)) * 1.96
        ax.errorbar([p], [m], yerr=[e], fmt="o", color=INK, ms=3, capsize=2, lw=1)
    return parts


def boxes(ax, series, labels, color: str = "#92C5DE"):
    """Filled box plots, thin median, no outliers."""
    return ax.boxplot(
        series,
        tick_labels=labels,
        patch_artist=True,
        widths=0.55,
        showfliers=False,
        boxprops=dict(facecolor=color, edgecolor=GREY, lw=0.8),
        medianprops=dict(color=GREY, lw=1.0),
        whiskerprops=dict(color=GREY, lw=0.8),
        capprops=dict(color=GREY, lw=0.8),
    )


def contours(ax, f, xlim, ylim, levels, color: str = "#DADADA", n: int = 200):
    """Grey contour lines of f(x, y) in the background (constant energy-delay product)."""
    X, Y = np.meshgrid(np.linspace(*xlim, n), np.linspace(*ylim, n))
    return ax.contour(X, Y, f(X, Y), levels=levels, colors=color, linewidths=0.7, zorder=0)


# =============================================================================
#  Nature template: clipped axes, points with mean ± SEM, P brackets, bars with points,
#  bubbles, stacked bars, volcano, diverging heatmap, before/after pairs, ellipses,
#  group titles.
# =============================================================================
def _num(text: str) -> str:
    return text.replace(".", ",") if _DECIMAL_COMMA else text


def format_p(p: float, decimals: int | None = None) -> str:
    """Exact P with three significant digits: "0.0044", "5.5 × 10⁻⁵", "10⁻⁵".

    decimals=3: fixed rounding ("0.002") as long as P ≥ 10⁻³, as written above curves."""
    if decimals is not None and p >= 10**-decimals:
        return _num(f"{p:.{decimals}f}")
    if p >= 1e-3:
        return _num(f"{p:.3g}")
    exp = int(np.floor(np.log10(p)))
    mantissa = p / 10**exp
    if round(mantissa, 1) == 1.0:
        return f"10$^{{{exp}}}$"
    return _num(f"{mantissa:.1f}") + f" × 10$^{{{exp}}}$"


def clip_axes(ax, offset: float = 4.0, x: bool = True, y: bool = True) -> None:
    """Spines limited to the extreme ticks and detached from the corner (Prism/Nature style).

    Call it once the limits are final (or through `finish`). Moving a spine creates new ticks,
    so the rotation of the labels is saved then applied again."""
    kept = []
    for axis in (ax.xaxis, ax.yaxis):
        ticks = axis.get_ticklabels()
        if ticks:
            kept.append(
                (
                    axis,
                    ticks[0].get_rotation(),
                    ticks[0].get_horizontalalignment(),
                    ticks[0].get_rotation_mode(),
                    ticks[0].get_fontstyle(),
                )
            )
    for side, wanted, axis, limits in (
        ("bottom", x, ax.xaxis, ax.get_xlim()),
        ("left", y, ax.yaxis, ax.get_ylim()),
    ):
        sp = ax.spines[side]
        if not sp.get_visible():
            continue
        sp.set_position(("outward", offset))
        if not wanted:
            continue
        lo, hi = min(limits), max(limits)
        t = [v for v in axis.get_majorticklocs() if lo - 1e-9 <= v <= hi + 1e-9]
        if len(t) >= 2:
            sp.set_bounds(t[0], t[-1])
    for axis, rot, ha, mode, fstyle in kept:
        for ticks in axis.get_ticklabels():
            ticks.set_rotation(rot)
            ticks.set_horizontalalignment(ha)
            ticks.set_rotation_mode(mode)
            ticks.set_fontstyle(fstyle)


def finish(fig, offset: float = 4.0, exclude: Sequence = ()) -> None:
    """Clip every axis of a figure, except those in `exclude` (maps, framed PCA)."""
    for ax in fig.get_axes():
        if ax in exclude or not ax.axison:
            continue
        clip_axes(ax, offset)


def _swarm(values, step: float, tol: float):
    """Horizontal offsets of a beeswarm: no overlap within `tol`."""
    values = np.asarray(values, float)
    xs = np.zeros(values.size)
    placed: list[tuple[float, float]] = []
    for i in np.argsort(values):
        k = 0
        while True:
            off = 0.0 if k == 0 else ((k + 1) // 2) * step * (1 if k % 2 else -1)
            if all(
                abs(off - xo) >= step * 0.999 or abs(values[i] - vo) >= tol for xo, vo in placed
            ):
                break
            k += 1
        xs[i] = off
        placed.append((off, values[i]))
    return xs


def points_mean(
    ax,
    series,
    positions,
    colors,
    step: float = 0.07,
    tol: float | None = None,
    size: float = 16,
    width: float = 0.42,
    error: str = "sem",
    edge: str = INK,
):
    """Individual points as a swarm, thick mean line and SEM error bars.

    `colors[i]`: one colour for the whole group, or a list with one per point."""
    if tol is None:
        everything = np.concatenate([np.asarray(v, float) for v in series])
        tol = (everything.max() - everything.min()) * 0.035 or 1.0
    for v, x0, c in zip(series, positions, colors):
        v = np.asarray(v, float)
        dx = _swarm(v, step, tol)
        ax.scatter(
            x0 + dx,
            v,
            s=size,
            c=c if not isinstance(c, str) else [c] * v.size,
            edgecolors=edge,
            linewidths=0.5,
            zorder=3,
            clip_on=False,
        )
        m = v.mean()
        e = v.std(ddof=1) / np.sqrt(v.size) if error == "sem" else v.std(ddof=1)
        ax.plot(
            [x0 - width / 2, x0 + width / 2],
            [m, m],
            color=INK,
            lw=1.6,
            zorder=4,
            solid_capstyle="butt",
        )
        ax.errorbar(
            [x0], [m], yerr=[e], color=INK, lw=1.0, capsize=width * 9, capthick=1.0, zorder=4
        )


def bars_points(
    ax, series, positions, colors, width: float = 0.62, step: float = 0.06, size: float = 14
):
    """Mean bar with a black edge, SEM and individual points."""
    everything = np.concatenate([np.asarray(v, float) for v in series])
    tol = (everything.max() - everything.min()) * 0.035 or 1.0
    for v, x0, c in zip(series, positions, colors):
        v = np.asarray(v, float)
        m, e = v.mean(), v.std(ddof=1) / np.sqrt(v.size)
        ax.bar(x0, m, width=width, color=c, edgecolor=INK, linewidth=0.8, zorder=1)
        ax.errorbar([x0], [m], yerr=[e], color=INK, lw=0.9, capsize=3, zorder=2)
        ax.scatter(
            x0 + _swarm(v, step, tol),
            v,
            s=size,
            c=[c] * v.size,
            edgecolors=INK,
            linewidths=0.5,
            zorder=3,
            clip_on=False,
        )


def bracket(
    ax,
    x1: float,
    x2: float,
    y: float,
    p: float | None = None,
    text: str | None = None,
    feet: tuple[float, float] | None = None,
    h: float | None = None,
    size: float | None = None,
) -> None:
    """Comparison bracket with the exact P above it. `feet` sets the height of each end."""
    if h is None:
        lo, hi = ax.get_ylim()
        h = (hi - lo) * 0.04
    b1, b2 = feet if feet is not None else (y - h, y - h)
    ax.plot(
        [x1, x1, x2, x2], [b1, y, y, b2], color=INK, lw=0.7, clip_on=False, solid_joinstyle="miter"
    )
    ax.annotate(
        text if text is not None else format_p(p),
        ((x1 + x2) / 2, y),
        xytext=(0, 1.5),
        textcoords="offset points",
        ha="center",
        va="bottom",
        fontsize=size or mpl.rcParams["font.size"],
        annotation_clip=False,
    )


def error_curve(
    ax, x, mean, error, color: str, label: str | None = None, marker: str = "o", ls="-", **kw
):
    """Line, filled markers and capped error bars of the same hue."""
    kw.setdefault("ms", mpl.rcParams["lines.markersize"])
    return ax.errorbar(
        x,
        mean,
        yerr=error,
        color=color,
        marker=marker,
        ls=ls,
        mfc=color,
        mec=color,
        ecolor=color,
        elinewidth=0.9,
        capthick=0.9,
        label=label,
        **kw,
    )


def p_labels(ax, xs, ys, ps, offset: float = 4.0, decimals: int | None = 3) -> None:
    """Write P above chosen points of a curve."""
    for x, y, p in zip(xs, ys, ps):
        ax.annotate(
            format_p(p, decimals),
            (x, y),
            xytext=(0, offset),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=mpl.rcParams["font.size"] - 0.5,
        )


def group_title(axes, text: str, gap: float = 3.0, italic: bool = False) -> None:
    """Title shared by several panels, with a horizontal rule below it.

    Computed at draw time from the real boxes of the axes, titles included."""
    from matplotlib.transforms import Bbox

    axes = list(axes)
    fig = axes[0].figure

    def box(renderer):
        bb = Bbox.union([a.get_tightbbox(renderer) for a in axes])
        x0 = min(a.get_window_extent(renderer).x0 for a in axes)
        x1 = max(a.get_window_extent(renderer).x1 for a in axes)
        pad = gap * fig.dpi / 72
        return Bbox.from_extents(x0, bb.y0, x1, bb.y1 + pad)

    fig.add_artist(
        mpl.text.Annotation(
            "",
            (1, 1),
            xycoords=box,
            xytext=(0, 1),
            textcoords=box,
            arrowprops=dict(arrowstyle="-", lw=0.7, color=INK, shrinkA=0, shrinkB=0),
        )
    )
    fig.add_artist(
        mpl.text.Annotation(
            text,
            (0.5, 1),
            xycoords=box,
            xytext=(0, 2),
            textcoords="offset points",
            ha="center",
            va="bottom",
            style="italic" if italic else "normal",
        )
    )


def bubbles(
    ax,
    values,
    pvalues,
    rows,
    columns,
    cmap: str = "viridis",
    vmin: float = -0.8,
    vmax: float = 0.8,
    size_max: float = 210,
    size_min: float = 4,
):
    """Bubble matrix: colour = coefficient, area = −log10 P.

    Returns the scatter, for `fig.colorbar`."""
    values, pvalues = np.asarray(values, float), np.asarray(pvalues, float)
    n, m = values.shape
    jj, ii = np.meshgrid(np.arange(m), np.arange(n))
    strength = np.clip(-np.log10(pvalues) / 3.0, 0, 1)  # P = 0,001 -> taille maxi
    sizes = size_min + (size_max - size_min) * strength
    cloud = ax.scatter(
        jj.ravel(),
        ii.ravel(),
        s=sizes.ravel(),
        c=values.ravel(),
        cmap=cmap,
        vmin=vmin,
        vmax=vmax,
        edgecolors=INK,
        linewidths=0.4,
        zorder=3,
    )
    ax.set_xticks(range(m), columns, rotation=90)
    ax.set_yticks(range(n), rows)
    ax.set_xlim(-0.6, m - 0.4)
    ax.set_ylim(n - 0.4, -0.6)
    ax.tick_params(length=0)
    return cloud


def row_block(
    ax, i0: float, i1: float, text: str, x: float = 1.01, text_gap: float = 0.025
) -> None:
    """Vertical rule on the right of a block of rows [i0, i1], with a vertical label."""
    from matplotlib.transforms import blended_transform_factory

    tr = blended_transform_factory(ax.transAxes, ax.transData)
    ax.plot([x, x], [i0 - 0.4, i1 + 0.4], color=INK, lw=0.8, transform=tr, clip_on=False)
    ax.text(
        x + text_gap,
        (i0 + i1) / 2,
        text,
        transform=tr,
        rotation=90,
        ha="center",
        va="center",
        rotation_mode="anchor",
    )


def size_legend(
    ax, ps=(0.05, 0.01, 0.001), title: str = "P", size_max: float = 210, size_min: float = 4, **kw
):
    """Legend for the areas of `bubbles` (empty circles)."""
    handles = []
    for p in ps:
        s = size_min + (size_max - size_min) * min(-np.log10(p) / 3.0, 1)
        handles.append(ax.scatter([], [], s=s, facecolors="none", edgecolors=INK, lw=0.6))
    labels = ["<" + _num(f"{p:g}") for p in ps]
    kw.setdefault("labelspacing", 1.2)
    kw.setdefault("borderpad", 0.6)
    return ax.legend(handles, labels, title=title, frameon=False, **kw)


def stacked_bars(ax, parts, colors, labels=None, positions=None, width: float = 0.86):
    """Bars stacked to 100 % (one column per sample), without edges.

    `parts`: array of categories × samples."""
    parts = np.asarray(parts, float)
    x = np.arange(parts.shape[1]) if positions is None else np.asarray(positions)
    bottom = np.zeros(parts.shape[1])
    for k, (line, c) in enumerate(zip(parts, colors)):
        ax.bar(
            x,
            line,
            bottom=bottom,
            width=width,
            color=c,
            lw=0,
            label=None if labels is None else labels[k],
        )
        bottom += line
    return x


def wedge(
    ax,
    text: str,
    y0: float = 1.03,
    h: float = 0.09,
    color: str = "#D4D4D4",
    rightwards: bool = True,
) -> None:
    """Grey wedge above the axes with its label, showing a decreasing score."""
    from matplotlib.patches import Polygon

    pts = [(0, y0), (0, y0 + h), (1, y0)] if rightwards else [(0, y0), (1, y0 + h), (1, y0)]
    ax.add_patch(
        Polygon(pts, closed=True, transform=ax.transAxes, color=color, lw=0, clip_on=False)
    )
    ax.text(
        0.01 if rightwards else 0.99,
        y0 + h * 0.45,
        text,
        transform=ax.transAxes,
        ha="left" if rightwards else "right",
        va="center",
        fontsize=mpl.rcParams["font.size"] - 0.5,
    )


def diverging_heatmap(
    ax,
    values,
    rows,
    cmap="PiYG_r",
    vmax: float | None = None,
    groups: Sequence[tuple[str, int]] = (),
    separations: Sequence[int] = (),
):
    """Diverging heatmap whose cells are separated by white rules.

    `groups`: [(label, number of columns), ...] titled above with one rule each.
    `separations`: row indices before which to leave a gap."""
    values = np.asarray(values, float)
    vmax = vmax or np.nanmax(np.abs(values))
    n, m = values.shape
    im = ax.pcolormesh(
        np.arange(m + 1),
        np.arange(n + 1),
        values,
        cmap=cmap,
        vmin=-vmax,
        vmax=vmax,
        edgecolors="white",
        linewidth=0.8,
    )
    ax.set_ylim(n, 0)
    ax.set_yticks(np.arange(n) + 0.5, rows)
    ax.set_xticks([])
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    for i in separations:
        ax.axhline(i, color="white", lw=5)
    start = 0
    for label, k in groups:
        ax.plot([start + 0.15, start + k - 0.15], [-0.25, -0.25], color=INK, lw=0.8, clip_on=False)
        ax.text(start + k / 2, -0.4, label, ha="center", va="bottom")
        start += k
    return im


def volcano(
    ax,
    lfc,
    logp,
    p_threshold: float = 0.05,
    lfc_threshold: float = 0.0,
    colors=("#2E6F7E", "#8A5BA8"),
    labels: dict | None = None,
    size: float = 9,
    sides: tuple[str, str] = ("down", "up"),
):
    """Volcano: log2 FC against −log10 P, with the significant points coloured and named.

    Thresholds are dotted; `sides` names the two counts written in the corners."""
    lfc, logp = np.asarray(lfc, float), np.asarray(logp, float)
    limits = -np.log10(p_threshold)
    down = (logp >= limits) & (lfc < -lfc_threshold)
    up = (logp >= limits) & (lfc > lfc_threshold)
    others = ~(down | up)
    ax.scatter(lfc[others], logp[others], s=size, c=INK, lw=0, zorder=2)
    ax.scatter(lfc[down], logp[down], s=size * 1.6, c=colors[0], lw=0, zorder=3)
    ax.scatter(lfc[up], logp[up], s=size * 1.6, c=colors[1], lw=0, zorder=3)
    for v in (-lfc_threshold, lfc_threshold) if lfc_threshold else (0,):
        ax.axvline(v, color=GREY, lw=0.6, ls=(0, (1, 1.5)), zorder=1)
    ax.axhline(limits, color=GREY, lw=0.6, ls=(0, (1, 1.5)), zorder=1)
    ax.text(
        0.02,
        0.97,
        f"{down.sum()} {sides[0]}",
        transform=ax.transAxes,
        color=colors[0],
        ha="left",
        va="top",
    )
    ax.text(
        0.98,
        0.97,
        f"{up.sum()} {sides[1]}",
        transform=ax.transAxes,
        color=colors[1],
        ha="right",
        va="top",
    )
    # names stacked next to the coloured group, spaced out, joined by a thin line
    labels = labels or {}
    spread = 0.075 * (logp.max() - logp.min())
    for sign, mask in ((1, up), (-1, down)):
        chosen = sorted(
            ((n, i) for n, i in labels.items() if np.sign(lfc[i]) == sign),
            key=lambda t: -logp[t[1]],
        )
        if not chosen:
            continue
        x_txt = (lfc[mask].max() + 0.25) if sign > 0 else (lfc[mask].min() - 0.25)
        y_txt = logp[chosen[0][1]]
        for name, i in chosen:
            y_txt = min(y_txt, logp[i])
            ax.annotate(
                name,
                (lfc[i], logp[i]),
                xytext=(x_txt, y_txt),
                textcoords="data",
                ha="left" if sign > 0 else "right",
                va="center",
                fontsize=mpl.rcParams["font.size"] - 0.5,
                arrowprops=dict(arrowstyle="-", lw=0.4, color=GREY, shrinkA=1, shrinkB=2),
            )
            y_txt -= spread
    return down, up


def pairs(ax, before, after, color: str, x=(0, 1), size: float = 16) -> None:
    """Paired before/after measurements joined by a line."""
    for a, b in zip(before, after):
        ax.plot(x, [a, b], color=INK, lw=0.8, zorder=1)
    ax.scatter([x[0]] * len(before), before, s=size, c=color, edgecolors=INK, lw=0.5, zorder=2)
    ax.scatter([x[1]] * len(after), after, s=size, c=color, edgecolors=INK, lw=0.5, zorder=2)


def ellipse(ax, x, y, n_std: float = 2.0, **kw):
    """Dispersion ellipse (covariance) of a scatter, filled and transparent."""
    from matplotlib.patches import Ellipse

    cov = np.cov(x, y)
    val, vec = np.linalg.eigh(cov)
    order = val.argsort()[::-1]
    val, vec = val[order], vec[:, order]
    angle = np.degrees(np.arctan2(vec[1, 0], vec[0, 0]))
    kw.setdefault("lw", 0)
    e = Ellipse(
        (np.mean(x), np.mean(y)),
        2 * n_std * np.sqrt(val[0]),
        2 * n_std * np.sqrt(val[1]),
        angle=angle,
        **kw,
    )
    ax.add_patch(e)
    return e


def _default_folder() -> Path:
    """$PAPERFIG_OUTPUT, else the folder of the running script, else the current folder."""
    env = os.environ.get("PAPERFIG_OUTPUT")
    if env:
        return Path(env)
    script = getattr(sys.modules.get("__main__"), "__file__", None)
    return Path(script).resolve().parent if script else Path.cwd()


def save(
    fig, name: str, formats: Sequence[str] = ("pdf", "png", "svg"), folder: str | Path | None = None
) -> None:
    """Write <folder>/<name>.<fmt> (PNG at 300 dpi, white background).

    Folder: the `folder` argument, else the PAPERFIG_OUTPUT variable, else the folder of the calling
    script (current folder in a notebook)."""
    target = Path(folder) if folder is not None else _default_folder()
    target.mkdir(parents=True, exist_ok=True)
    for fmt in formats:
        path = target / f"{name}.{fmt}"
        fig.savefig(path, facecolor="white")
        try:
            shown = path.resolve().relative_to(Path.cwd())
        except ValueError:
            shown = path.resolve()
        print(f"{fmt.upper():4} {shown}")
    plt.close(fig)
