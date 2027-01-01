"""Tools of the agent, conversation, and HTTP guards."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from conftest import SCRIPT
from fastapi.testclient import TestClient
from mcp.server.fastmcp.exceptions import ToolError

from t4science.agents.acp import TOOLS
from t4science.agents.base import (
    AgentEvent,
    AgentRequest,
    SessionStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from t4science.agents.claude import parse_line
from t4science.agents.prompt import diagram_help, kit_help
from t4science.api.app import create_app
from t4science.chat import Choice, Conversation
from t4science.errors import BusyError
from t4science.figures.models import gallery
from t4science.mcp_server import build_server
from t4science.project import Project
from t4science.workspace import Workspace, project_id

HEADERS = {"X-T4": "1"}
CHOICE = Choice("test")


class FakeAgent:
    """Simulated agent: answers, calls a tool, then waits if asked to."""

    name = "Test agent"
    key = "test"

    def __init__(self, wait: bool = False) -> None:
        self.requests: list[AgentRequest] = []
        self._wait = wait

    def available(self) -> bool:
        return True

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        self.requests.append(request)
        yield SessionStarted("s1")
        yield TextDelta("", new_block=True)
        yield TextDelta("Hel")
        yield TextDelta("lo")
        yield ToolStarted("c1", "write_figure", {"name": "curve"})
        if self._wait:
            await asyncio.sleep(60)
        yield ToolFinished("c1", ok=True)


def _call(project: Project, tool: str, **arguments: Any) -> str:
    result = asyncio.run(build_server(project).call_tool(tool, arguments))
    return str(result)


def test_agent_tools_respect_protected_mode(project: Project) -> None:
    written = _call(
        project, "write_figure", name="f", script=SCRIPT.format(extra='print("dupont")')
    )
    described = _call(project, "describe_data", file="measures.csv")
    listed = _call(project, "list_files")

    assert "170.0" in written
    assert "power" in described
    assert "dupont" not in written + described + listed
    for tool, arguments in (
        ("view_sample", {"file": "measures.csv"}),
        ("view_figure", {"name": "f"}),
    ):
        with pytest.raises(ToolError, match="Protected"):
            _call(project, tool, **arguments)


def test_agent_sees_more_in_open_mode(project: Project) -> None:
    project.set_preferences(mode="open")

    assert "dupont" in _call(project, "view_sample", file="measures.csv")


def test_kit_help_lists_functions_and_gallery() -> None:
    assert "export(fig)" in kit_help()
    assert "error_curve(" in kit_help()
    assert "tradeoff" in gallery()
    assert "\\newcommand{\\panel}" in diagram_help()
    assert "TF@entry}[1]" not in diagram_help()


def test_every_tool_of_the_application_is_recognised(project: Project) -> None:
    offered = asyncio.run(build_server(project).list_tools())

    assert {tool.name for tool in offered} == set(TOOLS)


def test_claude_stream_is_translated() -> None:
    def parse(value: dict[str, Any]) -> list[AgentEvent]:
        return parse_line(json.dumps(value).encode())

    use = {"type": "tool_use", "id": "1", "name": "mcp__t4__read_figure", "input": {"name": "f"}}
    delta = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "a"}}

    assert parse({"type": "stream_event", "event": delta}) == [TextDelta("a")]
    assert parse({"type": "assistant", "message": {"content": [use]}}) == [
        ToolStarted("1", "read_figure", {"name": "f"})
    ]
    assert parse_line(b"not json") == []


def test_conversation_is_saved_and_resumed(project: Project) -> None:
    agent = FakeAgent()

    async def scenario() -> None:
        first = Conversation(project, project.conversations_dir / "a.json", lambda _: agent)
        first.send("hi", "hi", CHOICE)
        while first.running:
            await asyncio.sleep(0.01)
        second = Conversation(project, project.conversations_dir / "a.json", lambda _: agent)
        update = await anext(second.updates())
        assert update is not None
        assert [(i["role"], i["text"]) for i in update["items"]] == [
            ("user", "hi"),
            ("assistant", "Hello"),
            ("tool", "curve"),
        ]
        second.send("again", "again", CHOICE)
        while second.running:
            await asyncio.sleep(0.01)

    asyncio.run(scenario())

    assert [r.session for r in agent.requests] == [None, "s1"]


def test_conversation_can_be_stopped(project: Project) -> None:
    async def scenario() -> None:
        conversation = Conversation(
            project, project.conversations_dir / "a.json", lambda _: FakeAgent(wait=True)
        )
        conversation.send("a", "a", CHOICE)
        await asyncio.sleep(0.05)
        with pytest.raises(BusyError):
            conversation.send("b", "b", CHOICE)
        await conversation.stop()
        update = await anext(conversation.updates())
        assert update is not None
        assert not update["running"]
        assert [i["status"] for i in update["items"] if i["role"] == "tool"] == ["failed"]

    asyncio.run(scenario())


@pytest.fixture
def client(project: Project, tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    config: Path = tmp_path_factory.mktemp("config")
    client = TestClient(create_app(Workspace(config, config, lambda *_: FakeAgent())))
    added = client.post("/api/projects", json={"folders": [str(project.root)]}, headers=HEADERS)
    assert added.status_code == 201
    return client


@pytest.fixture
def place(client: TestClient, project: Project) -> str:
    return f"/api/projects/{project_id(project.root)}"


def test_figure_is_edited_through_the_api(client: TestClient, place: str) -> None:
    script = SCRIPT.format(extra="")

    saved = client.put(f"{place}/figures/f/script", json={"script": script}, headers=HEADERS)
    resized = client.put(
        f"{place}/figures/f/format", headers=HEADERS, json={"template": "nature", "width": "column"}
    )
    figure = client.get(f"{place}/figures/f").json()

    assert saved.json()["ok"]
    assert resized.json()["ok"]
    assert figure["report"]["width_mm"] == 89.0
    assert client.get(f"{place}/figures/f/export/figure.pdf").content.startswith(b"%PDF")
    assert client.get(f"{place}/figures/f/export/figure.py").status_code == 404


def test_agent_explanation_is_shown_under_the_figure(
    client: TestClient, project: Project, place: str
) -> None:
    script = SCRIPT.format(extra='t4.result("top", d.perf.max(), "op/s", d.server[1])')
    written = _call(project, "write_figure", name="f", script=script)
    assert "explain_figure" in written
    assert client.get(f"{place}/figures/f").json()["explanation"] is None

    sections = {
        "summary": "Brief.",
        "reading": "Axes.",
        "data": "Data.",
        "transformations": "$y = x$",
        "findings": "[[group#1]] reaches [[top#1]].",
    }
    _call(project, "explain_figure", name="f", **sections)
    with pytest.raises(ToolError, match="reading"):
        _call(project, "explain_figure", name="f", **(sections | {"reading": ""}))

    figure = client.get(f"{place}/figures/f").json()
    shown = {s["id"]: s["text"] for s in figure["explanation"]["sections"]}
    assert shown["findings"] == "martin reaches 2.5\u00a0op/s."
    assert "limits" not in shown
    assert figure["results"] == [{"key": "top", "group": "martin", "value": "2.5\u00a0op/s"}]
    assert "martin" not in _call(project, "read_figure", name="f")


def test_style_is_previewed_then_exported(client: TestClient, place: str) -> None:
    script = SCRIPT.format(extra="")
    client.put(f"{place}/figures/f/script", json={"script": script}, headers=HEADERS)
    before = client.get(f"{place}/figures/f/export/figure.svg").content
    style = {"axes": {"grid": "y", "grid_color": "#12ab34"}}

    with client:
        shown = client.put(f"{place}/figures/f/style", json=style, headers=HEADERS).json()
        refused = client.put(f"{place}/figures/f/style", json={"axes": {"x": 1}}, headers=HEADERS)
        exported = client.post(f"{place}/figures/f/style/export", headers=HEADERS).json()

    assert shown["ok"]
    assert shown["style"] == style
    assert shown["preview"]["axes"]["grid"] == "y"
    assert refused.status_code == 422
    assert exported["ok"]
    after = client.get(f"{place}/figures/f/export/figure.svg").content
    assert b"#12ab34" in after
    assert after != before


def test_foreign_requests_are_refused(client: TestClient, place: str) -> None:
    body = {"mode": "open"}

    assert client.put(place, json=body).status_code == 403
    assert client.get("/api/state", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.get("/api/state", headers={"Host": "example.org"}).status_code == 403
    assert client.get("/api/projects").json()[0]["mode"] == "protected"


def test_expected_errors_have_a_clear_status(client: TestClient, place: str) -> None:
    assert client.get(f"{place}/figures/missing").status_code == 404
    assert client.get(f"{place}/data/preview", params={"path": "../x"}).status_code == 422
    assert client.get("/api/projects/unknown/files").status_code == 404
