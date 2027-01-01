"""Résultats numériques, marqueurs et explication attachée à une version du script."""

from __future__ import annotations

import json
from typing import Any

import pytest
from conftest import SCRIPT

from t4science.errors import InvalidInputError
from t4science.figures.explanation import Explanation, Result, describe_results, render
from t4science.figures.report import for_agent
from t4science.figures.store import FigureStore
from t4science.project import Project

RESULTS = [
    Result(cle="mediane", valeur=12.3456, unite="ms", groupe="a_b*c"),
    Result(cle="mediane", valeur=20, unite="ms", groupe="zeta"),
    Result(cle="mesures", valeur=12480),
    Result(cle="perte", valeur=-3.5, unite="%"),
    Result(cle="pente", valeur=1.234e-6, unite="J/op"),
]


def _explanation(**changes: str) -> Explanation:
    texts: dict[str, Any] = dict.fromkeys(
        ("en_bref", "lecture", "donnees", "transformations", "constats"), "Texte."
    )
    return Explanation(**(texts | changes))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[[mediane#1]]", "12,35\u00a0ms"),
        ("[[mesures]]", "12\u202f480"),
        ("[[perte]]", "\u22123,5\u00a0%"),
        ("[[pente]]", "1,234\u00a0×\u00a010⁻⁶\u00a0J/op"),
        ("[[groupe#1]]", "a\\_b\\*c"),
        ("$m = [[mediane#1]]$", r"$m = 12{,}35\,\mathrm{ms}$"),
        ("$$p = [[perte]]$$", r"$$p = -3{,}5\,\mathrm{\%}$$"),
        (r"\(k = [[pente]]\)", r"\(k = 1{,}234 \times 10^{-6}\,\mathrm{J/op}\)"),
        ("$n_{[[groupe#2]]}$", r"$n_{\text{zeta}}$"),
        (r"5 \$ puis [[mesures]] \$", "5 \\$ puis 12\u202f480 \\$"),
        ("[[mediane]] [[absent]] [[mediane#9]]", "? ? ?"),
    ],
)
def test_markers_become_values(text: str, expected: str) -> None:
    assert render(text, RESULTS) == expected


def test_protected_mode_only_passes_text_written_in_the_script() -> None:
    script = "t4.resultat('mediane', v, 'ms', groupe=g); t4.resultat(f'n_{g}', 3)"
    results = [
        Result(cle="mediane", valeur=1.23456, unite="ms", groupe="dupont"),
        Result(cle="n_dupont", valeur=3),
        Result(cle="mediane", valeur=2, unite="dupont"),
    ]

    protected = describe_results(results, script, "protege")

    assert "dupont" not in json.dumps(protected)
    assert [(r["marqueur"], r["valeur"]) for r in protected] == [
        ("[[mediane#1]]", 1.235),
        ("[[mediane]]", 2),
    ]
    assert "dupont" in json.dumps(describe_results(results, script, "ouvert"))


def _write(store: FigureStore, extra: str) -> dict[str, Any]:
    store.write_script("f", SCRIPT.format(extra=extra))
    result = store.run("f")
    assert result.ok, result.output
    return for_agent(result, "protege")


def test_script_results_reach_the_agent(project: Project) -> None:
    answer = _write(
        FigureStore(project), 't4.resultat("maxi", d.perf.max(), "op/s", groupe=d.serveur[0])'
    )

    assert answer["resultats"] == [
        {
            "marqueur": "[[maxi#1]]",
            "valeur": 2.5,
            "unite": "op/s",
            "nom_du_groupe": "masqué, à citer par [[groupe#1]]",
        }
    ]


@pytest.mark.parametrize(
    "call",
    ['t4.resultat("Nom libre", 1)', 't4.resultat("x", float("nan"))', 't4.resultat("groupe", 1)'],
)
def test_invalid_results_stop_the_script(project: Project, call: str) -> None:
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=call))

    assert "ValueError" in store.run("f").output


def test_forged_results_are_ignored(project: Project) -> None:
    store = FigureStore(project)
    forged = json.dumps([{"cle": "dupont martin", "valeur": "x"}])
    store.write_script(
        "f", SCRIPT.format(extra="") + f"open('out/resultats.json', 'w').write({forged!r})"
    )

    assert store.run("f").results == []


def test_explanation_follows_the_script_version(project: Project) -> None:
    store = FigureStore(project)
    _write(store, 't4.resultat("maxi", 1)')
    store.explain("f", _explanation(constats="Un : [[maxi]]."))
    _write(store, 't4.resultat("autre", 2)')

    changed = store.get("f")
    assert changed.explanation is not None
    assert changed.explanation_stale
    assert changed.explanation.resultats[0].cle == "maxi"

    store.explain("f", _explanation(constats="Deux : [[autre]]."))
    assert not store.get("f").explanation_stale

    store.restore_previous("f")
    restored = store.get("f")
    assert restored.explanation is not None
    assert restored.explanation.explication.constats == "Un : [[maxi]]."
    assert not restored.explanation_stale


def test_explanation_needs_known_markers_and_a_figure(project: Project) -> None:
    store = FigureStore(project)
    _write(store, 't4.resultat("maxi", 1)')
    with pytest.raises(InvalidInputError, match=r"\[\[faux\]\].*\[\[maxi\]\]"):
        store.explain("f", _explanation(constats="[[faux]]"))

    store.write_script("f", "raise ValueError")
    store.run("f")
    with pytest.raises(InvalidInputError, match="n'a pas produit"):
        store.explain("f", _explanation())
