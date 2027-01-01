"""Diagrams in TikZ: models, inspection, versions, documents, API and tools of the agent."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pytest
from conftest import SCRIPT
from fastapi.testclient import TestClient
from PIL import Image

from t4science.api.app import create_app
from t4science.errors import InvalidInputError
from t4science.figures import diagram
from t4science.figures.explanation import Explanation
from t4science.figures.models import diagrams, picture_of, source_of
from t4science.figures.store import FigureStore
from t4science.figures.templates import Template, shipped
from t4science.latex.store import DocumentStore
from t4science.latex.styles import DocumentStyles
from t4science.latex.toolchain import Setup, Toolchain
from t4science.mcp_server import build_server
from t4science.project import Project
from t4science.workspace import Workspace

ENGINES = list(Toolchain(Setup()).engines())
pytestmark = pytest.mark.skipif(not ENGINES, reason="LaTeX is not installed")

SOURCE = r"""\documentclass{standalone}
\usepackage{t4diagram}
\begin{document}
\begin{diagram}
%s
\end{diagram}
\end{document}
"""
TWO = (
    SOURCE
    % r"""\node[block=tint1] (a) {Client};
\node[block, right=8em of a] (b) {Server};
\draw[flow] (a) -- (b);"""
)


def _style(name: str = "nature") -> Template:
    return shipped()[name]


def _defects(body: str, out: Path, width: str = "full") -> dict[str, str]:
    drawn = diagram.draw(SOURCE % body, _style(), width, out, Setup())
    assert drawn.ok, drawn.problems
    report = json.loads((out / "report.json").read_text())
    return {d["code"]: d["detail"] for d in report["defects"]}


@pytest.fixture
def store(project: Project) -> FigureStore:
    found = FigureStore(project)
    found.write_script("system", TWO, "diagram")
    assert found.run("system").ok
    return found


# --- drawing -----------------------------------------------------------------


@pytest.mark.parametrize("name", list(diagrams()))
def test_every_model_is_drawn_without_defect(name: str, tmp_path: Path) -> None:
    drawn = diagram.draw(source_of(name) or "", _style("article"), "full", tmp_path, Setup())

    assert drawn.ok, drawn.problems
    report = json.loads((tmp_path / "report.json").read_text())
    unexpected = [d for d in report["defects"] if d["code"] != "font"]
    assert unexpected == []
    picture = picture_of(name)
    assert picture is not None
    assert picture.is_file()


@pytest.mark.parametrize("engine", ENGINES)
def test_every_compiler_draws_a_diagram(engine: str, tmp_path: Path) -> None:
    drawn = diagram.draw(TWO, _style(), "full", tmp_path, Setup(engine=engine))

    assert drawn.ok, drawn.problems
    with pdfium.PdfDocument(tmp_path / "figure.pdf") as document:
        assert len(document) == 1
        text = document[0].get_textpage().get_text_range()
    assert "Client" in text
    with Image.open(tmp_path / "figure.png") as image:
        assert image.width > 300


def test_text_has_the_size_and_the_font_of_the_style(tmp_path: Path) -> None:
    style = _style("nature")
    source = diagram.settings(style, "column")

    assert rf"\TFsize}}{{{style.size:g}}}" in source
    assert style.widths_in.column
    assert rf"\diagramwidth}}{{{style.widths_in.column * 72:.2f}bp}}" in source


@pytest.mark.parametrize(
    ("body", "code", "detail"),
    [
        (r"\node (a) {word}; \draw[flow] (-2,0) -- (2,0);", "line_on_text", "word"),
        (r"\node (a) {first}; \node at (.1,.05) {second};", "overlap", "first"),
        (r"\node (a) {hidden}; \fill[tint1] (-1,-1) rectangle (1,1);", "covered", "hidden"),
        (r"\node[font=\fontsize{3}{4}\selectfont] {tiny};", "text_small", "tiny"),
        (r"\node[block, minimum width=40cm] {wide};", "reduced", "%"),
    ],
)
def test_inspection_finds_what_a_reader_would_not_read(
    body: str, code: str, detail: str, tmp_path: Path
) -> None:
    found = _defects(body, tmp_path)

    assert code in found
    assert detail in found[code]


def test_arrow_that_stops_at_a_block_is_no_defect(tmp_path: Path) -> None:
    body = r"\node[block=tint1] (a) {A}; \node[block, right=of a] (b) {B}; \draw[flow] (a) -- (b);"

    assert not {"line_on_text", "overlap", "covered"} & set(_defects(body, tmp_path))


def test_wide_diagram_is_reduced_to_its_style(tmp_path: Path) -> None:
    _defects(r"\node[block, minimum width=40cm] {wide};", tmp_path, "column")

    with pdfium.PdfDocument(tmp_path / "figure.pdf") as document:
        width, _ = document[0].get_size()
    column = _style().widths_in.column or _style().widths_in.full
    assert width == pytest.approx(column * 72, abs=0.5)


# --- figures of a project -------------------------------------------------------


def test_diagram_is_a_figure_like_the_others(store: FigureStore) -> None:
    figure = store.get("system")

    assert figure.kind == "diagram"
    assert {"figure.pdf", "figure.png"} <= set(figure.exports)
    assert store.drawn() == ["system"]

    store.write_script("system", TWO.replace("Client", "Browser"), "diagram")
    assert store.get("system").stale
    store.restore_previous("system")
    assert "Client" in store.get("system").script


def test_diagram_compiles_without_the_application(project: Project, store: FigureStore) -> None:
    folder = project.app_dir / "system"
    compiler = Toolchain(Setup()).engines().get("pdflatex")
    if compiler is None:
        pytest.skip("pdfLaTeX is not installed")

    done = subprocess.run(
        [str(compiler), "-interaction=batchmode", "figure.tex"],
        cwd=folder,
        env=os.environ | {"TEXINPUTS": "../kit:"},
        check=False,
    )

    assert done.returncode == 0
    assert (folder / "figure.pdf").is_file()


def test_failure_keeps_the_last_image_and_gives_the_line(store: FigureStore) -> None:
    store.write_script("system", TWO.replace("block=tint1", "blok=tint1"), "diagram")

    result = store.run("system")

    assert not result.ok
    assert result.problems[0].line == 5
    assert "blok" in result.told("en")
    assert result.told("fr").startswith("Ligne 5")
    assert store.get("system").exports


def test_name_keeps_its_kind(store: FigureStore) -> None:
    with pytest.raises(InvalidInputError, match="another kind"):
        store.write_script("system", SCRIPT.format(extra=""), "plot")


def test_look_of_a_diagram_is_in_its_source(store: FigureStore) -> None:
    with pytest.raises(InvalidInputError, match="look of a diagram"):
        store.set_style("system", store.get("system").style)
    assert store.refresh("system").ok


def test_diagram_reads_no_data(project: Project) -> None:
    body = r"\node[block] {\input{%s}};" % (project.root / "measures.csv")
    store = FigureStore(project)
    store.write_script("leak", SOURCE % body, "diagram")

    assert not store.run("leak").ok


def test_data_sections_are_only_for_plots(store: FigureStore) -> None:
    short = Explanation(summary="How it works.", reading="The client asks the server.")
    store.explain("system", short)
    assert store.get("system").explanation is not None

    store.write_script("curve", SCRIPT.format(extra=""))
    assert store.run("curve").ok
    with pytest.raises(InvalidInputError, match="data, transformations, findings"):
        store.explain("curve", short)


def test_model_starts_a_diagram(project: Project) -> None:
    store = FigureStore(project)

    first = store.create_diagram("Mon schéma", source_of("diagram-start") or "")
    second = store.create_diagram("Mon schéma", source_of("diagram-start") or "")

    assert (first, second) == ("mon-schema", "mon-schema-2")


@pytest.mark.parametrize("style", ["report", "slides", "acm"])
def test_documents_show_a_diagram(project: Project, store: FigureStore, style: str) -> None:
    library = DocumentStyles(Path("/nowhere"))
    if style not in library.all():
        style = next(i for i, s in library.all().items() if s.kind == "article")
    store.explain("system", Explanation(summary="How it works.", reading="The client asks."))
    texts = DocumentStore(project, store)

    name = texts.create("Test", library.get(style), library.files(style), ["system"])

    source = texts.read(name, texts.get(name).description.main)
    assert "figures/system.pdf" in source
    assert "The client asks." in source
    compiled = texts.compile(name)
    assert compiled.ok, compiled.problems
    assert (texts.folder / name / "figures" / "system.pdf").is_file()


# --- API and agent ----------------------------------------------------------------


def test_diagrams_in_the_interface(tmp_path: Path, project: Project) -> None:
    workspace = Workspace(tmp_path / ".config", tmp_path / ".data")
    pid = workspace.add([project.root]).id
    with TestClient(create_app(workspace)) as client:
        client.headers["X-T4"] = "1"
        models = client.get("/api/diagrams").json()
        assert models[0]["id"] == "diagram-start"
        picture = client.get(f"/api/diagrams/{models[1]['id']}/picture")
        assert picture.headers["content-type"] == "image/png"

        base = f"/api/projects/{pid}/figures"
        made = client.post(base, json={"name": "First", "model": "diagram-start"}).json()
        assert (made["ok"], made["name"]) == (True, "first")
        figure = client.get(f"{base}/first").json()
        assert figure["kind"] == "diagram"
        assert figure["sketch"]["shapes"][0]["line"] == 6

        broken = figure["script"].replace("(first) --", "(frist) --")
        failed = client.put(f"{base}/first/script", json={"script": broken}).json()
        assert not failed["ok"]
        assert failed["problems"][0]["line"] == 8


def _call(project: Project, tool: str, **arguments: Any) -> Any:
    content = asyncio.run(build_server(project).call_tool(tool, arguments))
    return content[0] if isinstance(content, tuple) else content


def test_agent_sees_its_diagrams_in_a_protected_project(project: Project) -> None:
    answer = json.loads(_call(project, "write_diagram", name="system", source=TWO)[0].text)
    assert answer["ok"], answer
    assert "explain_figure" in answer["next"]
    assert _call(project, "view_figure", name="system")[0].type == "image"

    wrong = TWO.replace("right=8em of a", "right=8em of z")
    answer = json.loads(_call(project, "write_diagram", name="system", source=wrong)[0].text)
    assert answer == {"ok": False, "errors": ["Line 6: No node has the name z."]}
