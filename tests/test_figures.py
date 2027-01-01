"""Exécution isolée, taille exacte, contrôle et versions."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from conftest import SCRIPT

from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.report import for_agent
from t4science.figures.store import FigureStore
from t4science.figures.templates import load_templates
from t4science.project import Project


def _pdf_width_inches(path: Path) -> float:
    box = re.search(rb"/MediaBox \[([^\]]+)\]", path.read_bytes())
    assert box is not None
    return float(box.group(1).split()[2]) / 72


@pytest.mark.parametrize(
    ("template", "width"),
    [(t, w) for t, v in load_templates().items() for w in v["largeurs_po"]],
)
def test_exported_width_is_exactly_the_template_width(
    project: Project, template: str, width: str
) -> None:
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=""))
    store.set_format("f", template, width, decimal_comma=False)

    result = store.run("f")

    assert result.ok, result.output
    assert result.report is not None
    assert result.report.defauts == []
    assert result.data == ["mesures.csv"]
    expected = load_templates()[template]["largeurs_po"][width]
    assert _pdf_width_inches(store.export("f", "figure.pdf")) == pytest.approx(expected, abs=0.005)


def test_control_reports_each_kind_of_defect(project: Project) -> None:
    extra = (
        'ax.text(150, 2, "premier"); ax.text(151, 2, "second")\n'
        'ax.text(250, 1.6, "gros", size=12)\n'
        'ax.text(250, 2.2, "petit", size=3); ax.scatter([105], [2.42])\n'
        'ax.text(100, 2.4, "couvert")'
    )
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=extra))

    report = store.run("f").report

    assert report is not None
    codes = {d.code for d in report.defauts}
    assert codes == {"chevauchement", "texte_grand", "texte_petit", "point_sur_texte"}


def test_a_legend_with_several_entries_is_not_a_defect(project: Project) -> None:
    extra = (
        'ax.plot([100, 300], [1, 2], label="modele"); ax.plot([100, 300], [2, 1], label="autre")'
    )
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=f"{extra}; ax.legend()"))

    report = store.run("f").report

    assert report is not None
    assert report.defauts == []


def test_script_cannot_reach_home_network_or_source_data(project: Project) -> None:
    store = FigureStore(project)
    store.write_script(
        "f",
        f"""
import os, socket
print("maison", os.path.exists({str(Path.home() / ".ssh")!r}), os.path.exists("/etc/passwd"))
for cible in ("{project.root}/mesures.csv", "figure.py"):
    try:
        open(cible, "a"); print("ECRIT", cible)
    except OSError:
        print("refus")
try:
    socket.create_connection(("1.1.1.1", 53), 1); print("RESEAU")
except OSError:
    print("coupe")
""",
    )

    output = store.run("f").output

    assert "maison False False" in output
    assert output.count("refus") == 2
    assert "coupe" in output


def test_failed_run_keeps_previous_export(project: Project) -> None:
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=""))
    store.run("f")
    before = store.export("f", "figure.pdf").read_bytes()

    store.write_script("f", "raise ValueError('dupont')")
    result = store.run("f")

    assert not result.ok
    assert "dupont" in result.output
    assert store.export("f", "figure.pdf").read_bytes() == before
    assert store.get("f").stale


def test_protected_mode_hides_values_from_the_agent(project: Project) -> None:
    store = FigureStore(project)
    store.write_script("f", "x = {}\nx['dupont']")
    failure = store.run("f")
    store.write_script(
        "g",
        SCRIPT.format(
            extra='print("dupont"); ax.text(150, 2, "dupont"); ax.text(151, 2, "martin")'
        ),
    )
    success = store.run("g")

    for result in (failure, success):
        assert "dupont" not in json.dumps(for_agent(result, "protege"))
        assert "dupont" in json.dumps(for_agent(result, "ouvert"))
    assert for_agent(failure, "protege")["erreur"] == "KeyError à la ligne 2 de figure.py"


def test_a_forged_report_leaks_nothing(project: Project) -> None:
    forged = {"largeur_mm": 1, "defauts": [{"code": "dupont", "roles": ["dupont"]}]}
    store = FigureStore(project)
    store.write_script(
        "f",
        SCRIPT.format(extra="") + f"open('out/rapport.json', 'w').write({json.dumps(forged)!r})",
    )

    assert "dupont" not in json.dumps(for_agent(store.run("f"), "protege"))


def test_restore_returns_to_previous_script(project: Project) -> None:
    store = FigureStore(project)
    for source in ("a = 1", "a = 2", "a = 3"):
        store.write_script("f", source)

    store.restore_previous("f")
    store.restore_previous("f")

    assert store.get("f").script == "a = 1"
    with pytest.raises(InvalidInputError):
        store.restore_previous("f")


def test_new_figure_takes_the_format_of_the_latest_one(project: Project) -> None:
    store = FigureStore(project)
    store.write_script("a", "")
    store.set_format("a", "nature", "colonne", decimal_comma=True)

    store.write_script("b", "")

    created = store.get("b")
    assert (created.template, created.width, created.decimal_comma) == ("nature", "colonne", True)


@pytest.mark.parametrize("name", ["../x", "kit", "Majuscule", "", "a/b", ".cache"])
def test_unsafe_names_are_refused(project: Project, name: str) -> None:
    with pytest.raises(InvalidInputError):
        FigureStore(project).write_script(name, "")


def test_files_outside_the_project_are_refused(project: Project) -> None:
    with pytest.raises(InvalidInputError):
        project.resolve("../../etc/passwd")
    with pytest.raises(NotFoundError):
        project.resolve("absent.csv")
