"""Numerical results, markers, and explanation attached to a version of the script."""

from __future__ import annotations

import json
from typing import Any

import pytest
from conftest import SCRIPT

from t4science.errors import InvalidInputError
from t4science.figures.explanation import (
    Explanation,
    Result,
    check_formulas,
    describe_results,
    render,
)
from t4science.figures.report import for_agent
from t4science.figures.store import FigureStore
from t4science.project import Project

RESULTS = [
    Result(key="median", value=12.3456, unit="ms", group="a_b*c"),
    Result(key="median", value=20, unit="ms", group="zeta"),
    Result(key="measures", value=12480),
    Result(key="loss", value=-3.5, unit="%"),
    Result(key="slope", value=1.234e-6, unit="J/op"),
]


def _explanation(**changes: str) -> Explanation:
    texts: dict[str, Any] = dict.fromkeys(
        ("summary", "reading", "data", "transformations", "findings"), "Text."
    )
    return Explanation(**(texts | changes))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[[median#1]]", "12,35\u00a0ms"),
        ("[[measures]]", "12\u202f480"),
        ("[[loss]]", "\u22123,5\u00a0%"),
        ("[[slope]]", "1,234\u00a0×\u00a010⁻⁶\u00a0J/op"),
        ("[[group#1]]", "a\\_b\\*c"),
        ("$m = [[median#1]]$", r"$m = 12{,}35\,\mathrm{ms}$"),
        ("$$p = [[loss]]$$", r"$$p = -3{,}5\,\mathrm{\%}$$"),
        (r"\(k = [[slope]]\)", r"\(k = 1{,}234 \times 10^{-6}\,\mathrm{J/op}\)"),
        ("$n_{[[group#2]]}$", r"$n_{\text{zeta}}$"),
        (r"5 \$ then [[measures]] \$", "5 \\$ then 12\u202f480 \\$"),
        ("[[median]] [[missing]] [[median#9]]", "? ? ?"),
    ],
)
def test_markers_become_values(text: str, expected: str) -> None:
    assert render(text, RESULTS, "fr") == expected


def test_numbers_follow_the_language() -> None:
    text = "[[median#1]], [[measures]], $[[loss]]$"

    assert render(text, RESULTS, "en") == "12.35\u00a0ms, 12\u202f480, $-3.5\\,\\mathrm{\\%}$"


def test_protected_mode_only_passes_text_written_in_the_script() -> None:
    script = "t4.result('median', v, 'ms', group=g); t4.result(f'n_{g}', 3)"
    results = [
        Result(key="median", value=1.23456, unit="ms", group="dupont"),
        Result(key="n_dupont", value=3),
        Result(key="median", value=2, unit="dupont"),
    ]

    protected = describe_results(results, script, "protected")

    assert "dupont" not in json.dumps(protected)
    assert [(r["marker"], r["value"]) for r in protected] == [
        ("[[median#1]]", 1.235),
        ("[[median]]", 2),
    ]
    assert "dupont" in json.dumps(describe_results(results, script, "open"))


def _write(store: FigureStore, extra: str) -> dict[str, Any]:
    store.write_script("f", SCRIPT.format(extra=extra))
    result = store.run("f")
    assert result.ok, result.output
    return for_agent(result, "protected")


def test_script_results_reach_the_agent(project: Project) -> None:
    answer = _write(
        FigureStore(project), 't4.result("top", d.perf.max(), "op/s", group=d.server[0])'
    )

    assert answer["results"] == [
        {
            "marker": "[[top#1]]",
            "value": 2.5,
            "unit": "op/s",
            "group_name": "hidden, quote it with [[group#1]]",
        }
    ]


@pytest.mark.parametrize(
    "call",
    ['t4.result("Free name", 1)', 't4.result("x", float("nan"))', 't4.result("group", 1)'],
)
def test_invalid_results_stop_the_script(project: Project, call: str) -> None:
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=call))

    assert "ValueError" in store.run("f").output


def test_forged_results_are_ignored(project: Project) -> None:
    store = FigureStore(project)
    forged = json.dumps([{"key": "dupont martin", "value": "x"}])
    store.write_script(
        "f", SCRIPT.format(extra="") + f"open('out/results.json', 'w').write({forged!r})"
    )

    assert store.run("f").results == []


def test_explanation_follows_the_script_version(project: Project) -> None:
    store = FigureStore(project)
    _write(store, 't4.result("top", 1)')
    store.explain("f", _explanation(findings="One: [[top]]."))
    _write(store, 't4.result("other", 2)')

    changed = store.get("f")
    assert changed.explanation is not None
    assert changed.explanation_stale
    assert changed.explanation.results[0].key == "top"

    store.explain("f", _explanation(findings="Two: [[other]]."))
    assert not store.get("f").explanation_stale

    store.restore_previous("f")
    restored = store.get("f")
    assert restored.explanation is not None
    assert restored.explanation.explanation.findings == "One: [[top]]."
    assert not restored.explanation_stale


def test_explanation_needs_known_markers_and_a_figure(project: Project) -> None:
    store = FigureStore(project)
    _write(store, 't4.result("top", 1)')
    with pytest.raises(InvalidInputError, match=r"\[\[wrong\]\].*\[\[top\]\]"):
        store.explain("f", _explanation(findings="[[wrong]]"))

    store.write_script("f", "raise ValueError")
    store.run("f")
    with pytest.raises(InvalidInputError, match="has not produced"):
        store.explain("f", _explanation())


@pytest.mark.parametrize("formula", ["$b = lfloor x rfloor$", "$a \times b$", "$$\frac{a}{b}$$"])
def test_damaged_formulas_are_refused(formula: str) -> None:
    with pytest.raises(InvalidInputError, match="backslash"):
        check_formulas(_explanation(data=formula))


def test_sound_formulas_are_accepted() -> None:
    text = r"The text and left side: $b = \lfloor \text{times} \rfloor \times x_{max}$"
    check_formulas(_explanation(data=text + "\n\n- a\tb"))
