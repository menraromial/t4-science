"""LaTeX on machines that do not have the same programs or the same fonts."""

from __future__ import annotations

import asyncio
import hashlib
import io
import shutil
import tarfile
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from test_agent_and_api import HEADERS

from t4science import fonts, machine
from t4science.api.app import create_app
from t4science.downloads import Remote
from t4science.errors import InvalidInputError
from t4science.figures.store import FigureStore
from t4science.latex import synctex, tectonic, toolchain
from t4science.latex.store import DocumentStore
from t4science.latex.tectonic import Tectonic
from t4science.latex.toolchain import Setup, Toolchain
from t4science.project import Project
from t4science.workspace import Workspace

Machine = Callable[..., Path]
PLAIN = "\\documentclass{article}\n\\begin{document}\n%s\n\\end{document}\n"
FONTS = """\\documentclass{article}
\\usepackage{fontspec}
\\setmainfont{Nowhere Serif}[BoldFont={* SemiBold}]
\\setsansfont[Scale=0.9]{Nowhere Sans}
\\newfontfamily\\thin{Nowhere Thin}[Path=fonts/,Extension=.ttf,UprightFont=*-Light]
\\begin{document}
Main \\textbf{bold} \\textsf{sans} {\\thin thin}
\\end{document}
"""
SOURCES = {"main.tex": PLAIN % "x"}


def needs(*names: str) -> pytest.MarkDecorator:
    missing = [n for n in names if shutil.which(n) is None]
    return pytest.mark.skipif(bool(missing), reason=f"{missing} not installed")


@pytest.fixture
def only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Machine:
    """Machine that has these programs and no other."""
    monkeypatch.setattr(toolchain, "PLACES", ())

    fontconfig = {name: shutil.which(name) for name in ("fc-list", "fc-match")}

    def make(*names: str) -> Path:
        folder = tmp_path / "bin"
        folder.mkdir(exist_ok=True)
        for name, path in (fontconfig | {n: shutil.which(n) for n in names}).items():
            if not (folder / name).is_symlink():
                (folder / name).symlink_to(path or "/bin/true")
        monkeypatch.setenv("PATH", str(folder))
        return folder

    bwrap = shutil.which("bwrap") or "bwrap"
    for module in ("latex.compiler", "figures.sandbox"):
        monkeypatch.setattr(f"t4science.{module}.bubblewrap", lambda: bwrap)
    return make


@pytest.fixture
def texts(project: Project) -> DocumentStore:
    return DocumentStore(project, FigureStore(project))


def _bring(texts: DocumentStore, text: str, **files: str) -> str:
    given = [("main.tex", text), *((name.replace("_", "."), t) for name, t in files.items())]
    return texts.bring([(name, content.encode()) for name, content in given], "Mine")


# --- programs ---------------------------------------------------------------------


def test_programs_are_found_outside_the_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for year in ("2024", "2025"):
        program = tmp_path / year / "bin" / "x86_64-linux" / "xelatex"
        program.parent.mkdir(parents=True)
        program.write_text("#!/bin/sh\necho 'XeTeX 3.14 (TeX Live " + year + ")'\n")
        program.chmod(0o755)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(toolchain, "PLACES", ((str(tmp_path), "*/bin/*"),))

    found = Toolchain(Setup()).engines()
    chosen = Toolchain(Setup(folder=str(tmp_path / "2024"))).engines()

    assert list(found) == ["xelatex"]
    assert toolchain.detail(found["xelatex"]) == "TeX Live 2025"
    assert toolchain.detail(chosen["xelatex"]) == "TeX Live 2024"
    assert not Toolchain(Setup(folder="/nowhere")).folder_holds()


def test_the_engine_depends_on_the_machine_and_on_the_choice_of_the_user(only: Machine) -> None:
    modern = {"main.tex": "\\usepackage{fontspec}"}
    named = {"main.tex": "% !TEX program = lualatex\n"}
    only()
    with pytest.raises(InvalidInputError, match="No LaTeX compiler"):
        Toolchain(Setup()).engine_for(SOURCES, "main.tex")
    only("pdflatex")
    with pytest.raises(InvalidInputError, match="LuaLaTeX / XeLaTeX / Tectonic"):
        Toolchain(Setup()).engine_for(modern, "main.tex")
    only("xelatex")

    tools = Toolchain(Setup())
    preferring = Toolchain(Setup(engine="xelatex"))

    assert tools.engine_for(SOURCES, "main.tex").engine == "pdflatex"
    assert tools.engine_for(modern, "main.tex").engine == "xelatex"
    assert tools.engine_for(SOURCES, "main.tex", "xelatex").engine == "xelatex"
    assert preferring.engine_for(SOURCES, "main.tex").engine == "xelatex"
    other = tools.engine_for(named, "main.tex")
    assert (other.engine, other.missing) == ("pdflatex", "LuaLaTeX")


def test_the_command_that_installs_latex_suits_the_system(monkeypatch: pytest.MonkeyPatch) -> None:
    def system(**values: str) -> str:
        monkeypatch.setattr(machine.platform, "freedesktop_os_release", lambda: values)
        return machine.latex_command().split(" install")[0].split(" -S")[0]

    assert system(ID="linuxmint", ID_LIKE="ubuntu debian") == "sudo apt"
    assert system(ID="fedora") == "sudo dnf"
    assert system(ID="manjaro", ID_LIKE="arch") == "sudo pacman"
    assert system(ID="opensuse-leap", ID_LIKE="suse opensuse") == "sudo zypper"
    assert system(ID="nixos") == ""


# --- compilation ------------------------------------------------------------------


@needs("pdflatex", "bibtex")
def test_a_document_is_compiled_without_latexmk(texts: DocumentStore, only: Machine) -> None:
    only("pdflatex", "bibtex")
    body = "\\section{One}\\label{s} See \\ref{s} and \\cite{k}.\\bibliographystyle{plain}"
    name = _bring(
        texts,
        PLAIN % f"\\tableofcontents{body}\\bibliography{{refs}}",
        refs_bib="@misc{k, author={Ada Lovelace}, title={Notes}}",
    )

    result = texts.compile(name)

    assert (result.ok, result.problems, result.engine) == (True, [], "pdflatex")


@pytest.mark.parametrize(
    "engine", [pytest.param(e, marks=needs(e)) for e in ("xelatex", "lualatex")]
)
def test_absent_fonts_are_replaced(texts: DocumentStore, engine: str) -> None:
    name = _bring(texts, f"% !TEX program = {engine}\n{FONTS}")

    result = texts.compile(name)

    told = [(p.code, p.values.get("name")) for p in result.problem_list()]
    assert result.ok, result.problems
    assert ("font", "Nowhere Serif") in told
    assert ("font", "Nowhere Sans") in told
    assert ("font", "Nowhere Thin") in told
    assert ("face", "Nowhere Serif SemiBold") in told


def test_a_known_font_gives_its_equivalent(monkeypatch: pytest.MonkeyPatch) -> None:
    def match(name: str) -> str:
        return "Arimo" if name == "Arial" else "Default"

    monkeypatch.setattr(fonts, "like", match)

    assert (fonts.equivalent("Arial"), fonts.equivalent("Nowhere")) == ("Arimo", "")


def test_boxes_of_a_page_lead_to_their_source(tmp_path: Path) -> None:
    produced = tmp_path / "main.synctex.gz"
    produced.write_bytes(b"not a gzip file")

    assert synctex.place_of(produced, "/document", "main.tex", 1) is None
    assert synctex.source_of(tmp_path / "absent", "/document", 1, 0, 0) is None


# --- Tectonic ---------------------------------------------------------------------


def test_tectonic_is_downloaded_then_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, only: Machine
) -> None:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        program = b"#!/bin/sh\necho 'tectonic 0.17.0'\n"
        entry = tarfile.TarInfo("tectonic")
        entry.size = len(program)
        bundle.addfile(entry, io.BytesIO(program))
    sent = buffer.getvalue()
    build = Remote("http://x/t.tar.gz", len(sent), hashlib.sha256(sent).hexdigest())
    monkeypatch.setattr(tectonic.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(tectonic, "BUILDS", {"x86_64": build})
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    own = Tectonic(
        tmp_path / "own", httpx.MockTransport(lambda _: httpx.Response(200, content=sent))
    )

    async def scenario() -> None:
        own.download()
        while own.state()["download"]:  # type: ignore[index]
            await asyncio.sleep(0.01)

    asyncio.run(scenario())
    only()
    tools = Toolchain(Setup(own=str(own.path)))

    assert tools.engine_for(SOURCES, "main.tex").engine == "tectonic"
    assert toolchain.detail(tools.engines()["tectonic"]) == "0.17.0"
    own.delete()
    assert not tools.engines()


# --- settings ---------------------------------------------------------------------


def test_the_settings_choose_the_compiler(tmp_path: Path, only: Machine) -> None:
    only("pdflatex", "xelatex")
    workspace = Workspace(tmp_path / ".config", tmp_path / ".data")
    with TestClient(create_app(workspace), headers=HEADERS) as client:
        state = client.get("/api/latex").json()
        latex = {"by": "agent", "engine": "xelatex", "folder": "/nowhere"}
        saved = client.put("/api/settings", json={"latex": latex})
        after = client.get("/api/latex").json()

    assert [e["id"] for e in state["engines"]] == ["pdflatex", "xelatex"]
    assert state["folder_holds"]
    assert saved.status_code == 200, saved.text
    assert workspace.latex() == Setup("xelatex", "/nowhere")
    assert not after["folder_holds"]
