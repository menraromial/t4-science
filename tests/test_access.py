"""What an agent reaches outside the project, and who decides."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from t4science import web
from t4science.access import Access, named
from t4science.agents import claude, codex
from t4science.agents.base import AgentEvent, AgentRequest, TextDelta
from t4science.agents.gate import Gate
from t4science.api.app import create_app
from t4science.chat import Choice, Conversation
from t4science.errors import InvalidInputError, T4Error
from t4science.mcp_server import build_server
from t4science.project import Project
from t4science.workspace import Workspace, project_id

Act = Callable[[Gate], str]
CHOICE = Choice("test")


class ToolAgent:
    """Simulated agent whose turn is a function that uses the tools."""

    name = "Test agent"
    key = "test"

    def __init__(self, act: Act, *, searches: bool = True, patience: float = 20) -> None:
        self.act = act
        self.searches = searches
        self.queries: list[str] = []
        self._patience = patience

    def available(self) -> bool:
        return True

    async def search(self, query: str) -> str:
        self.queries.append(query)
        return "A page: https://site.test/found"

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        gate = Gate(request.gate, self._patience)
        try:
            text = await asyncio.to_thread(self.act, gate)
        except T4Error as error:
            text = f"ERROR {error}"
        yield TextDelta(text, new_block=True)


def _tool(project: Project, gate: Gate, tool: str, **arguments: Any) -> Any:
    """Answer of a tool, decoded."""
    try:
        result: Any = asyncio.run(build_server(project, gate).call_tool(tool, arguments))
    except Exception as error:
        return f"ERROR {error}"
    blocks = result[0] if isinstance(result, tuple) else result
    return json.loads(blocks[0].text)


def _talk(
    project: Project, agent: ToolAgent, *messages: str, answers: list[bool] | None = None
) -> list[dict[str, Any]]:
    """Send the messages, answer the requests in order, and return the entries."""
    answers = list(answers or [])

    async def scenario() -> list[dict[str, Any]]:
        conversation = Conversation(
            project, project.conversations_dir / "a.json", lambda _: agent, lambda: "en"
        )
        items: list[dict[str, Any]] = []
        for message in messages:
            conversation.send(message, message, CHOICE)
            async with asyncio.timeout(20):
                while conversation.running:
                    await asyncio.sleep(0.01)
                    if conversation.summary()["waiting"]:
                        items = (await anext(conversation.updates()) or {})["items"]
                        conversation.decide(len(items) - 1, allow=answers.pop(0))
        return (await anext(conversation.updates()) or {})["items"]

    items = asyncio.run(scenario())
    assert not answers, "a request was expected"
    return items


def _requests(items: list[dict[str, Any]]) -> list[tuple[str, str]]:
    return [(i["tool"], i["status"]) for i in items if i["role"] == "request"]


@pytest.fixture
def outside(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("outside")
    (folder / "notes.md").write_text("The note.\n", encoding="utf-8")
    (folder / "more.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    return folder


# --- rules ------------------------------------------------------------------------


def test_a_written_path_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: Path("/home/me"))
    file = Path("/home/me/papers/a.pdf")

    assert named(file, ["read /home/me/papers/a.pdf."])
    assert named(file, ["what is in `~/papers/`?"])
    assert named(file, ["lis ~/papers"])
    assert not named(file, ["read ~/papers/a.pdfx", "and ~/papers-old", "x/home/me/papers"])
    assert not named(file, ["look in /home/me", "or in ~/", "or /"])


def test_permissions_have_a_scope() -> None:
    access = Access()
    access.grant("read", "/data/runs")
    access.grant("page", "https://site.test/a")
    access.see("https://other.test/one")

    assert access.allows("read", "/data/runs/1/x.csv", [])
    assert not access.allows("read", "/data/runs2", [])
    assert not access.allows("document", "/data/runs", [])
    assert access.allows("page", "https://site.test/b", [])
    assert access.allows("page", "https://other.test/one#part", [])
    assert not access.allows("page", "https://other.test/one?data=42", [])
    assert access.allows("page", "https://third.test/", ["see https://third.test"])
    assert not access.allows("search", "", [])
    access.grant("search", "energy")
    assert access.allows("search", "another query", [])
    access.grant("folder", "/data")
    assert not access.allows("folder", "/data", ["/data"])


# --- in a conversation ------------------------------------------------------------


def test_the_user_is_asked_once(project: Project, outside: Path) -> None:
    def act(gate: Gate) -> str:
        listed = _tool(project, gate, "list_files", folder=str(outside))
        read = _tool(project, gate, "read_document", file=str(outside / "notes.md"))
        described = _tool(project, gate, "describe_data", file=f"{outside}/*.csv")
        return f"{listed['count']} {read['text']} {'more.csv' in json.dumps(described)}"

    items = _talk(project, ToolAgent(act), "look", answers=[True])

    assert _requests(items) == [("read", "ok")]
    assert items[-1]["text"] == "2 [page 1]\nThe note.\n True"


def test_a_refusal_lasts_until_the_next_message(project: Project, outside: Path) -> None:
    def act(gate: Gate) -> str:
        first, second = (_tool(project, gate, "list_files", folder=str(outside)) for _ in "ab")
        return f"{first}|{second}" if isinstance(first, str) else str(first["count"])

    items = _talk(project, ToolAgent(act), "look", "again", answers=[False, True])

    texts = [i["text"] for i in items if i["role"] == "assistant"]
    assert texts[0].count("The user has refused") == 2
    assert texts[1] == "2"
    assert _requests(items) == [("read", "failed"), ("read", "ok")]


def test_no_question_for_what_the_user_wrote(project: Project, outside: Path) -> None:
    def act(gate: Gate) -> str:
        return str(_tool(project, gate, "read_document", file=str(outside / "notes.md"))["pages"])

    items = _talk(project, ToolAgent(act), f"read {outside}/notes.md")
    assert (_requests(items), items[-1]["text"]) == ([], "1")


def test_silence_is_not_an_agreement(project: Project, outside: Path) -> None:
    def act(gate: Gate) -> str:
        return gate.ask("read", str(outside))

    async def scenario() -> None:
        conversation = Conversation(
            project,
            project.conversations_dir / "a.json",
            lambda _: ToolAgent(act, patience=0.1),
            lambda: "en",
        )
        conversation.send("look", "look", CHOICE)
        while conversation.running:
            await asyncio.sleep(0.01)
        items = (await anext(conversation.updates()) or {})["items"]
        assert "not answered yet" in items[-1]["text"]
        assert _requests(items) == [("read", "failed")]
        with pytest.raises(InvalidInputError, match="no longer waiting"):
            conversation.decide(1, allow=True)

    asyncio.run(scenario())


def test_stopping_closes_a_request(project: Project) -> None:
    async def scenario() -> None:
        conversation = Conversation(
            project,
            project.conversations_dir / "a.json",
            lambda _: ToolAgent(lambda gate: gate.ask("search", "x")),
            lambda: "en",
        )
        conversation.send("look", "look", CHOICE)
        while not conversation.summary()["waiting"]:
            await asyncio.sleep(0.01)
        async with asyncio.timeout(5):
            await conversation.stop()
        summary = conversation.summary()
        assert (summary["waiting"], summary["running"]) == (False, False)
        items = (await anext(conversation.updates()) or {})["items"]
        assert _requests(items) == [("search", "failed")]

    asyncio.run(scenario())


def test_documents_of_a_protected_project_are_asked(project: Project) -> None:
    (project.root / "draft.tex").write_text("Our secret result.", encoding="utf-8")

    def act(gate: Gate) -> str:
        answer = _tool(project, gate, "read_document", file="draft.tex")
        data = _tool(project, gate, "read_document", file="measures.csv")
        return f"{answer}|{data}"

    refused = _talk(project, ToolAgent(act), "read", answers=[False])
    assert "secret" not in refused[-1]["text"]
    project.set_preferences(mode="open")
    allowed = _talk(project, ToolAgent(act), "read")
    assert "Our secret result." in allowed[-1]["text"]
    assert "describe_data" in allowed[-1]["text"]


def test_a_search_leads_to_its_pages(project: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    read: list[str] = []

    def fetch(address: str) -> web.Page:
        read.append(address)
        return web.Page(address, "T", ["Text."], [("next", "https://other.test/next")])

    monkeypatch.setattr(web, "fetch", fetch)

    def act(gate: Gate) -> str:
        found = _tool(project, gate, "search_web", query="energy  of servers")
        pages = ("https://site.test/found", "https://other.test/next", "https://other.test/?d=1")
        texts = [_tool(project, gate, "read_web_page", address=a) for a in pages]
        return f"{found['results']}|{texts[2]}"

    agent = ToolAgent(act)
    items = _talk(project, agent, "search", answers=[True, False])

    assert agent.queries == ["energy of servers"]
    assert read == ["https://site.test/found", "https://other.test/next"]
    assert _requests(items) == [("search", "ok"), ("page", "failed")]
    assert "refused" in items[-1]["text"]


def test_an_agent_without_search_says_so(project: Project) -> None:
    agent = ToolAgent(lambda gate: gate.ask("search", "x"), searches=False)
    items = _talk(project, agent, "search")
    assert "cannot search the web" in items[-1]["text"]
    assert _requests(items) == []


# --- limits -----------------------------------------------------------------------


def test_personal_places_are_never_read(
    project: Project, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path_factory.mktemp("home")
    (home / ".ssh").mkdir()
    (home / ".ssh" / "id.txt").write_text("KEY", encoding="utf-8")
    (home / "link.txt").symlink_to(home / ".ssh" / "id.txt")
    (home / "a.txt").write_text("fine", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: home)
    asked: list[str] = []

    class Open(Gate):
        def ask(self, kind: str, target: str, **more: Any) -> str:
            asked.append(target)
            return ""

    for name in (f"{home}/.ssh/id.txt", f"{home}/link.txt", "/proc/self/environ"):
        assert "never read" in _tool(project, Open(), "read_document", file=name)
    assert asked == []
    described = json.dumps(_tool(project, Open(), "describe_data", file=f"{home}/**/*.txt"))
    assert "a.txt" in described
    assert "id.txt" not in described


def test_nothing_is_allowed_without_the_application(project: Project, outside: Path) -> None:
    for tool, arguments in (
        ("read_document", {"file": str(outside / "notes.md")}),
        ("search_web", {"query": "x"}),
        ("read_web_page", {"address": "https://site.test/"}),
        ("add_folder", {"folder": str(outside)}),
    ):
        assert "agreement of the user" in _tool(project, Gate(), tool, **arguments)
    assert "ERROR" in _tool(project, Gate("/nowhere.sock"), "search_web", query="x")


def test_a_folder_is_added_through_the_application(
    project: Project, outside: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    def act(gate: Gate) -> str:
        return gate.ask("folder", str(outside))

    config = tmp_path_factory.mktemp("config")
    workspace = Workspace(config, config, lambda *_: ToolAgent(act))  # type: ignore[arg-type,return-value]
    headers = {"X-T4": "1"}
    with TestClient(create_app(workspace)) as client:
        client.post("/api/projects", json={"folders": [str(project.root)]}, headers=headers)
        place = f"/api/projects/{project_id(project.root)}/conversations"
        sent = client.post(place, json={"text": "add", "provider": "claude"}, headers=headers)
        assert sent.status_code == 201, sent.text
        cid = sent.json()["id"]
        conversation = workspace.session(project_id(project.root)).conversations.get(cid)
        for _ in range(500):
            if conversation.summary()["waiting"]:
                break
            client.get("/api/projects")
        answer = client.post(f"{place}/{cid}/requests/1", json={"allow": True}, headers=headers)
        assert answer.status_code == 204, answer.text
        for _ in range(500):
            if not conversation.running:
                break
            client.get("/api/projects")
        again = client.post(f"{place}/{cid}/requests/1", json={"allow": True}, headers=headers)
        assert again.is_client_error
    assert outside in workspace.entry(project_id(project.root)).folders.values()


# --- search of the providers ------------------------------------------------------


def _program(folder: Path, name: str, lines: list[dict[str, Any]]) -> str:
    """Fake command that keeps its arguments and its input, then writes these lines."""
    path = folder / name
    shown = "\n".join(json.dumps(line) for line in lines)
    path.write_text(
        f"#!/bin/sh\nprintf '%s\\n' \"$@\" > {folder}/arguments\ncat > {folder}/input\n"
        f"cat <<'END'\n{shown}\nEND\n",
        encoding="utf-8",
    )
    path.chmod(0o755)
    return str(path)


def test_claude_searches_with_this_tool_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program = _program(tmp_path, "claude", [{"is_error": False, "result": "Found."}])
    monkeypatch.setattr(claude, "find_program", lambda *_: program)
    agent = claude.ClaudeConnector(tmp_path / "work")

    assert asyncio.run(agent.search("energy")) == "Found."

    given = (tmp_path / "arguments").read_text(encoding="utf-8").splitlines()
    assert given[given.index("--tools") + 1] == "WebSearch"
    assert "--mcp-config" not in given
    assert (tmp_path / "input").read_text(encoding="utf-8") == "energy"


def test_codex_searches_without_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(codex, "find_program", lambda *_: "/bin/agent")
    agent = codex.CodexConnector(tmp_path)

    searching = agent._command(None, tools=False, image=False, search=True)
    answering = agent._command(None, tools=True, image=False)

    assert searching[searching.index("--web-search") + 1] == "live"
    assert answering[answering.index("--web-search") + 1] == "disabled"
    assert not any("mcp_servers" in part for part in searching)


def test_the_tool_server_receives_the_gate(project: Project) -> None:
    from t4science.agents.confine import tool_arguments

    assert "--gate" not in tool_arguments(str(project.root))
    given = tool_arguments(str(project.root), "/x.sock", 5)
    assert given[-4:] == ["--gate", "/x.sock", "--patience", "5"]
    helped = subprocess.run(
        [sys.executable, "-m", "t4science.mcp_server", "--help"], capture_output=True, check=True
    )
    assert b"--gate" in helped.stdout
