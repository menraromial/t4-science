"""Figure styles made by the user."""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from conftest import SCRIPT
from fastapi.testclient import TestClient
from test_access import ToolAgent, _requests, _talk, _tool

from t4science import fonts
from t4science.agents.gate import Gate
from t4science.agents.prompt import framed
from t4science.api.app import create_app
from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.store import FigureStore
from t4science.figures.templates import Template, drawing_mark, shipped
from t4science.mcp_server import StyleSettings
from t4science.project import Project
from t4science.styles import StyleLibrary
from t4science.workspace import Workspace, project_id

HEADERS = {"X-T4": "1"}
LAB = {
    "name": "Our lab",
    "widths_in": {"full": 4.0},
    "size": 11,
    "look": {
        "colors": ["#112233", "#AA5500"],
        "ink": "#202020",
        "line_width": 2.5,
        "frame": "closed",
        "grid": "y",
        "ticks": "in",
        "background": "#f4f4f4",
        "legend_frame": True,
    },
    "notes": "One message per figure, large labels.",
}


@pytest.fixture
def workspace(tmp_path_factory: pytest.TempPathFactory) -> Workspace:
    folder = tmp_path_factory.mktemp("config")
    return Workspace(folder, folder)


def _lab(**changes: Any) -> Template:
    return Template.model_validate(LAB | changes)


# --- library ----------------------------------------------------------------------


def test_styles_are_kept_changed_and_removed(tmp_path: Path) -> None:
    library = StyleLibrary(tmp_path)
    identifier = library.save("", _lab())
    library.save(identifier, _lab(name="  Our   new lab "))

    found = StyleLibrary(tmp_path).own()

    assert identifier == "my-our-lab"
    assert {i: t.name for i, t in found.items()} == {identifier: "Our new lab"}
    assert found[identifier].look.colors == ["#112233", "#aa5500"]
    with pytest.raises(InvalidInputError, match="Another style"):
        library.save("", _lab(name="nature"))
    with pytest.raises(NotFoundError):
        library.save("nature", _lab())
    library.remove(identifier)
    assert StyleLibrary(tmp_path).own() == {}


def test_a_style_has_sensible_values(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="pattern"):
        _lab(look={"colors": ["red"]})
    with pytest.raises(ValueError, match="larger"):
        _lab(text_pt=[9, 5])
    with pytest.raises(InvalidInputError, match="font"):
        StyleLibrary(tmp_path).save("", _lab(look={"font": "No Such Font"}))


# --- drawing ----------------------------------------------------------------------


def test_a_figure_is_drawn_with_the_style(project: Project) -> None:
    project.set_templates({"my-lab": _lab(look=LAB["look"] | {"font": "Liberation Serif"})})
    store = FigureStore(project)
    check = """
import paperfig as fp
import matplotlib as mpl
rc = mpl.rcParams
t4.result("width", ax.lines[0].get_linewidth())
t4.result("top", ax.spines["top"].get_visible())
t4.result("size", ax.xaxis.label.get_fontsize())
t4.result("serif", fp.plt.rcParams["font.sans-serif"][0] == "Liberation Serif")
t4.result("color", mpl.colors.to_hex(ax.lines[0].get_color()) == "#112233")
t4.result("palette", fp.SERIES[:3] == ["#112233", "#aa5500", "#112233"])
t4.result("trio", fp.TRIO[1] == "#aa5500")
t4.result("grid", ax.yaxis.get_gridlines()[0].get_visible())
t4.result("frame", ax.get_legend().get_frame_on())
"""
    store.write_script("f", SCRIPT.format(extra=check))
    store.set_format("f", "my-lab", "full", decimal_comma=False)

    result = store.run("f")

    assert result.ok, result.output
    assert {r.key: r.value for r in result.results} == {
        "width": 2.5,
        "size": 11,
        **dict.fromkeys(("top", "serif", "color", "palette", "trio", "grid", "frame"), 1),
    }
    assert result.report is not None
    assert result.report.width_mm == 101.6
    with pytest.raises(InvalidInputError, match="width"):
        store.set_format("f", "my-lab", "column", decimal_comma=False)


def test_a_figure_says_that_its_style_has_changed(project: Project) -> None:
    project.set_templates({"my-lab": _lab()})
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=""))
    store.set_format("f", "my-lab", "full", decimal_comma=False)
    store.run("f")
    assert not store.get("f").template_changed

    project.set_templates({"my-lab": _lab(name="Renamed", notes="Other words.")})
    figure = store.get("f")
    assert (figure.template_name, figure.template_changed) == ("Renamed", False)

    project.set_templates({"my-lab": _lab(size=9)})
    assert store.get("f").template_changed
    store.run("f")
    assert not store.get("f").template_changed


def test_a_deleted_style_stays_where_it_is_used(project: Project) -> None:
    project.set_templates({"my-lab": _lab(), "my-other": _lab(name="Other")})
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=""))
    store.set_format("f", "my-lab", "full", decimal_comma=False)

    left = Project.open(project.root).templates()

    assert set(left) == {*shipped(), "my-lab"}
    assert left["my-lab"].size == 11
    assert left["my-lab"].notes == ""  # words of a folder that someone else may have written
    (project.app_dir / "kit" / "templates.json").unlink()
    Project.open(project.root)
    result = store.run("f")
    assert result.ok, result.output
    assert result.report is not None
    assert result.report.width_mm == 170.0


def test_the_first_figure_follows_no_publication(project: Project) -> None:
    store = FigureStore(project)
    store.write_script("f", "")
    assert store.get("f").template == "article"
    assert shipped()["article"].text_pt is None


# --- agent ------------------------------------------------------------------------


def test_the_notes_go_with_the_request() -> None:
    told = framed("draw", style=_lab())
    assert "[Figure style in use: Our lab]\nOne message per figure, large labels.\n[End]" in told
    assert framed("draw", style=shipped()["acm"]) == "draw"


def test_an_agent_writes_a_style_with_the_user(project: Project, workspace: Workspace) -> None:
    pid = workspace.add([project.root]).id
    conversations = workspace.session(pid).conversations
    settings = {"full_width_mm": 120, "colors": ["#0072B2"], "smallest_text_pt": 7}

    def act(gate: Gate) -> str:
        first = _tool(
            project,
            gate,
            "save_style",
            name="Mine",
            settings=settings,
            notes="Calm.",
            start_from="nature",
        )
        again = _tool(
            project,
            gate,
            "save_style",
            name="mine",
            settings={"line_width": 2},
            reset=["smallest_text_pt", "largest_text_pt"],
        )
        return json.dumps([first, again])

    agent = ToolAgent(act)

    async def scenario() -> list[dict[str, Any]]:
        conversation = conversations.create()
        conversation._connect = lambda _: agent
        conversation.send("a style please", "a style please", _choice())
        while not conversation.summary()["waiting"]:
            await asyncio.sleep(0.01)
        conversation.decide(1, allow=True)
        while conversation.running:
            await asyncio.sleep(0.01)
        return (await anext(conversation.updates()) or {})["items"]

    items = asyncio.run(scenario())
    first, again = json.loads(items[-1]["text"])

    assert _requests(items) == [("style", "ok")]  # asked once
    assert first["id"] == again["id"] == "my-mine"
    assert (first["smallest_text_pt"], first["largest_text_pt"]) == (7, 7)
    saved = workspace.styles.own()["my-mine"]
    assert saved.widths_in.full == pytest.approx(120 / 25.4, abs=1e-3)
    assert (saved.look.colors, saved.look.line_width) == (["#0072b2"], 2)
    assert (saved.text_pt, saved.notes, saved.style) == (None, "Calm.", "nature")
    assert "my-mine" in _tool(project, Gate(), "list_styles")


def test_a_style_needs_the_user(project: Project) -> None:
    def act(gate: Gate) -> str:
        return str(_tool(project, gate, "save_style", name="Mine"))

    items = _talk(project, ToolAgent(act), "draw", answers=[False])
    assert "refused" in items[-1]["text"]
    assert "my-mine" not in project.templates()


def test_an_agent_changes_the_style_of_a_figure(project: Project) -> None:
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=""))
    answer = _tool(project, Gate(), "use_style", figure="f", style="nature", width="column")
    assert (answer["ok"], answer["width_mm"]) == (True, 89.0)
    assert _tool(project, Gate(), "read_figure", name="f")["style"]["name"] == "Nature"
    assert "does not exist" in _tool(project, Gate(), "use_style", figure="f", style="x")


def _choice() -> Any:
    from t4science.chat import Choice

    return Choice("test")


# --- interface --------------------------------------------------------------------


def test_styles_are_managed_through_the_api(project: Project, workspace: Workspace) -> None:
    pid = workspace.add([project.root]).id
    with TestClient(create_app(workspace), headers=HEADERS) as client:
        created = client.post("/api/styles", json=LAB)
        assert created.status_code == 201, created.text
        identifier = created.json()["id"]
        listed = client.get("/api/state").json()["templates"]
        assert next(iter(listed)) == identifier
        assert listed[identifier]["kind"] == "own"
        revision = client.get("/api/projects").json()[0]["styles"]

        chosen = {"template": identifier, "width": "full"}
        assert client.put(f"/api/projects/{pid}", json=chosen).is_success
        changed = client.put(f"/api/styles/{identifier}", json=LAB | {"size": 12})
        assert changed.is_success
        assert workspace.session(pid).project.templates()[identifier].size == 12
        assert client.get("/api/projects").json()[0]["styles"] > revision

        assert client.put("/api/styles/acm", json=LAB).status_code == 404
        assert client.post("/api/styles", json=LAB | {"size": 900}).status_code == 422
        found = client.get("/api/styles/fonts").json()
        assert set(found["usual"]) <= set(found["all"])
        assert client.delete(f"/api/styles/{identifier}").status_code == 204
        assert identifier not in client.get("/api/state").json()["templates"]
    assert project_id(project.root) == pid


def test_the_kit_and_the_application_mark_styles_alike(project: Project) -> None:
    raw = json.loads((project.app_dir / "kit" / "templates.json").read_text(encoding="utf-8"))
    for identifier, template in project.templates().items():
        assert drawing_mark(raw[identifier]) == template.drawing()


# --- fonts ------------------------------------------------------------------------

TEXTS = """
ax.set_title("Title")
ax.text(200, 2, "note")
"""


def _fonts(store: FigureStore) -> dict[str, str]:
    described = store.preview("f").description
    return {e["role"]: e["font"] for e in described["elements"] if e["kind"] == "text"}


def test_some_texts_have_a_font_of_their_own(project: Project) -> None:
    look = {"font": "Liberation Serif", "fonts": {"title": "DejaVu Sans", "ticks": "DejaVu Sans"}}
    project.set_templates({"my-lab": _lab(look=look)})
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=TEXTS))
    store.set_format("f", "my-lab", "full", decimal_comma=False)
    assert store.run("f").ok
    of_the_style = {
        "title": "DejaVu Sans",
        "x_label": "Liberation Serif",
        "y_label": "Liberation Serif",
        "annotation": "Liberation Serif",
        "legend": "Liberation Serif",
    }
    assert _fonts(store) == of_the_style

    # a font chosen for the whole figure replaces them all, then each text can have its own
    edits = {
        "figure": {"font": "sans", "fonts": {"legend": "DejaVu Sans"}},
        "texts": {"p1.x_label": {"font": "Liberation Serif"}},
    }
    folder = project.app_dir / "f"
    (folder / "style.json").write_text(json.dumps(edits), encoding="utf-8")
    assert store.run("f").ok
    assert _fonts(store) == {
        "title": "Liberation Sans",
        "x_label": "Liberation Serif",
        "y_label": "Liberation Sans",
        "annotation": "Liberation Sans",
        "legend": "DejaVu Sans",
    }


def test_a_missing_font_is_reported(project: Project) -> None:
    store = FigureStore(project)
    script = SCRIPT.replace("t4.style()", 't4.style(font="No Such Font")')
    store.write_script("f", script.format(extra=""))
    result = store.run("f")
    assert result.ok, result.output
    assert result.report is not None
    assert [(d.code, d.detail) for d in result.report.defects] == [("font", "No Such Font")]


def test_a_character_absent_from_a_font_is_drawn_with_another(project: Project) -> None:
    store = FigureStore(project)
    extra = """\
import warnings
ax.set_xlabel("Power \u2605")
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    fig.canvas.draw()
t4.result("absent", sum("Glyph" in str(w.message) for w in caught))
"""
    script = SCRIPT.replace("t4.style()", 't4.style(font="Liberation Serif")')
    for name, source in (("usual", SCRIPT), ("chosen", script)):
        store.write_script(name, source.format(extra=extra))
        result = store.run(name)
        assert result.ok, result.output
        assert [r.value for r in result.results] == [0]


def test_a_personal_font_reaches_the_script(
    project: Project, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    import matplotlib.font_manager

    source = Path(matplotlib.font_manager.findfont("DejaVu Serif"))
    data = tmp_path_factory.mktemp("data")
    file = data / "fonts" / "mine" / "Mine.ttf"
    file.parent.mkdir(parents=True)
    file.write_bytes(source.read_bytes())
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setattr(fonts, "installed", lambda: {"My Own Font": (str(file),)})

    assert fonts.folders() == [str(data / "fonts")]
    store = FigureStore(project)
    script = SCRIPT.replace("t4.style()", 't4.style(font="My Own Font")')
    store.write_script("f", script.format(extra=""))
    result = store.run("f")
    assert result.ok, result.output
    assert result.report is not None
    assert not [d for d in result.report.defects if d.code == "font"]
    assert _fonts(store)["x_label"] == "My Own Font"


def test_fonts_are_listed_by_name(monkeypatch: pytest.MonkeyPatch, project: Project) -> None:
    monkeypatch.setattr(fonts, "installed", lambda: dict.fromkeys(("EB Garamond", "Inter"), ()))
    assert _tool(project, Gate(), "list_fonts", search="garamond") == ["EB Garamond"]
    assert _tool(project, Gate(), "list_fonts") == ["EB Garamond", "Inter"]


def test_fonts_of_signs_are_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    listed = "Inter|/usr/a.otf\nWingdings|/usr/b.ttf\nOld|/usr/c.pfb\n"
    done = subprocess.CompletedProcess(fonts.COMMAND, 0, stdout=listed)
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_options: done)
    fonts._read.cache_clear()
    assert list(fonts.installed()) == ["Inter"]
    fonts._read.cache_clear()


# --- pages a style comes from -----------------------------------------------------


def test_an_agent_notes_the_pages_of_a_style(project: Project, workspace: Workspace) -> None:
    pages = ["https://conference.example/instructions"]
    pid = workspace.add([project.root]).id
    first = {"title": "DejaVu Sans"}
    style = _lab(look={"fonts": first}, sources=pages, read_on="2026-02-03")
    identifier = workspace.save_style("", style)

    kept = workspace.styles.own()[identifier]
    assert (kept.sources, kept.read_on) == (pages, "2026-02-03")
    settings = StyleSettings.model_validate({"fonts": {"legend": "Liberation Serif"}})
    fonts_after = settings.applied(kept, set()).look.fonts
    assert fonts_after is not None
    assert fonts_after.model_dump(exclude_none=True) == first | {"legend": "Liberation Serif"}

    shared = workspace.session(pid).project
    shared.set_preferences(template=identifier)
    assert shared.templates()[identifier].sources == pages
    assert Project.open(project.root).templates()[identifier].sources == []
    assert kept.drawing() == _lab(look={"fonts": first}).drawing()


def test_a_style_serves_in_the_projects_to_come(
    project: Project, workspace: Workspace, tmp_path_factory: pytest.TempPathFactory
) -> None:
    workspace.add([project.root])
    identifier = workspace.save_style("", _lab())
    assert identifier in project.templates()

    config = tmp_path_factory.mktemp("config")
    later = Workspace(config, config)
    kept = later.save_style("", _lab())
    again = Workspace(config, config)  # the application was closed in between
    folder = tmp_path_factory.mktemp("another")
    pid = again.add([folder]).id
    assert again.session(pid).project.templates()[kept].notes == _lab().notes


def test_the_usual_font_is_one_of_the_machine(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {k: v for k, v in fonts.installed().items() if k != fonts.KIT}
    monkeypatch.setattr(fonts, "installed", lambda: files)
    monkeypatch.setattr(fonts, "like", lambda _: "DejaVu Serif")
    store = FigureStore(project)
    used = "ax.figure.get_axes()[0].xaxis.label.get_fontfamily()[0]"
    check = f't4.result("usual", {used} == "DejaVu Serif")'
    store.write_script("power", SCRIPT.format(extra=check))

    assert store.run("power").ok

    assert fonts.kit() == "DejaVu Serif"
    assert store.get("power").results[0].value == 1
    report = store.get("power").report
    assert report is not None
    assert "font" not in [d.code for d in report.defects]
