"""Documents of a project: figures, compilation, sources, API and tools of the agent."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import shutil
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import SCRIPT
from fastapi.testclient import TestClient
from PIL import Image

from t4science.agents.gate import Gate
from t4science.api.app import create_app
from t4science.data import documents as pages
from t4science.errors import BusyError, InvalidInputError, NotFoundError, T4Error
from t4science.figures.explanation import Explanation
from t4science.figures.store import FigureStore
from t4science.latex import compiler
from t4science.latex.log import Problem
from t4science.latex.store import Compiled, DocumentStore
from t4science.latex.styles import DocumentStyle, DocumentStyles, shipped
from t4science.latex.toolchain import Setup, Toolchain
from t4science.mcp_server import build_server
from t4science.project import Project
from t4science.workspace import Workspace

needs_tex = pytest.mark.skipif(not Toolchain(Setup()).engines(), reason="LaTeX is not installed")
LIBRARY = DocumentStyles(Path("/nowhere"))
PLAIN = "\\documentclass{article}\n\\usepackage{graphicx}\n\\begin{document}\n%s\n\\end{document}\n"
RESULT = 't4.result("best", 2.5, "W")'


@pytest.fixture
def figures(project: Project) -> FigureStore:
    """The project has the figure `power`, explained."""
    store = FigureStore(project)
    store.write_script("power", SCRIPT.format(extra=RESULT))
    assert store.run("power").ok
    explanation = Explanation(
        title="Power and performance",
        summary="The best power is [[best]].",
        reading="Power in W.",
        data="Two rows.",
        transformations="None.",
        findings="It grows.",
    )
    store.explain("power", explanation)
    return store


@pytest.fixture
def texts(project: Project, figures: FigureStore) -> DocumentStore:
    return DocumentStore(project, figures)


def _create(texts: DocumentStore, style: str = "report", *shown: str) -> str:
    return texts.create("My report", LIBRARY.get(style), LIBRARY.files(style), shown, author="Ada")


def _bring(texts: DocumentStore, body: str) -> str:
    return texts.bring([("main.tex", (PLAIN % body).encode())], "Mine")


def _text(texts: DocumentStore, name: str) -> str:
    return "".join(pages.pdf_pages(texts.pdf(name)))


# --- sources ----------------------------------------------------------------------


def test_sources_are_saved_with_their_versions(texts: DocumentStore) -> None:
    name = _create(texts, "report", "power")
    document = texts.get(name)
    assert (name, document.figures, document.description.by_tools) == ("my-report", ["power"], True)

    text = texts.read(name, "main.tex")
    mark = texts.write(name, "main.tex", text + "% mine\n", by="user")

    assert not texts.get(name).description.by_tools
    with pytest.raises(BusyError):
        texts.write(name, "main.tex", "other", by="user", known="0" * 12)
    texts.write(name, "main.tex", "last", by="user", known=mark)
    (version,) = texts.versions(name)
    assert texts.restore(name, version["id"]) == "main.tex"
    assert texts.read(name, "main.tex") == text
    with pytest.raises(NotFoundError):
        texts.restore(name, "../../result")


def test_a_passage_is_replaced_only_once(texts: DocumentStore) -> None:
    name = _bring(texts, "one two two")

    texts.replace(name, "main.tex", "one", "three")

    assert "three two two" in texts.read(name, "main.tex")
    for passage in ("two", "four", ""):
        with pytest.raises(InvalidInputError, match="exactly once"):
            texts.replace(name, "main.tex", passage, "x")


def test_an_archive_becomes_a_document(texts: DocumentStore) -> None:
    buffer = io.BytesIO()
    source = "\\documentclass{beamer}\n\\title{My  talk}\n\\begin{document}\n\\end{document}"
    with zipfile.ZipFile(buffer, "w") as bundle:
        bundle.writestr("talk/main.tex", source)
        bundle.writestr("talk/logo.png", b"png")
        bundle.writestr("talk/main.aux", "left out")
        bundle.writestr("talk/../../outside.tex", "left out")

    name = texts.bring([("talk.zip", buffer.getvalue())])

    document = texts.get(name)
    assert (name, document.description.kind) == ("my-talk", "slides")
    assert [file for file, _ in document.files] == ["logo.png", "main.tex"]
    with zipfile.ZipFile(io.BytesIO(texts.archive(name))) as bundle:
        assert sorted(bundle.namelist()) == ["logo.png", "main.tex"]
    with pytest.raises(InvalidInputError, match="documentclass"):
        texts.bring([("a.tex", b"text")])
    with pytest.raises(InvalidInputError, match="cannot be read"):
        texts.bring([("a.zip", b"text")])


def test_files_outside_the_document_are_out_of_reach(
    texts: DocumentStore, project: Project
) -> None:
    name = _bring(texts, "x")
    (texts.folder / name / "link.tex").symlink_to(project.root / "measures.csv")

    for file in ("../../figures.tex", "link.tex", "measures.csv"):
        with pytest.raises(T4Error):
            texts.read(name, file)
    with pytest.raises(NotFoundError):
        texts.get("../x")


def _drawn(format_: str, colour: str = "navy", **options: Any) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (60, 30), colour).save(buffer, format_, **options)
    return buffer.getvalue()


EPS = (
    b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 200 100\n0 0.6 0 setrgbcolor 0 0 200 100 rectfill"
    b"\n1 setgray /Helvetica findfont 30 scalefont setfont 20 40 moveto (Drawing) show showpage\n"
)


def test_pictures_receive_a_name_that_latex_accepts(texts: DocumentStore) -> None:
    name = _bring(texts, "x")
    photo = _drawn("JPEG")

    first = texts.add_pictures(name, [("Schéma n° 2 (v1.3).jpeg", photo), ("image.png", photo)])
    again = texts.add_pictures(name, [("image.png", photo), ("image.png", _drawn("PNG", "red"))])

    assert first == ["images/Schema-n-2-v1-3.jpg", "images/image.jpg"]  # a JPEG, whatever its name
    assert again == ["images/image.jpg", "images/image.png"]
    other = texts.add_pictures(name, [("image.png", _drawn("PNG", "green"))])
    assert other == ["images/image-2.png"]  # nothing is replaced
    assert set(texts.pictures(name)) == {*first, *again, *other}
    for content in (b"<svg></svg>", b"", b"text"):
        with pytest.raises(InvalidInputError, match="Export it as PDF"):
            texts.add_pictures(name, [("logo.svg", content)])


def test_pictures_are_turned_and_converted_for_latex(texts: DocumentStore) -> None:
    name = _bring(texts, "x")
    exif = Image.Exif()
    exif[0x0112] = 6  # taken with the camera on its side
    given = [("photo.jpg", _drawn("JPEG", exif=exif)), ("page.webp", _drawn("WEBP"))]

    photo, page = texts.add_pictures(name, given)

    with Image.open(texts.file(name, photo)) as image:
        assert (image.format, image.size) == ("JPEG", (30, 60))
    with Image.open(texts.file(name, page)) as image:
        assert (page, image.format, image.size) == ("images/page.png", "PNG", (60, 30))
    assert texts.thumbnail(name, photo, 100).startswith(b"\x89PNG")


# --- compilation ------------------------------------------------------------------


@needs_tex
def test_a_report_shows_the_figures_and_follows_them(
    texts: DocumentStore, figures: FigureStore
) -> None:
    name = _create(texts, "report-colour", "power")

    result = texts.compile(name)

    assert (result.ok, result.problems) == (True, [])
    assert "best power is 2.5 W" in _text(texts, name)
    drawn = texts.file(name, "figures/power.pdf")
    width = pages.pdf_sizes(drawn)[0][0] * 25.4 / 72
    assert result.text_mm is not None
    assert width == pytest.approx(result.text_mm, abs=0.6)
    assert texts.compile(name) == result  # nothing has changed

    figures.write_script("power", SCRIPT.format(extra=RESULT.replace("2.5", "3.5")))
    assert figures.run("power").ok

    assert texts.compile(name).ok
    assert "best power is 3.5 W" in _text(texts, name)


@needs_tex
def test_problems_are_told_with_their_line_and_the_pdf_remains(texts: DocumentStore) -> None:
    name = _bring(texts, "Hello.")
    first = texts.compile(name)
    body = (
        "Hello \\unknowncommand.\n\\figvalue{power}{none}\n\\includegraphics{figures/absent.pdf}\n"
    )
    source = PLAIN % f"\\input{{figures/values}}\n{body}"

    texts.write(name, "main.tex", source, by="user")
    result = texts.compile(name)

    assert (first.ok, result.ok) == (True, False)
    found = {(p.code, p.line) for p in result.problem_list()}
    assert {("command", 5), ("value", 6), ("figure", 7)} <= found
    assert result.pages


@needs_tex
def test_a_place_of_the_pdf_leads_to_its_source_and_back(texts: DocumentStore) -> None:
    name = _bring(texts, "First.\n\nSecond paragraph.")
    assert texts.compile(name).ok

    place = texts.place_of(name, "main.tex", 6)

    assert place is not None
    assert place.page == 1
    x, y = place.x + 30, place.y + place.height / 2
    assert texts.source_at(name, 1, x, y) == ("main.tex", 6)


@needs_tex
def test_a_document_reads_neither_the_data_nor_the_machine(
    texts: DocumentStore, project: Project
) -> None:
    for path in (project.root / "measures.csv", "/etc/hostname", "/etc/passwd"):
        name = _bring(texts, f"\\IfFileExists{{{path}}}{{SEEN}}{{NOTHING}}")
        texts.compile(name)
        assert "NOTHING" in _text(texts, name)
    name = _bring(texts, "\\immediate\\write18{touch written.tex}x")
    texts.compile(name)
    assert not list(texts.folder.rglob("written.tex"))


def _unexpected(result: Compiled) -> list[Problem]:
    """What went wrong, except a font that this machine lacks: another one replaces it."""
    return [p for p in result.problem_list() if p.code != "font"]


@needs_tex
@pytest.mark.parametrize("style", list(shipped()))
def test_every_style_compiles_without_a_problem(texts: DocumentStore, style: str) -> None:
    source = LIBRARY.files(style)["main.tex"].decode()
    name = _create(texts, style, "power")

    result = texts.compile(name)

    missing = [p for p in result.problem_list() if p.code == "package"]
    if missing:
        pytest.skip(f"{missing[0].values['name']} is not installed")
    assert (result.ok, _unexpected(result)) == (True, []), source


@needs_tex
@pytest.mark.parametrize("style", ["talk", "course"])
def test_slides_have_room_for_the_logos_of_the_user(texts: DocumentStore, style: str) -> None:
    name = _create(texts, style)
    without = texts.compile(name)
    assert (without.ok, _unexpected(without)) == (True, [])
    for absent in ("Logo", "()"):  # the room is shown in the picture of the style only
        assert absent not in _text(texts, name)
    first_page = pages.pdf_page(texts.pdf(name), 1, 300)

    logo = io.BytesIO()
    Image.new("RGB", (200, 80), "navy").save(logo, "PNG")
    texts.add(name, [("lab.png", logo.getvalue())])
    source = texts.read(name, "main.tex")
    start = "\\begin{document}"
    texts.write(
        name, "main.tex", source.replace(start, f"\\logos{{\\logo{{lab.png}}}}\n{start}"), by="user"
    )

    result = texts.compile(name)
    assert (result.ok, _unexpected(result)) == (True, [])
    assert pages.pdf_page(texts.pdf(name), 1, 300) != first_page


@needs_tex
@pytest.mark.skipif(shutil.which("gs") is None, reason="Ghostscript is not installed")
@pytest.mark.parametrize("engine", list(Toolchain(Setup()).engines()))
def test_eps_files_are_shown(texts: DocumentStore, engine: str) -> None:
    source = PLAIN % "\\includegraphics{old/my drawing.eps}"
    name = texts.bring([("main.tex", source.encode()), ("old/my drawing.eps", EPS)], "Mine")
    texts.change(name, {"engine": engine})

    result = texts.compile(name)

    assert (result.ok, result.problems) == (True, [])
    assert "Drawing" in _text(texts, name)
    assert texts.thumbnail(name, "old/my drawing.eps", 100).startswith(b"\x89PNG")
    assert [file for file, _ in texts.get(name).files] == ["main.tex", "old/my drawing.eps"]


@needs_tex
def test_without_ghostscript_the_problem_is_told(
    texts: DocumentStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    find = Toolchain.find
    monkeypatch.setattr(Toolchain, "find", lambda s, n: None if n == "gs" else find(s, n))
    source = PLAIN % "\\includegraphics{drawing.eps}"
    name = texts.bring([("main.tex", source.encode()), ("drawing.eps", EPS)], "Mine")

    found = [p for p in texts.compile(name).problem_list() if p.code == "eps"]

    assert [(p.line, p.values) for p in found] == [(4, {"name": "drawing.eps"})]
    with pytest.raises(NotFoundError):
        texts.thumbnail(name, "drawing.eps", 100)


@needs_tex
def test_a_source_fixed_during_a_compilation_has_no_error(
    texts: DocumentStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = _bring(texts, "\\unknowncommand")
    compile_document = compiler.compile_document
    rounds = []

    def slow(*given: Any) -> Any:
        outcome = compile_document(*given)
        rounds.append(outcome)
        if len(rounds) == 1:
            texts.write(name, "main.tex", PLAIN % "Second text.", by="user")
        return outcome

    monkeypatch.setattr(compiler, "compile_document", slow)

    assert texts.compile(name).ok
    assert "Second text." in _text(texts, name)
    assert texts.compile(name).ok
    assert len(rounds) == 2


# --- API --------------------------------------------------------------------------


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    return Workspace(tmp_path / ".config", tmp_path / ".data")


@pytest.fixture
def client(workspace: Workspace) -> TestClient:
    return TestClient(create_app(workspace), headers={"X-T4": "1"})


def _given(name: str, content: bytes) -> dict[str, str]:
    return {"name": name, "data": base64.b64encode(content).decode()}


def test_pictures_through_the_api(client: TestClient, project: Project) -> None:
    pid = client.post("/api/projects", json={"folders": [str(project.root)], "name": ""}).json()
    base = f"/api/projects/{pid['id']}/documents"
    source = (PLAIN % "x").encode()
    made = client.post(f"{base}/files", json={"title": "A", "files": [_given("a.tex", source)]})
    home = f"{base}/{made.json()['name']}"

    added = client.post(f"{home}/pictures", json={"files": [_given("a b.png", _drawn("PNG"))]})

    assert added.json() == ["images/a-b.png"]
    assert client.get(home).json()["pictures"] == [{"name": "images/a-b.png", "pages": 1}]
    shown = client.get(f"{home}/pictures/images/a-b.png")
    assert shown.headers["content-type"] == "image/png"
    assert client.get(f"{home}/pictures/../../x.png").status_code == 404
    assert client.delete(f"{home}/files/images/a-b.png").status_code == 204
    assert client.get(home).json()["pictures"] == []


@needs_tex
def test_document_through_the_api(
    client: TestClient, figures: FigureStore, project: Project
) -> None:
    pid = client.post("/api/projects", json={"folders": [str(project.root)], "name": ""}).json()
    base = f"/api/projects/{pid['id']}/documents"
    body = {"title": "Été 2026", "style": "slides", "figures": ["power"], "language": "fr"}

    made = client.post(base, json=body)
    assert made.status_code == 201
    shown = made.json()
    assert (shown["name"], shown["kind"], shown["compiled"]) == ("ete-2026", "slides", None)
    here = f"{base}/{shown['name']}"

    shown = client.post(f"{here}/compile").json()
    assert shown["compiled"]["ok"]
    assert shown["compiled"]["problems"] == []
    assert client.get(base).json()["documents"] == [shown]
    image = Image.open(io.BytesIO(client.get(f"{here}/pages/2?width=300").content))
    assert abs(image.width - 300) <= 1
    assert client.get(f"{here}/pages/99").status_code == 422
    assert client.get(f"{here}/pdf").content.startswith(b"%PDF")
    assert client.get(f"{here}/zip").content.startswith(b"PK")

    passage = client.get(f"{here}/passage/power").json()["text"]
    assert passage.startswith("\\begin{frame}{Power and performance}")
    source = client.get(f"{here}/files/main.tex").json()
    saved = {"text": source["text"] + "%\n", "known": source["mark"]}
    assert client.put(f"{here}/files/main.tex", json=saved).status_code == 200
    assert client.put(f"{here}/files/main.tex", json=saved | {"text": "x"}).status_code == 409
    assert client.post(f"{here}/files", json={"files": [_given("logo.png", b"x")]}).json() == [
        "logo.png"
    ]
    assert client.delete(f"{here}/files/logo.png").status_code == 204
    assert client.delete(f"{here}/files/main.tex").status_code == 422
    place = client.get(f"{here}/place", params={"file": "main.tex", "line": 1})
    assert place.status_code == 200
    changed = client.put(here, json={"title": "Autre", "engine": "lualatex"}).json()
    assert (changed["title"], changed["engine"], changed["language"]) == ("Autre", "lualatex", "fr")
    assert client.put(here, json={"figure_style": "none"}).status_code == 404
    assert client.delete(here).status_code == 204
    assert client.get(here).status_code == 404


@needs_tex
def test_a_style_of_the_user_is_tried_when_it_is_added(client: TestClient) -> None:
    good = (PLAIN % "Hello").encode()
    draft: dict[str, Any] = {"name": "Mine", "kind": "report", "files": [_given("a.tex", good)]}

    added = client.post("/api/document-styles", json=draft).json()

    assert (added["id"], added["own"], added["problems"]) == ("my-mine", True, [])
    assert client.get(f"/api/document-styles/{added['id']}/preview").content[1:4] == b"PNG"
    bad = good.replace(b"\\begin", b"\\badcommand\n\\begin")
    other = client.post(
        "/api/document-styles", json=draft | {"name": "Bad", "files": [_given("a.tex", bad)]}
    ).json()
    assert r"\badcommand" in other["problems"][0]["text"]
    names = [s["id"] for s in client.get("/api/document-styles").json()]
    assert names[:2] == ["my-bad", "my-mine"]
    assert client.delete("/api/document-styles/my-bad").status_code == 204
    assert client.delete("/api/document-styles/report").status_code == 404


def test_the_style_of_a_document_stays_in_the_project(
    project: Project, texts: DocumentStore
) -> None:
    """A figure style is removed from the project when nothing uses it any more."""
    name = _create(texts, "acm")
    used = texts.get(name).description.figure_style

    assert used in project.templates()
    texts.change(name, {"figure_style": ""})
    assert texts.get(name).description.figure_style == ""


# --- tools ------------------------------------------------------------------------

Answer = Callable[[str, str, dict[str, Any]], str]


class Asked:
    """Gate of a simulated conversation, which notes the requests."""

    def __init__(self, library: Path, *, allow: bool = True) -> None:
        self.library = library
        self.allow = allow
        self.engine = ""  # chosen in the settings
        self.requests: list[tuple[str, str]] = []

    def ask(self, kind: str, target: str, **_: Any) -> str:
        if kind == "latex":
            return json.dumps({"engine": self.engine, "folder": "", "own": ""})
        if kind == "library":
            return str(self.library)
        self.requests.append((kind, target))
        if not self.allow:
            raise InvalidInputError("The user refused.")
        return "my-style"


def _tool(project: Project, gate: Any, tool: str, **arguments: Any) -> Any:
    result: Any = asyncio.run(build_server(project, gate).call_tool(tool, arguments))
    blocks = result[0] if isinstance(result, tuple) else result
    return json.loads(blocks[0].text) if blocks[0].type == "text" else blocks[0]


@needs_tex
def test_the_agent_writes_a_report(project: Project, figures: FigureStore, tmp_path: Path) -> None:
    gate = Asked(tmp_path / "config")
    own = DocumentStyles(gate.library).save(
        DocumentStyle(name="Lab", notes="Short titles."), {"main.tex": (PLAIN % "").encode()}
    )

    listed = _tool(project, gate, "list_documents")
    made = _tool(
        project,
        gate,
        "create_document",
        document="results",
        title="T",
        style=own,
        figures=["power"],
    )
    broken = _tool(
        project,
        gate,
        "edit_source",
        document="results",
        file="main.tex",
        old="It grows.",
        new="\\x",
    )
    read = _tool(project, gate, "read_source", document="results")

    assert listed["styles"][own]["notes"] == "Short titles."
    assert (made["compiled"], made["instructions_of_the_style"]) == (True, "Short titles.")
    line = read["text"].splitlines().index("\\x") + 1
    assert broken["errors"][0].startswith(f"main.tex, line {line}: Unknown command \\x.")
    assert gate.requests == []  # only tools have written it
    with pytest.raises(Exception, match="already a document"):
        _tool(project, gate, "create_document", document="results", title="T", style=own)


@needs_tex
def test_a_protected_project_shows_its_pages_only_if_the_user_agrees(
    project: Project, figures: FigureStore, tmp_path: Path
) -> None:
    texts = DocumentStore(project, figures)
    name = _bring(texts, "Written by the user.")
    place = ("document", f"t4-figures/documents/{name}")

    refused = Asked(tmp_path / "config", allow=False)
    for tool in ("read_source", "view_document"):
        with pytest.raises(Exception, match="refused"):
            _tool(project, refused, tool, document=name)
    allowed = Asked(tmp_path / "config")
    assert _tool(project, allowed, "view_document", document=name).type == "image"
    assert refused.requests == [place, place]
    assert allowed.requests == [place]

    project.set_preferences(mode="open")
    opened = Asked(tmp_path / "config", allow=False)
    assert "Written by the user." in _tool(project, opened, "read_source", document=name)["text"]


def test_the_agent_adds_a_picture(
    project: Project, figures: FigureStore, tmp_path_factory: pytest.TempPathFactory
) -> None:
    tmp_path = tmp_path_factory.mktemp("elsewhere")
    texts = DocumentStore(project, figures)
    name = texts.create("T", LIBRARY.get("talk"), LIBRARY.files("talk"))
    (project.root / "Lab logo.png").write_bytes(_drawn("PNG"))
    outside = tmp_path / "plan.pdf"
    outside.write_bytes(_drawn("PDF", append_images=[Image.new("RGB", (60, 30))], save_all=True))
    gate = Asked(tmp_path / "config")

    logo = _tool(project, gate, "add_picture", document=name, file="Lab logo.png")
    plan = _tool(project, gate, "add_picture", document=name, file=str(outside))

    assert logo == {"ok": True, "file": "images/Lab-logo.png", "pages": 1}
    assert plan == {"ok": True, "file": "images/plan.pdf", "pages": 2}
    assert [target for _, target in gate.requests] == [str(outside)]  # only for the one outside
    assert texts.get(name).description.by_tools  # its text can still be read without asking
    with pytest.raises(Exception, match="Export it as PDF"):
        _tool(project, gate, "add_picture", document=name, file="measures.csv")


@needs_tex
def test_the_agent_uses_the_compilers_of_the_settings(
    project: Project, figures: FigureStore, tmp_path: Path
) -> None:
    texts = DocumentStore(project, figures)
    name = _bring(texts, "One page.")
    gate = Asked(tmp_path / "config")
    gate.engine = next(iter(Toolchain(Setup()).engines()))

    listed = _tool(project, gate, "list_documents")
    done = _tool(project, gate, "compile_document", document=name, compiler=gate.engine)

    assert gate.engine in listed["compilers"]
    assert (done["compiled"], texts.get(name).description.engine) == (True, gate.engine)


def test_the_look_of_a_document_becomes_a_style_through_the_application(
    workspace: Workspace, project: Project, figures: FigureStore, tmp_path: Path
) -> None:
    pid = workspace.add([project.root], "").id
    texts = workspace.session(pid).documents
    name = _bring(texts, "Private text")

    made = workspace._perform(pid, "document-style", "My look", {"document": name, "notes": "N"})
    again = workspace._perform(pid, "document-style", "My look", {"document": name})

    assert made == again == "my-my-look"
    assert b"Private text" not in workspace.document_styles.files(made)["main.tex"]
    assert workspace._perform(pid, "library", "", {}) == str(tmp_path / ".config")


def test_outside_a_conversation_only_the_styles_of_the_application_are_known(
    project: Project, figures: FigureStore
) -> None:
    listed = _tool(project, Gate(""), "list_documents")

    assert set(listed["styles"]) == set(shipped())
