"""Outils de l'agent, traduction du flux Claude Code, conversation et garde HTTP."""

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

from t4science.agents.base import (
    AgentEvent,
    AgentRequest,
    SessionStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from t4science.agents.claude import parse_line
from t4science.agents.prompt import gallery, kit_help
from t4science.api.app import create_app
from t4science.chat import Conversation
from t4science.errors import BusyError
from t4science.mcp_server import build_server
from t4science.project import Project
from t4science.workspace import Workspace

HEADERS = {"X-T4": "1"}


class FakeAgent:
    """Agent simulé : répond, appelle un outil, puis attend si on le lui demande."""

    name = "Agent d'essai"

    def __init__(self, wait: bool = False) -> None:
        self.requests: list[AgentRequest] = []
        self._wait = wait

    def available(self) -> bool:
        return True

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        self.requests.append(request)
        yield SessionStarted("s1")
        yield TextDelta("", new_block=True)
        yield TextDelta("Bon")
        yield TextDelta("jour")
        yield ToolStarted("c1", "ecrire_figure", {"nom": "courbe"})
        if self._wait:
            await asyncio.sleep(60)
        yield ToolFinished("c1", ok=True)


def _call(project: Project, tool: str, **arguments: Any) -> str:
    result = asyncio.run(build_server(project).call_tool(tool, arguments))
    return str(result)


def test_agent_tools_respect_protected_mode(project: Project) -> None:
    written = _call(
        project, "ecrire_figure", nom="f", script=SCRIPT.format(extra='print("dupont")')
    )
    described = _call(project, "decrire_donnees", fichier="mesures.csv")
    listed = _call(project, "lister_fichiers")

    assert "139.1" in written
    assert "puissance" in described
    assert "dupont" not in written + described + listed
    for tool, arguments in (
        ("voir_extrait", {"fichier": "mesures.csv"}),
        ("voir_figure", {"nom": "f"}),
    ):
        with pytest.raises(ToolError, match="protégé"):
            _call(project, tool, **arguments)


def test_agent_sees_more_in_open_mode(project: Project) -> None:
    project.set_mode("ouvert")

    assert "dupont" in _call(project, "voir_extrait", fichier="mesures.csv")


def test_kit_help_lists_functions_and_gallery() -> None:
    assert "exporter(fig)" in kit_help()
    assert "courbe_erreur(" in kit_help()
    assert "compromis" in gallery()


def test_claude_stream_is_translated() -> None:
    def parse(value: dict[str, Any]) -> list[AgentEvent]:
        return parse_line(json.dumps(value).encode())

    use = {"type": "tool_use", "id": "1", "name": "mcp__t4__lire_figure", "input": {"nom": "f"}}
    delta = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "a"}}

    assert parse({"type": "stream_event", "event": delta}) == [TextDelta("a")]
    assert parse({"type": "assistant", "message": {"content": [use]}}) == [
        ToolStarted("1", "lire_figure", {"nom": "f"})
    ]
    assert parse_line(b"pas du json") == []


def test_conversation_is_saved_and_resumed(project: Project) -> None:
    agent = FakeAgent()

    async def scenario() -> None:
        first = Conversation(project, agent)
        first.send("salut", "salut")
        while first.running:
            await asyncio.sleep(0.01)
        second = Conversation(project, agent)
        update = await anext(second.updates())
        assert update is not None
        assert [(i["role"], i["text"]) for i in update["items"]] == [
            ("user", "salut"),
            ("assistant", "Bonjour"),
            ("tool", "courbe"),
        ]
        second.send("encore", "encore")
        while second.running:
            await asyncio.sleep(0.01)

    asyncio.run(scenario())

    assert [r.session for r in agent.requests] == [None, "s1"]


def test_conversation_can_be_stopped(project: Project) -> None:
    async def scenario() -> None:
        conversation = Conversation(project, FakeAgent(wait=True))
        conversation.send("a", "a")
        await asyncio.sleep(0.05)
        with pytest.raises(BusyError):
            conversation.send("b", "b")
        await conversation.stop()
        update = await anext(conversation.updates())
        assert update is not None
        assert not update["running"]
        assert [i["status"] for i in update["items"] if i["role"] == "tool"] == ["echec"]

    asyncio.run(scenario())


@pytest.fixture
def client(project: Project, tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    config: Path = tmp_path_factory.mktemp("config")
    client = TestClient(create_app(Workspace(config, FakeAgent)))
    client.post("/api/project", json={"path": str(project.root)}, headers=HEADERS)
    return client


def test_figure_is_edited_through_the_api(client: TestClient) -> None:
    script = SCRIPT.format(extra="")

    saved = client.put("/api/figures/f/script", json={"script": script}, headers=HEADERS)
    resized = client.put(
        "/api/figures/f/format", headers=HEADERS, json={"template": "nature", "width": "colonne"}
    )
    figure = client.get("/api/figures/f").json()

    assert saved.json()["ok"]
    assert resized.json()["ok"]
    assert figure["report"]["width_mm"] == 89.0
    assert client.get("/api/figures/f/export/figure.pdf").content.startswith(b"%PDF")
    assert client.get("/api/figures/f/export/figure.py").status_code == 404


def test_agent_explanation_is_shown_under_the_figure(client: TestClient, project: Project) -> None:
    script = SCRIPT.format(extra='t4.resultat("maxi", d.perf.max(), "op/s", d.serveur[1])')
    written = _call(project, "ecrire_figure", nom="f", script=script)
    assert "expliquer_figure" in written
    assert client.get("/api/figures/f").json()["explanation"] is None

    sections = {
        "en_bref": "Bref.",
        "lecture": "Axes.",
        "donnees": "Données.",
        "transformations": "$y = x$",
        "constats": "[[groupe#1]] atteint [[maxi#1]].",
    }
    _call(project, "expliquer_figure", nom="f", **sections)
    with pytest.raises(ToolError, match="lecture"):
        _call(project, "expliquer_figure", nom="f", **(sections | {"lecture": ""}))

    figure = client.get("/api/figures/f").json()
    shown = {s["id"]: s["text"] for s in figure["explanation"]["sections"]}
    assert shown["constats"] == "martin atteint 2,5\u00a0op/s."
    assert "limites" not in shown
    assert figure["results"] == [{"key": "maxi", "group": "martin", "value": "2,5\u00a0op/s"}]
    assert "martin" not in _call(project, "lire_figure", nom="f")


def test_style_is_previewed_then_exported(client: TestClient) -> None:
    script = SCRIPT.format(extra="")
    client.put("/api/figures/f/script", json={"script": script}, headers=HEADERS)
    before = client.get("/api/figures/f/export/figure.svg").content
    style = {"axes": {"grille": "y", "grille_couleur": "#12ab34"}}

    with client:
        shown = client.put("/api/figures/f/style", json=style, headers=HEADERS).json()
        refused = client.put("/api/figures/f/style", json={"axes": {"x": 1}}, headers=HEADERS)
        exported = client.post("/api/figures/f/style/export", headers=HEADERS).json()

    assert shown["ok"]
    assert shown["style"] == style
    assert shown["preview"]["axes"]["grille"] == "y"
    assert refused.status_code == 422
    assert exported["ok"]
    after = client.get("/api/figures/f/export/figure.svg").content
    assert b"#12ab34" in after
    assert after != before


def test_foreign_requests_are_refused(client: TestClient) -> None:
    body = {"mode": "ouvert"}

    assert client.put("/api/project/mode", json=body).status_code == 403
    assert client.get("/api/state", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.get("/api/state", headers={"Host": "exemple.org"}).status_code == 403
    assert client.get("/api/state").json()["project"]["mode"] == "protege"


def test_expected_errors_have_a_clear_status(client: TestClient) -> None:
    assert client.get("/api/figures/absente").status_code == 404
    assert client.get("/api/data/preview", params={"path": "../x"}).status_code == 422
