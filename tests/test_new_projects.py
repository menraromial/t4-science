"""Projects that begin with a message, without any folder."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_agent_and_api import HEADERS, FakeAgent

from t4science.agents.prompt import framed
from t4science.api.app import create_app
from t4science.errors import InvalidInputError
from t4science.places import documents_folder as found_documents
from t4science.places import projects_folder
from t4science.workspace import Workspace

MESSAGE = {"provider": "claude", "text": "Draw a scheduler under a power cap"}


@pytest.fixture
def agent() -> FakeAgent:
    return FakeAgent()


@pytest.fixture
def workspace(tmp_path: Path, agent: FakeAgent) -> Workspace:
    return Workspace(tmp_path / "config", tmp_path / "data", lambda *_: agent)


def test_a_message_creates_its_project(
    workspace: Workspace, agent: FakeAgent, documents_folder: Path
) -> None:
    with TestClient(create_app(workspace), headers=HEADERS) as client:
        begun = client.post("/api/projects/start", json=MESSAGE).json()
        project = client.get("/api/projects").json()[0]

    assert (project["id"], project["name"]) == (begun["project"], MESSAGE["text"])
    assert project["own"]
    assert [c["id"] for c in project["conversations"]] == [begun["conversation"]]
    folder = documents_folder / "T4 Science" / "draw-a-scheduler-under-a"
    assert (Path(project["root"]), project["folders"]) == (folder, [])
    assert (folder / "t4-figures" / "conversations").is_dir()
    assert "call name_project" in agent.requests[0].prompt


def test_nothing_is_left_of_a_message_that_is_refused(
    workspace: Workspace, documents_folder: Path
) -> None:
    with TestClient(create_app(workspace), headers=HEADERS) as client:
        unknown = client.post("/api/projects/start", json=MESSAGE | {"provider": "missing"})
        listed = client.get("/api/projects").json()

    assert unknown.status_code == 404
    assert listed == []
    assert list((documents_folder / "T4 Science").iterdir()) == []


def test_the_agent_names_a_project_once(workspace: Workspace) -> None:
    entry = workspace.begin(request="Draw a scheduler")

    title = workspace._perform(entry.id, "title", "  Power   scheduler ", {})

    assert title == workspace.entry(entry.id).name == "Power scheduler"
    with pytest.raises(InvalidInputError, match="already has its name"):
        workspace.give_title(entry.id, "Another")


def test_the_name_given_by_the_user_stays(workspace: Workspace) -> None:
    renamed, named = workspace.begin(request="Draw"), workspace.add([], "Thesis")
    workspace.change(renamed.id, name="Draw", folders=[])
    assert workspace.entry(renamed.id).untitled
    workspace.change(renamed.id, name="Mine")

    for identifier in (renamed.id, named.id):
        with pytest.raises(InvalidInputError, match="already has its name"):
            workspace.give_title(identifier, "Another")


def test_a_folder_is_added_later(workspace: Workspace, tmp_path: Path) -> None:
    data = tmp_path / "measures"
    data.mkdir()
    (data / "a.csv").write_text("x\n1\n")
    entry = workspace.add([])
    assert workspace.add([]).root.name == f"{entry.root.name}-2"

    workspace.change(entry.id, folders=[data])

    files = workspace.session(entry.id).project.files()
    assert [f.path for f in files] == ["@measures/a.csv"]
    again = Workspace(tmp_path / "config", tmp_path / "data")
    assert again.entry(entry.id).own


def test_removing_such_a_project_keeps_its_files(workspace: Workspace) -> None:
    entry = workspace.begin("Kept")

    asyncio.run(workspace.remove(entry.id))

    assert (entry.root / "t4-figures").is_dir()


def test_the_place_of_the_projects_can_be_chosen(workspace: Workspace, tmp_path: Path) -> None:
    with TestClient(create_app(workspace), headers=HEADERS) as client:
        chosen = {"projects_folder": str(tmp_path / "work" / "t4")}
        changed = client.put("/api/settings", json=chosen)
        refused = client.put("/api/settings", json={"projects_folder": "work"})
        root = client.post("/api/projects", json={"name": "A"}).json()["root"]

    assert changed.json()["projects_place"] == chosen["projects_folder"]
    assert refused.status_code == 422
    assert root == str(tmp_path / "work" / "t4" / "a")


def test_a_place_that_cannot_be_used_is_told(workspace: Workspace, tmp_path: Path) -> None:
    (tmp_path / "file").write_text("")
    workspace.settings.set_preferences({"projects_folder": str(tmp_path / "file")})

    with pytest.raises(InvalidInputError, match="cannot be used"):
        workspace.add([])


def test_the_documents_folder_is_the_one_of_the_system(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.delenv("XDG_DOCUMENTS_DIR")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    assert found_documents() == tmp_path
    (tmp_path / "Documents").mkdir()
    assert found_documents() == tmp_path / "Documents"
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "user-dirs.dirs").write_text(
        '# made by xdg\nXDG_DOCUMENTS_DIR="$HOME/Dokumente"\n'
    )
    assert found_documents() == tmp_path / "Dokumente"
    assert projects_folder("~/work") == tmp_path / "work"


def test_only_a_new_project_asks_for_a_title() -> None:
    assert "call name_project" in framed("Draw", untitled=True)
    assert "name_project" not in framed("Draw")
