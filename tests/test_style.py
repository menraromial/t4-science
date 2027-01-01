"""Retouches de style : application, atelier en mémoire, fichiers et confidentialité."""

from __future__ import annotations

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from conftest import SCRIPT
from pydantic import ValidationError

from t4science.agents.prompt import gallery, gallery_source
from t4science.figures.explanation import Explanation
from t4science.figures.live import LiveFigures
from t4science.figures.store import FigureStore
from t4science.figures.style import Style
from t4science.project import Project

BLUE, RED = "#2f6db5", "#a8322d"
EXTRA = f"""
ax.lines[0].set_color({BLUE!r})
ax.fill_between(d.puissance, d.perf - 1, d.perf + 1, color={BLUE!r}, alpha=0.2, lw=0)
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
    trace = {"couleur": RED, "epaisseur": 3, "trait": "--", "marqueur": "D", "remplissage": 0.5}

    assert store.set_style("f", _style(series={BLUE: trace})).ok

    for element in ("p1.courbe1", "p1.bande1", "p1.texte1", "legende1.repere1"):
        assert _described(store, element)["couleur"] == RED
    line = _described(store, "p1.courbe1")
    assert (line["epaisseur"], line["trait"], line["marqueur"]) == (3, "--", "D")
    assert _described(store, "p1.bande1")["opacite"] == 0.5


def test_one_element_can_differ_from_its_series(store: FigureStore) -> None:
    store.set_style(
        "f", _style(series={BLUE: {"couleur": RED}}, elements={"p1.bande1": {"couleur": "#000000"}})
    )

    assert _described(store, "p1.courbe1")["couleur"] == RED
    assert _described(store, "p1.bande1")["couleur"] == "#000000"


def test_axes_legend_and_texts(store: FigureStore) -> None:
    before = _described(store, "p1.nom_x")["taille"]
    axes = {"grille": "xy", "grille_trait": ":", "cadre": "ferme", "graduations": "dedans"}

    store.set_style(
        "f",
        _style(
            axes=axes,
            legendes={"legende1": {"cadre": True, "position": [0.25, 0.75]}},
            textes={"p1.nom_x": {"texte": "Puissance $P$", "gras": True}},
            figure={"texte": 1.2},
        ),
    )

    preview = store.preview("f")
    assert preview is not None
    shown = preview.description
    assert axes.items() <= shown["axes"].items()
    legend = shown["legendes"][0]
    x, y, width, height = legend["boite"]
    zone = shown["zone"]
    assert (x + width / 2 - zone[0]) / zone[2] == pytest.approx(0.25, abs=0.01)
    assert (y + height / 2 - zone[1]) / zone[3] == pytest.approx(0.25, abs=0.01)
    label = _described(store, "p1.nom_x")
    assert (label["texte"], label["gras"]) == ("Puissance $P$", True)
    assert label["taille"] == pytest.approx(before * 1.2, abs=0.01)
    assert 't4-p1.courbe1"' in preview.svg


def test_moved_text_stays_where_it_is_dropped(store: FigureStore) -> None:
    extra = 'ax.set_title("Titre")'
    store.write_script("f", SCRIPT.format(extra=extra))
    boxes = []
    for offset in ([0, 0], [-20, -15]):
        store.set_style("f", _style(textes={"p1.titre": {"decalage": offset}}))
        preview = store.preview("f")
        assert preview is not None
        boxes.append((preview.description["zone"], _described(store, "p1.titre")["boite"]))

    (zone, before), (zone_after, after) = boxes

    assert zone_after[2:] == pytest.approx(zone[2:], abs=0.5)
    assert after[0] - zone_after[0] == pytest.approx(before[0] - zone[0] - 20, abs=0.5)
    assert after[1] - zone_after[1] == pytest.approx(before[1] - zone[1] + 15, abs=0.5)


def test_style_survives_and_can_be_undone(store: FigureStore) -> None:
    original = store.export("f", "figure.svg").read_bytes()
    first = store.preview("f")

    store.set_style("f", _style(series={BLUE: {"couleur": RED}}))
    exported = store.export("f", "figure.svg").read_bytes()
    store.run("f")

    assert RED.encode() in exported
    assert RED.encode() in store.export("f", "figure.svg").read_bytes()

    store.set_style("f", _style())
    assert first is not None
    assert store.preview("f") == first
    assert store.export("f", "figure.svg").read_bytes() == original


def test_data_is_computed_once(store: FigureStore, project: Project) -> None:
    store.set_style("f", _style(axes={"grille": "y"}))
    (project.root / "mesures.csv").unlink()

    assert store.set_style("f", _style(axes={"grille": "x"})).ok


def test_two_figures_can_be_styled_at_the_same_time(store: FigureStore) -> None:
    store.write_script("g", SCRIPT.format(extra=""))
    style = _style(axes={"grille": "y"})

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda name: store.set_style(name, style), ["f", "g"] * 3))

    assert all(r.ok for r in results), [r.output for r in results]
    assert store.get("f").style == store.get("g").style == style


def test_a_style_that_cannot_be_drawn_is_not_kept(store: FigureStore) -> None:
    store.set_style("f", _style(axes={"grille": "y"}))

    result = store.set_style("f", _style(textes={"p1.nom_x": {"texte": "$x^$"}}))

    assert not result.ok
    assert result.output
    assert store.get("f").style == _style(axes={"grille": "y"})


def test_missing_targets_are_ignored(store: FigureStore) -> None:
    style = _style(
        series={"#123456": {"couleur": RED}},
        elements={"p9.courbe4": {"epaisseur": 2}},
        textes={"p9.titre": {"gras": True}},
        legendes={"legende9": {"visible": False}},
    )

    assert store.set_style("f", style).ok


@pytest.mark.parametrize(
    "parts",
    [
        {"series": {"rouge": {}}},
        {"series": {BLUE: {"couleur": "url(x)"}}},
        {"elements": {"../x": {}}},
        {"figure": {"hauteur": 900}},
        {"inconnu": 1},
    ],
)
def test_invalid_styles_are_refused(parts: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _style(**parts)


def test_typed_texts_stay_hidden_from_the_agent() -> None:
    style = _style(
        textes={"p1.texte1": {"texte": "dupont", "gras": True}}, series={BLUE: {"couleur": RED}}
    )

    protected = style.for_agent("protege")

    assert "dupont" not in json.dumps(protected)
    assert protected["series"] == {BLUE: {"couleur": RED}}
    assert "dupont" in json.dumps(style.for_agent("ouvert"))


def test_explanation_knows_that_colors_changed(store: FigureStore) -> None:
    fields = ("en_bref", "lecture", "donnees", "transformations", "constats")
    store.explain("f", Explanation(**dict.fromkeys(fields, "Texte.")))

    store.set_style("f", _style(axes={"grille": "y"}))
    assert not store.get("f").explanation_restyled

    store.set_style("f", _style(series={BLUE: {"couleur": RED}}))
    assert store.get("f").explanation_restyled


@pytest.mark.parametrize("name", sorted(gallery()))
def test_every_setting_applies_to_every_gallery_figure(project: Project, name: str) -> None:
    source = gallery_source(name)
    assert source is not None
    store = FigureStore(project)
    store.write_script(
        "f",
        "import figpapier as _fp, t4fig as _t4\n"
        "_fp.sauver = lambda fig, *a, **k: _t4.exporter(fig)\n"
        + source.replace("from __future__ import annotations\n", ""),
    )
    trace = {"couleur": RED, "epaisseur": 2, "trait": ":", "marqueur": "s", "taille": 4}
    trace |= {"opacite": 0.7, "remplissage": 0.3}
    everything = _style(
        figure={"texte": 0.9, "traits": 1.5, "police": "serif", "hauteur": 4},
        axes={"grille": "xy", "cadre": "ferme", "graduations": "dedans", "couleur": "#444444"},
        legendes={"legende1": {"cadre": True, "colonnes": 2, "position": [0.5, 0.5]}},
        series=dict.fromkeys(("#1a1a1a", BLUE, "#f08a3e", "#4daf4a", "#6b6b6b"), trace),
        elements={f"p{i}.{g}1": trace for i in range(1, 9) for g in ("courbe", "points", "barres")}
        | {f"p{i}.carte1": {"palette": "cividis"} for i in range(1, 9)},
        textes={
            f"p{i}.{t}": {"gras": True, "decalage": [3, 3]}
            for i in range(1, 9)
            for t in ("titre", "nom_x", "nom_y", "texte1", "texte2")
        },
    )
    (store._dir("f") / "style.json").write_text(json.dumps(everything.as_json()), encoding="utf-8")

    result = store.run("f")

    assert result.ok, result.output
