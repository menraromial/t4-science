"""Isolated runs, exact size, inspection and versions."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from conftest import SCRIPT

from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.report import for_agent
from t4science.figures.store import FigureStore
from t4science.figures.templates import shipped
from t4science.project import Project


def _pdf_width_inches(path: Path) -> float:
    box = re.search(rb"/MediaBox \[([^\]]+)\]", path.read_bytes())
    assert box is not None
    return float(box.group(1).split()[2]) / 72


@pytest.mark.parametrize(
    ("template", "width"),
    [(i, w) for i, t in shipped().items() for w in t.widths_in.model_dump(exclude_none=True)],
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
    assert result.report.defects == []
    assert result.data == ["measures.csv"]
    expected = getattr(shipped()[template].widths_in, width)
    assert _pdf_width_inches(store.export("f", "figure.pdf")) == pytest.approx(expected, abs=0.005)


def test_control_reports_each_kind_of_defect(project: Project) -> None:
    extra = (
        'ax.text(150, 2, "first"); ax.text(151, 2, "second")\n'
        'ax.text(250, 1.6, "big", size=12)\n'
        'ax.text(250, 2.2, "small", size=3); ax.scatter([105], [2.42])\n'
        'ax.text(100, 2.4, "covered")'
    )
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=extra))
    store.set_format("f", "sigmetrics", "full", decimal_comma=False)

    report = store.run("f").report

    assert report is not None
    codes = {d.code for d in report.defects}
    assert codes == {"overlap", "text_large", "text_small", "point_on_text"}


def test_a_legend_with_several_entries_is_not_a_defect(project: Project) -> None:
    extra = 'ax.plot([100, 300], [1, 2], label="model"); ax.plot([100, 300], [2, 1], label="other")'
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=f"{extra}; ax.legend()"))

    report = store.run("f").report

    assert report is not None
    assert report.defects == []


def test_script_cannot_reach_home_network_or_source_data(project: Project) -> None:
    store = FigureStore(project)
    store.write_script(
        "f",
        f"""
import os, socket
print("home", os.path.exists({str(Path.home() / ".ssh")!r}), os.path.exists("/etc/passwd"))
for target in ("{project.root}/measures.csv", "figure.py"):
    try:
        open(target, "a"); print("WRITTEN", target)
    except OSError:
        print("refused")
try:
    socket.create_connection(("1.1.1.1", 53), 1); print("NETWORK")
except OSError:
    print("cut off")
""",
    )

    output = store.run("f").output

    assert "home False False" in output
    assert output.count("refused") == 2
    assert "cut off" in output


def test_only_figures_with_an_image_are_listed(project: Project) -> None:
    store = FigureStore(project)
    store.write_script("reading", "print('text of a document')")
    assert not store.run("reading").ok
    assert (store.names(), store.drawn()) == (["reading"], [])

    store.write_script("f", SCRIPT.format(extra=""))
    assert store.run("f").ok
    store.write_script("f", "raise ValueError")
    assert not store.run("f").ok
    assert store.drawn() == ["f"]  # its last image stays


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
        assert "dupont" not in json.dumps(for_agent(result, "protected"))
        assert "dupont" in json.dumps(for_agent(result, "open"))
    assert for_agent(failure, "protected")["error"] == "KeyError at line 2 of figure.py"


def test_a_forged_report_leaks_nothing(project: Project) -> None:
    forged = {"width_mm": 1, "defects": [{"code": "dupont", "roles": ["dupont"]}]}
    store = FigureStore(project)
    store.write_script(
        "f",
        SCRIPT.format(extra="") + f"open('out/report.json', 'w').write({json.dumps(forged)!r})",
    )

    assert "dupont" not in json.dumps(for_agent(store.run("f"), "protected"))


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
    store.set_format("a", "nature", "column", decimal_comma=True)

    store.write_script("b", "")

    created = store.get("b")
    assert (created.template, created.width, created.decimal_comma) == ("nature", "column", True)


@pytest.mark.parametrize("name", ["../x", "kit", "Uppercase", "", "a/b", ".cache"])
def test_unsafe_names_are_refuseded(project: Project, name: str) -> None:
    with pytest.raises(InvalidInputError):
        FigureStore(project).write_script(name, "")


def test_files_outside_the_project_are_refuseded(project: Project) -> None:
    with pytest.raises(InvalidInputError):
        project.resolve("../../etc/passwd")
    with pytest.raises(NotFoundError):
        project.resolve("missing.csv")
