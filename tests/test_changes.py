"""Changes made on the image, as lines of the script."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from typing import Any

import pytest
from conftest import SCRIPT

from t4science.errors import InvalidInputError
from t4science.figures import changes
from t4science.figures.kit import t4marks, t4style
from t4science.figures.live import LiveFigures
from t4science.figures.store import DESCRIPTION, FigureStore
from t4science.figures.style import PLACED, Mark, Style
from t4science.mcp_server import build_server
from t4science.project import Project

BLUE, RED = "#2f6db5", "#a8322d"
DRAWING = SCRIPT.format(extra=f"ax.lines[0].set_color({BLUE!r})\nax.legend()\n")
TARGETS = {
    "figure": "figure", "axes": "axes", "p1": "panels", "p12.x": "scales", BLUE: "series",
    "p1.curve2": "elements", "p2.bars1": "elements", "p1.x_label": "texts", "p1.title": "texts",
    "p1.title_left": "texts", "p1.text3": "texts", "legend1": "legends",
}  # fmt: skip
FORMS: dict[str, dict[str, Any]] = {
    "text": {"at": (120, 2.4), "text": "Limite «$P$»", "to": (150, 1.9), "bend": 0.2},
    "object": {"at": (140, 1.6), "name": "server", "size": 24, "color": RED},
    "arrow": {"start": (110, 1.6), "end": (150, 2.2), "head": "both"},
    "line": {"start": (110, 1.6), "end": (150, 2.2), "line": "--"},
    "bracket": {"start": (110, 1.6), "end": (150, 1.6)},
    "box": {"start": (110, 1.6), "end": (130, 2.2), "round": 3, "rotation": 10},
    "ellipse": {"start": (110, 1.6), "end": (130, 2.2), "fill": RED, "opacity": 0.3},
    "triangle": {"start": (110, 1.6), "end": (130, 2.2)},
    "diamond": {"start": (110, 1.6), "end": (130, 2.2)},
    "hexagon": {"start": (110, 1.6), "end": (130, 2.2)},
    "star": {"start": (110, 1.6), "end": (130, 2.2)},
    "band": {"x": (110, 130), "order": "back"},
    "rule": {"y": 2, "line": ":"},
    "pen": {"points": [(110, 1.6), (120, 2), (130, 1.7)]},
}


@pytest.fixture
def store(project: Project) -> Iterator[FigureStore]:
    live = LiveFigures()
    store = FigureStore(project, live)
    store.write_script("f", DRAWING)
    assert store.run("f").ok
    yield store
    live.close()


def _style(**parts: Any) -> Style:
    return Style.model_validate(parts)


def _shown(store: FigureStore) -> dict[str, Any]:
    preview = store.preview("f")
    assert preview is not None
    return preview.description


def _element(store: FigureStore, name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(e for e in _shown(store)["elements"] if e["id"] == name)
    return found


def test_the_kit_and_the_application_know_the_same_settings() -> None:
    fields = Style.model_fields
    for part, names in t4style.SETTINGS.items():
        model = Style().model_json_schema()["$defs"][
            {
                "figure": "FigurePart", "axes": "AxesPart", "panels": "PanelPart",
                "scales": "ScalePart", "series": "Trace", "elements": "Trace",
                "texts": "TextPart", "legends": "LegendPart",
            }[part]
        ]  # fmt: skip
        assert set(names.split()) == set(model["properties"]), part
    assert {*t4style.SETTINGS, "marks"} == set(fields)
    assert set(t4marks.KINDS) == set(PLACED) == set(FORMS)
    for target, part in TARGETS.items():
        assert changes.part_of(target) == t4style.part_of(target) == part


def test_a_script_gives_back_the_changes_written_in_it() -> None:
    style = _style(
        figure={"width": 3.25, "background": "#ffffff"},
        panels={"p1": {"grid": "y"}},
        scales={"p1.x": {"min": 100, "max": 200.5, "names": {"100": 'dé"but'}}},
        series={BLUE: {"color": RED, "hatch": "\\"}},
        texts={"p1.x_label": {"text": "Puissance\n$P$ (W)"}},
        marks=[{"kind": kind, **settings} for kind, settings in FORMS.items()],
    )

    script = changes.write(DRAWING, style)

    assert changes.read(script) == style
    assert changes.write(script, changes.read(script)) == script
    assert changes.without(script) == DRAWING
    assert changes.write(script, Style()) == DRAWING
    assert changes.content(script) == changes.content(DRAWING)
    assert script.index(changes.HEADER) < script.index("t4.export")
    assert all(len(line) <= 100 for line in script.split("\n"))


def test_lines_of_the_author_stay_theirs() -> None:
    computed = 't4.add("rule", y=max(d.perf))\n'
    script = DRAWING.replace(
        "t4.export", f'{computed}t4.change("axes", grid="y")  # mine\nt4.export'
    )

    changed = changes.write(script, _style(axes={"grid": "x"}))

    assert changes.read(script) == _style(axes={"grid": "y"})
    assert computed in changed
    assert 'grid="y"' not in changed
    assert (
        changes.places(changed)["axes"]
        == changed.split("\n").index('t4.change("axes", grid="x")') + 1
    )


def test_the_agent_writes_again_a_script_that_was_changed_by_hand() -> None:
    mine = changes.write(
        DRAWING, _style(axes={"grid": "y", "frame": "closed"}, marks=[{"kind": "rule", "y": 3}])
    )
    theirs = DRAWING.replace("t4.export", 't4.change("axes", grid="none")\nt4.export') + "# new\n"

    found = changes.read(changes.kept(mine, theirs))

    assert found == _style(
        axes={"grid": "none", "frame": "closed"}, marks=[{"kind": "rule", "y": 3}]
    )
    assert changes.kept(DRAWING, "1 +") == "1 +"
    with pytest.raises(InvalidInputError):
        changes.kept(mine, "1 +")


def test_words_typed_by_the_user_stay_hidden() -> None:
    style = _style(
        texts={"p1.title": {"text": "dupont", "bold": True}},
        scales={"p1.x": {"names": {"a": "dupont"}}},
        marks=[{"kind": "text", "at": (0, 0), "text": "dupont"}],
    )

    told = "\n".join(changes.statements(changes.masked(style)))

    assert "dupont" not in told
    assert "bold=True" in told


@pytest.mark.parametrize(
    "mark",
    [
        {"kind": "text", "at": (0, 0)},
        {"kind": "band", "x": 3},
        {"kind": "rule", "x": 3, "y": 2},
        {"kind": "rule", "y": float("nan")},
        {"kind": "object", "at": (0, 0), "name": "../x"},
    ],
)
def test_incomplete_marks_are_refused(mark: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=r"needs|NaN|finite|pattern"):
        Mark.model_validate(mark)


def test_every_form_is_drawn(store: FigureStore) -> None:
    marks = [{"kind": kind, **settings} for kind, settings in FORMS.items()]
    outside = {"kind": "star", "panel": 0, "start": (0.1, 0.1), "end": (0.2, 0.2)}

    result = store.set_style("f", _style(marks=[*marks, outside, {"kind": "rule", "x": 9e9}]))

    assert result.ok, result.output
    shown = _shown(store)["marks"]
    assert len(shown) == len(FORMS) + 2
    assert all(min(m["box"][2:]) >= 0 and max(m["box"][2:]) > 3 for m in shown[:-1])
    assert "server" in store.get("f").script


def test_every_change_goes_to_the_script_and_to_the_exports(store: FigureStore) -> None:
    assert store.set_style("f", _style(series={BLUE: {"color": RED}})).ok
    assert f't4.change("{BLUE}", color="{RED}")' in store.get("f").script
    assert not store.get("f").stale

    assert RED.encode() in store.export("f", "figure.svg").read_bytes()
    assert store.run("f").ok
    assert RED.encode() in store.export("f", "figure.svg").read_bytes()

    store.restore_previous("f")
    assert store.get("f").script == DRAWING


def test_changes_of_a_former_version_join_the_script(store: FigureStore) -> None:
    file = store._dir("f") / "style.json"
    file.write_text(json.dumps({"series": {BLUE: {"color": RED}}}), encoding="utf-8")
    assert store.run("f").ok
    former = store.get("f").style
    assert former == _style(series={BLUE: {"color": RED}})

    store.set_style("f", former.model_copy(update=dict(_style(axes={"grid": "y"}))))

    assert not file.exists()
    assert store.get("f").style == _style(axes={"grid": "y"})


def test_a_drawing_of_a_former_version_is_drawn_again(store: FigureStore) -> None:
    file = store.export("f", "figure.pdf").parent / "elements.json"
    description = json.loads(file.read_text(encoding="utf-8"))
    assert description["version"] == t4style.DESCRIPTION == DESCRIPTION
    for added in ("version", "panels", "marks", "width"):
        del description[added]
    file.write_text(json.dumps(description), encoding="utf-8")
    assert store.preview("f") is None
    before = store.get("f").script

    assert store.set_style("f", Style()).ok

    assert _shown(store)["panels"]
    assert store.get("f").script == before


def test_a_text_added_on_the_image_is_read_once(store: FigureStore) -> None:
    result = store.set_style("f", _style(marks=[{"kind": "text", "at": (150, 1.7), "text": "Gap"}]))

    assert result.ok, result.output
    assert result.report is not None
    assert result.report.defects == []


def test_the_agent_keeps_or_drops_what_was_done_by_hand(
    project: Project, store: FigureStore
) -> None:
    def call(tool: str, **arguments: Any) -> dict[str, Any]:
        content = asyncio.run(build_server(project).call_tool(tool, arguments))
        blocks = content[0] if isinstance(content, tuple) else content
        found: dict[str, Any] = json.loads(blocks[0].text)  # type: ignore[union-attr, index]
        return found

    store.set_style("f", _style(series={BLUE: {"width": 3}}, marks=[{"kind": "rule", "y": 2}]))

    found = call("read_figure", name="f")
    call("write_figure", name="f", script=DRAWING.replace("Power (W)", "Power (watts)"))

    assert found["script"] == DRAWING
    assert len(found["changes_made_by_hand"]) == 2
    kept = store.get("f")
    assert "Power (watts)" in kept.script
    assert kept.style == _style(series={BLUE: {"width": 3}}, marks=[{"kind": "rule", "y": 2}])

    call("write_figure", name="f", script=DRAWING, changes_by_hand="drop")

    assert store.get("f").script == DRAWING


def test_size_scales_and_forms_of_the_curves(store: FigureStore) -> None:
    style = _style(
        figure={"width": 5, "height": 4, "background": "#f6f4ee"},
        scales={"p1.x": {"min": 100, "max": 400, "scale": "log"}, "p1.y": {"reversed": True}},
        series={BLUE: {"path": "smooth", "area": 0.2, "hollow": True, "every": 2, "marker": "o"}},
    )

    result = store.set_style("f", style)

    assert result.ok, result.output
    shown = _shown(store)
    assert (shown["width"], shown["height"]) == pytest.approx((5, 4), abs=0.02)
    x = shown["panels"][0]["x"]
    assert (x["scale"], x["min"], x["max"]) == ("log", 100, 400)
    assert shown["panels"][0]["y"]["reversed"]


def test_a_hidden_curve_leaves_the_legend(store: FigureStore) -> None:
    names = [e["id"] for e in _shown_after(store, _style())["elements"]]
    assert "legend1.handle1" in names

    shown = _shown_after(store, _style(series={BLUE: {"visible": False}}))

    curve = next(e for e in shown["elements"] if e["id"] == "p1.curve1")
    assert curve["visible"] is False
    assert not any(
        e["id"] == "legend1.handle1" and e.get("visible", True) for e in shown["elements"]
    )


def _shown_after(store: FigureStore, style: Style) -> dict[str, Any]:
    result = store.set_style("f", style)
    assert result.ok, result.output
    return _shown(store)
