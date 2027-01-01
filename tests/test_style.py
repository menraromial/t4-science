"""Style edits: application, figure kept in memory, files and privacy."""

from __future__ import annotations

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from conftest import SCRIPT
from pydantic import ValidationError

from t4science.figures.explanation import Explanation
from t4science.figures.live import LiveFigures
from t4science.figures.models import diagrams, gallery, source_of
from t4science.figures.store import FigureStore
from t4science.figures.style import Style
from t4science.project import Project

BLUE, RED = "#2f6db5", "#a8322d"
EXTRA = f"""
ax.lines[0].set_color({BLUE!r})
ax.fill_between(d.power, d.perf - 1, d.perf + 1, color={BLUE!r}, alpha=0.2, lw=0)
ax.text(150, 2, "dupont", color={BLUE!r})
ax.legend()
"""


@pytest.fixture
def live() -> Iterator[LiveFigures]:
    figures = LiveFigures()
    yield figures
    figures.close()


@pytest.fixture
def store(project: Project, live: LiveFigures) -> FigureStore:
    store = FigureStore(project, live)
    store.write_script("f", SCRIPT.format(extra=EXTRA))
    result = store.run("f")
    assert result.ok, result.output
    return store


def _style(**parts: Any) -> Style:
    return Style.model_validate(parts)


def _described(store: FigureStore, element: str) -> dict[str, Any]:
    preview = store.preview("f")
    assert preview is not None
    found: dict[str, Any] = next(e for e in preview.description["elements"] if e["id"] == element)
    return found


def test_a_series_changes_everywhere_at_once(store: FigureStore) -> None:
    trace = {"color": RED, "width": 3, "line": "--", "marker": "D", "fill": 0.5}

    assert store.set_style("f", _style(series={BLUE: trace})).ok

    for element in ("p1.curve1", "p1.band1", "p1.text1", "legend1.handle1"):
        assert _described(store, element)["color"] == RED
    line = _described(store, "p1.curve1")
    assert (line["width"], line["line"], line["marker"]) == (3, "--", "D")
    assert _described(store, "p1.band1")["opacity"] == 0.5


def test_one_element_can_differ_from_its_series(store: FigureStore) -> None:
    store.set_style(
        "f", _style(series={BLUE: {"color": RED}}, elements={"p1.band1": {"color": "#000000"}})
    )

    assert _described(store, "p1.curve1")["color"] == RED
    assert _described(store, "p1.band1")["color"] == "#000000"


def test_axes_legend_and_texts(store: FigureStore) -> None:
    before = _described(store, "p1.x_label")["size"]
    axes = {"grid": "xy", "grid_line": ":", "frame": "closed", "ticks": "in"}

    store.set_style(
        "f",
        _style(
            axes=axes,
            legends={"legend1": {"frame": True, "position": [0.25, 0.75]}},
            texts={"p1.x_label": {"text": "Power $P$", "bold": True}},
            figure={"text": 1.2},
        ),
    )

    preview = store.preview("f")
    assert preview is not None
    shown = preview.description
    assert axes.items() <= shown["axes"].items()
    legend = shown["legends"][0]
    x, y, width, height = legend["box"]
    area = shown["area"]
    assert (x + width / 2 - area[0]) / area[2] == pytest.approx(0.25, abs=0.01)
    assert (y + height / 2 - area[1]) / area[3] == pytest.approx(0.25, abs=0.01)
    label = _described(store, "p1.x_label")
    assert (label["text"], label["bold"]) == ("Power $P$", True)
    assert label["size"] == pytest.approx(before * 1.2, abs=0.01)
    assert 't4-p1.curve1"' in preview.svg


def test_moved_text_stays_where_it_is_dropped(store: FigureStore) -> None:
    extra = 'ax.set_title("Title")'
    store.write_script("f", SCRIPT.format(extra=extra))
    boxes = []
    for offset in ([0, 0], [-20, -15]):
        store.set_style("f", _style(texts={"p1.title": {"offset": offset}}))
        preview = store.preview("f")
        assert preview is not None
        boxes.append((preview.description["area"], _described(store, "p1.title")["box"]))

    (area, before), (area_after, after) = boxes

    assert area_after[2:] == pytest.approx(area[2:], abs=0.5)
    assert after[0] - area_after[0] == pytest.approx(before[0] - area[0] - 20, abs=0.5)
    assert after[1] - area_after[1] == pytest.approx(before[1] - area[1] + 15, abs=0.5)


def test_style_survives_and_can_be_undone(store: FigureStore) -> None:
    original = store.export("f", "figure.svg").read_bytes()
    first = store.preview("f")

    store.set_style("f", _style(series={BLUE: {"color": RED}}))
    exported = store.export("f", "figure.svg").read_bytes()
    store.run("f")

    assert RED.encode() in exported
    assert RED.encode() in store.export("f", "figure.svg").read_bytes()

    store.set_style("f", _style())
    assert first is not None
    assert store.preview("f") == first
    assert store.export("f", "figure.svg").read_bytes() == original


def test_data_is_computed_once(store: FigureStore, project: Project) -> None:
    store.set_style("f", _style(axes={"grid": "y"}))
    (project.root / "measures.csv").unlink()

    assert store.set_style("f", _style(axes={"grid": "x"})).ok


def test_two_figures_can_be_styled_at_the_same_time(store: FigureStore) -> None:
    store.write_script("g", SCRIPT.format(extra=""))
    style = _style(axes={"grid": "y"})

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda name: store.set_style(name, style), ["f", "g"] * 3))

    assert all(r.ok for r in results), [r.output for r in results]
    assert store.get("f").style == store.get("g").style == style


def test_a_style_that_cannot_be_drawn_is_not_kept(store: FigureStore) -> None:
    store.set_style("f", _style(axes={"grid": "y"}))

    result = store.set_style("f", _style(texts={"p1.x_label": {"text": "$x^$"}}))

    assert not result.ok
    assert result.output
    assert store.get("f").style == _style(axes={"grid": "y"})


def test_missing_targets_are_ignored(store: FigureStore) -> None:
    style = _style(
        series={"#123456": {"color": RED}},
        elements={"p9.curve4": {"width": 2}},
        texts={"p9.title": {"bold": True}},
        legends={"legend9": {"visible": False}},
    )

    assert store.set_style("f", style).ok


@pytest.mark.parametrize(
    "parts",
    [
        {"series": {"red": {}}},
        {"series": {BLUE: {"color": "url(x)"}}},
        {"elements": {"../x": {}}},
        {"figure": {"height": 900}},
        {"unknown": 1},
    ],
)
def test_invalid_styles_are_refused(parts: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _style(**parts)


def test_typed_texts_stay_hidden_from_the_agent() -> None:
    style = _style(
        texts={"p1.text1": {"text": "dupont", "bold": True}}, series={BLUE: {"color": RED}}
    )

    protected = style.for_agent("protected")

    assert "dupont" not in json.dumps(protected)
    assert protected["series"] == {BLUE: {"color": RED}}
    assert "dupont" in json.dumps(style.for_agent("open"))


def test_explanation_knows_that_colors_changed(store: FigureStore) -> None:
    fields = ("summary", "reading", "data", "transformations", "findings")
    store.explain("f", Explanation(**dict.fromkeys(fields, "Text.")))

    store.set_style("f", _style(axes={"grid": "y"}))
    assert not store.get("f").explanation_restyled

    store.set_style("f", _style(series={BLUE: {"color": RED}}))
    assert store.get("f").explanation_restyled


@pytest.mark.parametrize("name", sorted(set(gallery()) - set(diagrams())))
def test_every_setting_applies_to_every_gallery_figure(project: Project, name: str) -> None:
    source = source_of(name)
    assert source is not None
    store = FigureStore(project)
    store.write_script(
        "f",
        source,
    )
    trace = {"color": RED, "width": 2, "line": ":", "marker": "s", "size": 4}
    trace |= {"opacity": 0.7, "fill": 0.3}
    everything = _style(
        figure={"text": 0.9, "lines": 1.5, "font": "serif", "height": 4},
        axes={"grid": "xy", "frame": "closed", "ticks": "in", "color": "#444444"},
        legends={"legend1": {"frame": True, "columns": 2, "position": [0.5, 0.5]}},
        series=dict.fromkeys(("#1a1a1a", BLUE, "#f08a3e", "#4daf4a", "#6b6b6b"), trace),
        elements={f"p{i}.{g}1": trace for i in range(1, 9) for g in ("curve", "points", "bars")}
        | {f"p{i}.map1": {"colormap": "cividis"} for i in range(1, 9)},
        texts={
            f"p{i}.{t}": {"bold": True, "offset": [3, 3]}
            for i in range(1, 9)
            for t in ("title", "x_label", "y_label", "text1", "text2")
        },
    )
    (store._dir("f") / "style.json").write_text(json.dumps(everything.as_json()), encoding="utf-8")

    result = store.run("f")

    assert result.ok, result.output
