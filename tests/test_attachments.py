"""Files that the user gives with a message."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from test_access import CHOICE, ToolAgent, _requests, _talk, _tool
from test_agent_and_api import HEADERS, FakeAgent

from t4science import attachments
from t4science.agents.gate import Gate
from t4science.agents.prompt import framed
from t4science.api.app import create_app
from t4science.chat import Conversation
from t4science.errors import InvalidInputError
from t4science.project import Project
from t4science.workspace import Workspace, project_id


@pytest.fixture
def picture() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 20), "#0072b2").save(buffer, format="PNG")
    return buffer.getvalue()


def test_files_are_checked_and_named(picture: bytes) -> None:
    given = [("../../a figure.PNG", picture), ("A figure.png", picture), (".bashrc", b"alias a=b")]
    assert list(attachments.checked(given, ["bashrc"])) == [
        "a figure.PNG",
        "A figure (2).png",
        "bashrc (2)",
    ]
    for name, content, reason in (
        ("figure.png", b"not a picture", "cannot be read"),
        ("paper.pdf", b"text", "cannot be read"),
        ("guide.docx", b"PK", "cannot be read"),
        ("program", b"\x7fELF\x00\xff", "cannot be read"),
        ("empty.txt", b"", "cannot be read"),
        ("runs.csv", b"a,b\n1,2\n", "holds data"),
    ):
        with pytest.raises(InvalidInputError, match=reason):
            attachments.checked([(name, content)])
    with pytest.raises(InvalidInputError, match="10 files"):
        attachments.checked([("a.txt", b"a")] * 11)
    with pytest.raises(InvalidInputError, match="too large"):
        attachments.checked([("a.txt", b"a" * (attachments.MAX_BYTES + 1))])


def test_a_given_file_is_read_without_asking(project: Project, picture: bytes) -> None:
    """Even in a protected project, and only the files of this conversation."""
    (project.root / "secret.md").write_text("Secret.\n", encoding="utf-8")
    place = f"{project.conversations_dir.relative_to(project.root)}/a"

    def act(gate: Gate) -> str:
        seen = _tool(project, gate, "view_page", file=f"{place}/blue.png")
        refused = _tool(project, gate, "read_document", file=str(project.root / "secret.md"))
        return json.dumps([seen["measured"]["size_px"], "has refused" in str(refused)])

    class Giving(Conversation):
        def send(self, text: str, prompt: str, *_: object, **__: object) -> None:
            super().send(text, prompt, CHOICE, files={"blue.png": picture})

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("test_access.Conversation", Giving)
        items = _talk(project, ToolAgent(act), "look", answers=[False])

    assert items[0]["files"] == ["blue.png"]
    assert (project.root / place / "blue.png").read_bytes() == picture
    assert json.loads(items[-1]["text"]) == [[40, 20], True]
    assert _requests(items) == [("document", "failed")]
    assert [i["text"] for i in items if i["role"] == "request"] == ["secret.md"]


def test_files_go_with_a_message(
    project: Project, tmp_path_factory: pytest.TempPathFactory, picture: bytes
) -> None:
    config = tmp_path_factory.mktemp("config")
    workspace = Workspace(config, config, lambda *_: FakeAgent())
    client = TestClient(create_app(workspace), headers=HEADERS)
    workspace.add([project.root])
    pid = project_id(project.root)

    def body(*files: tuple[str, bytes]) -> dict[str, object]:
        encoded = [{"name": n, "data": base64.b64encode(c).decode()} for n, c in files]
        return {"text": "Make a style.", "provider": "claude", "files": encoded}

    base = f"/api/projects/{pid}/conversations"
    refused = client.post(base, json=body(("runs.csv", b"a\n1\n")))
    assert refused.status_code == 422
    assert not project.conversations_dir.exists()

    made = client.post(base, json=body(("blue.png", picture), ("guide.txt", b"7 pt")))
    assert made.status_code == 201, made.text
    place = f"{base}/{made.json()['id']}"
    shown = client.get(f"{place}/files/blue.png")
    assert shown.headers["content-type"] == "image/png"
    assert client.get(f"{place}/files/guide.txt").status_code == 422
    assert client.get(f"{place}/files/..%2F{made.json()['id']}.json").status_code == 404

    folder = project.conversations_dir / made.json()["id"]
    assert sorted(p.name for p in folder.iterdir()) == ["blue.png", "guide.txt"]
    assert client.delete(place).status_code == 204
    assert not folder.exists()


def test_the_agent_is_told_where_the_files_are() -> None:
    text = framed("Make a style.", files=["t4-figures/conversations/a/blue.png"])
    assert text == ("[File given by the user: t4-figures/conversations/a/blue.png]\nMake a style.")


def test_a_style_can_come_from_a_file(project: Project, tmp_path: Path) -> None:
    def act(gate: Gate) -> str:
        pages = ["folder/blue.png", "https://conference.example/guide"]
        made = _tool(project, gate, "save_style", name="Blue", sources=pages)
        return json.dumps(made["sources"])

    items = _talk(project, ToolAgent(act), "learn", answers=[True])
    assert json.loads(items[-1]["text"]) == ["blue.png", "https://conference.example/guide"]
