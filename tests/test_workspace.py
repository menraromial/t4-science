"""Projects with several folders, several conversations, and the list of the sidebar."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_agent_and_api import HEADERS, FakeAgent

from t4science.agents.prompt import framed
from t4science.api.app import create_app
from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.store import FigureStore
from t4science.mcp_server import build_server
from t4science.project import Project, named_folders
from t4science.workspace import Workspace, project_id

SCRIPT = """\
import pandas as pd
import t4fig as t4

t4.style()
d = pd.concat(pd.read_csv(p) for p in [t4.path("here.csv"), *t4.paths("@other/*.csv")])
fig, ax = t4.figure(1, 1, height=2)
ax.plot(d.x, d.y)
t4.result("rows", len(d))
t4.export(fig)
"""


@pytest.fixture
def folders(tmp_path: Path) -> list[Path]:
    """Two data folders side by side."""
    (tmp_path / "main").mkdir()
    (tmp_path / "other" / "deep").mkdir(parents=True)
    (tmp_path / "main" / "here.csv").write_text("x,y\n1,1\n")
    (tmp_path / "other" / "there.csv").write_text("x,y\n2,3\n")
    (tmp_path / "other" / "deep" / "more.csv").write_text("x,y\n4,5\n")
    return [tmp_path / "main", tmp_path / "other"]


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    return Workspace(tmp_path / "config", tmp_path / "data", lambda *_: FakeAgent())


def test_a_figure_reads_two_folders(folders: list[Path]) -> None:
    project = Project.open(folders[0], named_folders(folders[0], folders[1:]))

    assert [f.path for f in project.files()] == [
        "here.csv",
        "@other/there.csv",
        "@other/deep/more.csv",
    ]
    described = asyncio.run(
        build_server(project).call_tool("describe_data", {"file": "@other/there.csv"})
    )
    assert "columns" in str(described)
    store = FigureStore(project)
    store.write_script("f", SCRIPT)
    result = store.run("f")
    assert result.ok, result.output
    assert result.data == ["@other/there.csv", "here.csv"]
    assert result.results[0].value == 2


@pytest.mark.parametrize(
    "name", ["@other/../main/here.csv", "@missing/a.csv", "../other/there.csv"]
)
def test_files_stay_inside_the_folders(folders: list[Path], name: str) -> None:
    project = Project.open(folders[0], {"other": folders[1]})

    with pytest.raises((InvalidInputError, NotFoundError)):
        project.resolve(name)


def test_overlapping_or_personal_folders_are_refused(folders: list[Path]) -> None:
    with pytest.raises(InvalidInputError, match="overlap"):
        named_folders(folders[0], [folders[0].parent])
    with pytest.raises(InvalidInputError, match="overlap"):
        named_folders(folders[0], [folders[1], folders[1] / "deep"])
    with pytest.raises(InvalidInputError, match="home folder"):
        named_folders(folders[0], [Path.home()])


def test_a_found_list_of_folders_is_not_trusted(folders: list[Path]) -> None:
    Project.open(folders[0], {"other": folders[1]})

    assert Project.open(folders[0]).folders() == {}


def test_projects_are_listed_and_keep_their_aliases(
    workspace: Workspace, folders: list[Path], tmp_path: Path
) -> None:
    twin = tmp_path / "elsewhere" / "other"
    twin.mkdir(parents=True)
    entry = workspace.add(folders, "  Energy   study ")
    workspace.change(entry.id, folders=[folders[1], twin])
    workspace.change(entry.id, folders=[twin])
    with pytest.raises(InvalidInputError, match="already has a project: Energy study"):
        workspace.add(folders)

    again = Workspace(tmp_path / "config", tmp_path / "data").overview()

    assert [(p["name"], p["available"]) for p in again] == [("Energy study", True)]
    assert again[0]["folders"] == [{"alias": "other-2", "path": str(twin)}]


def test_recent_folders_of_the_former_version_become_projects(
    folders: list[Path], tmp_path: Path
) -> None:
    (tmp_path / "config").mkdir()
    gone = str(tmp_path / "gone")
    (tmp_path / "config" / "recents.json").write_text(json.dumps([str(folders[0]), gone]))
    session = {"session": None, "items": [{"role": "user", "text": "A first question"}]}
    (folders[0] / "t4-figures").mkdir()
    (folders[0] / "t4-figures" / "conversation.json").write_text(json.dumps(session))

    found = Workspace(tmp_path / "config", tmp_path / "data").overview()

    assert [(p["name"], p["available"]) for p in found] == [("main", True), ("gone", False)]
    assert [c["title"] for c in found[0]["conversations"]] == ["A first question"]


def _events(client: TestClient, place: str) -> dict[str, Any]:
    """First update of a stream, which never ends by itself."""
    session = client.app.state.workspace  # type: ignore[attr-defined]
    project, conversation = place.split("/conversations/")
    found = session.session(project.rpartition("/")[2]).conversations.get(conversation)
    update = asyncio.run(anext(found.updates()))
    assert update is not None
    return dict(update)


def test_conversations_live_side_by_side(workspace: Workspace, folders: list[Path]) -> None:
    app = create_app(workspace)
    app.state.workspace = workspace
    with TestClient(app, headers=HEADERS) as client:
        added = client.post("/api/projects", json={"folders": [str(folders[0])]}).json()
        place = f"/api/projects/{added['id']}/conversations"
        message = {"provider": "codex", "model": "m", "effort": "high"}
        long = "Compare the energy of the four programs under every cap, then conclude please"
        first = client.post(place, json=message | {"text": long}).json()
        client.post(place, json=message | {"text": "Second"})
        refused = client.post(place, json={"text": "a", "provider": "missing"})

        listed = client.get("/api/projects").json()[0]["conversations"]
        assert [c["title"] for c in listed] == [
            "Second",
            "Compare the energy of the four programs under every cap,…",
        ]
        assert listed[0]["choice"] == message
        assert refused.status_code == 404
        settings = client.get("/api/settings").json()
        assert settings["provider"] == "codex"
        assert _events(client, f"{place}/{first['id']}")["items"][0]["text"] == long

        client.put(f"{place}/{first['id']}", json={"title": "Caps"})
        for conversation in listed:
            client.post(f"{place}/{conversation['id']}/stop")
        assert client.delete(f"{place}/{listed[0]['id']}").status_code == 204
        left = client.get("/api/projects").json()[0]["conversations"]
        assert [c["title"] for c in left] == ["Caps"]

        assert client.delete(f"/api/projects/{added['id']}").status_code == 204
        assert client.get("/api/projects").json() == []
    assert (folders[0] / "t4-figures").is_dir()


def test_the_sidebar_is_told_of_each_change(workspace: Workspace, folders: list[Path]) -> None:
    async def scenario() -> None:
        updates = workspace.updates()
        assert await anext(updates) == []
        entry = workspace.add([folders[0]])
        shown = await asyncio.wait_for(anext(updates), 5)
        assert shown is not None
        assert [p["id"] for p in shown] == [entry.id] == [project_id(folders[0])]

    asyncio.run(scenario())


def test_new_figures_take_the_template_of_the_project(folders: list[Path]) -> None:
    project = Project.open(folders[0])
    project.set_preferences(template="nature", width="column")
    store = FigureStore(project)
    store.write_script("f", "pass")

    figure = store.get("f")

    assert (figure.template, figure.width) == ("nature", "column")


def test_request_carries_the_language_and_the_instructions() -> None:
    text = framed("Plot it", figure="f", language="French", personal="Be brief", project="SI units")

    assert text.startswith("[Answer language: French]")
    assert text.endswith("[Figure displayed on screen: f]\nPlot it")
    assert "Be brief" in text
    assert "SI units" in text
    assert framed("Plot it") == "Plot it"
