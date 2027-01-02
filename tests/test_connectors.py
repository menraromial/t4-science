"""Codex, Agent Client Protocol and OpenAI compatible connectors, and the sandbox of agents."""

from __future__ import annotations

import asyncio
import json
import shlex
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from t4science.agents import claude, codex
from t4science.agents.acp import AcpConnector, AcpError, parse_update, permission, tool_name
from t4science.agents.base import (
    AgentConnector,
    AgentEvent,
    AgentRequest,
    Catalog,
    Model,
    SessionStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from t4science.agents.claude import parse_catalog
from t4science.agents.codex import parse_models
from t4science.agents.confine import confined
from t4science.agents.openai_api import (
    MAX_HISTORY_CHARS,
    REMOVED,
    OpenAIConnector,
    parse_model,
    shorten,
)
from t4science.catalogs import Catalogs
from t4science.chat import Choice, Conversation
from t4science.errors import InvalidInputError, T4Error
from t4science.project import Project
from t4science.settings import Provider


def _run(agent: AgentConnector, request: AgentRequest) -> list[AgentEvent]:
    async def collect() -> list[AgentEvent]:
        return [event async for event in agent.run(request)]

    return asyncio.run(collect())


def _text(events: list[AgentEvent]) -> str:
    return "".join(e.text for e in events if isinstance(e, TextDelta))


# --- Codex ------------------------------------------------------------------------


def test_codex_output_is_translated() -> None:
    def parse(value: dict[str, Any]) -> list[AgentEvent]:
        return codex.parse_line(json.dumps(value).encode())

    call = {"id": "i1", "type": "mcp_tool_call", "server": "t4", "tool": "read_figure"}

    assert parse({"type": "thread.started", "thread_id": "t"}) == [SessionStarted("t")]
    assert parse({"type": "item.started", "item": call | {"arguments": {"name": "f"}}}) == [
        ToolStarted("i1", "read_figure", {"name": "f"})
    ]
    assert parse({"type": "item.completed", "item": call | {"status": "failed"}}) == [
        ToolFinished("i1", ok=False)
    ]
    message = {"id": "i2", "type": "agent_message", "text": "Hi"}
    assert parse({"type": "item.completed", "item": message}) == [TextDelta("Hi", new_block=True)]
    wrapped = json.dumps({"error": {"message": "no credit"}})
    (failure,) = parse({"type": "turn.failed", "error": {"message": wrapped}})
    assert getattr(failure, "message", "") == "no credit"


# --- Agent Client Protocol --------------------------------------------------------

ACP_AGENT = r"""
import json, subprocess, sys

def send(m): print(json.dumps({"jsonrpc": "2.0", **m}), flush=True)
def update(s, **u): send({"method": "session/update", "params": {"sessionId": s, "update": u}})
def say(s, t): update(s, sessionUpdate="agent_message_chunk", content={"type": "text", "text": t})

server = None
print("welcome, this line is not JSON")
for line in sys.stdin:
    m = json.loads(line)
    method, p = m.get("method"), m.get("params", {})
    if method == "initialize":
        send({"id": m["id"], "result": {"protocolVersion": 1, "agentCapabilities": {
            "loadSession": True, "promptCapabilities": {"image": True}}}})
    elif method in ("session/new", "session/load"):
        if p.get("sessionId") == "lost":
            send({"id": m["id"], "error": {"code": -32002, "message": "unknown session"}})
            continue
        server = (p["mcpServers"] or [None])[0]
        if method == "session/load":
            say(p["sessionId"], "REPLAYED")
        option = {"id": "llm", "category": "model", "options": [{"value": "a"}, {"value": "b"}]}
        send({"id": m["id"], "result": {"sessionId": "s1", "configOptions": [option]}})
    elif method == "session/set_config_option":
        chosen = p["value"]
        send({"id": m["id"], "result": {}})
    elif method == "session/prompt":
        tools = subprocess.Popen([server["command"], *server["args"]], text=True,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        def ask(i, name, params):
            tools.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": name,
                                          "params": params}) + "\n"); tools.stdin.flush()
            return json.loads(tools.stdout.readline())["result"]
        ask(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "x", "version": "1"}})
        tools.stdin.write('{"jsonrpc": "2.0", "method": "notifications/initialized"}\n')
        send({"id": 900, "method": "session/request_permission", "params": {"options": [
            {"optionId": "y", "kind": "allow_once"}, {"optionId": "n", "kind": "reject_once"}],
            "toolCall": {"kind": "execute"}}})
        answer = json.loads(sys.stdin.readline())["result"]["outcome"]["optionId"]
        update("s1", sessionUpdate="tool_call", toolCallId="c", title="list_files (t4)",
               rawInput={"a": 1})
        files = ask(2, "tools/call", {"name": "list_files", "arguments": {}})
        update("s1", sessionUpdate="tool_call_update", toolCallId="c", status="completed")
        kinds = ",".join(b["type"] for b in p["prompt"])
        say("s1", f"{answer}|{chosen}|{kinds}|{'measures.csv' in str(files)}|")
        say("s1", str("former words" in p["prompt"][0]["text"]))
        send({"id": m["id"], "result": {"stopReason": "end_turn"}})
"""


def _acp(tmp_path: Path, code: str = ACP_AGENT, **options: Any) -> AcpConnector:
    command = f"{shlex.quote(sys.executable)} -c {shlex.quote(code)}"
    return AcpConnector(tmp_path / "work", key="k", name="Test", command=command, **options)


def test_acp_agent_uses_the_tools_from_its_sandbox(project: Project, tmp_path: Path) -> None:
    agent = _acp(tmp_path, model="b")
    request = AgentRequest("hi", str(project.root), None, b"png", history="former words")

    events = _run(agent, request)

    assert events[0] == SessionStarted("s1")
    assert ToolStarted("c", "list_files", {"a": 1}) in events
    assert ToolFinished("c", ok=True) in events
    assert _text(events) == "n|b|text,image|True|True"


CLOSING_AGENT = r"""
import json, sys
from pathlib import Path
held = Path.home() / ".agent" / "held"
for line in sys.stdin:
    m = json.loads(line)
    result = {}
    if m["method"] == "initialize":
        result = {"agentCapabilities": {"loadSession": True, "sessionCapabilities": {"close": {}}}}
    elif m["method"] == "session/new":
        held.touch()
        result = {"sessionId": "s1"}
    elif m["method"] == "session/close":
        held.unlink()
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": result}), flush=True)
"""


def test_acp_session_is_closed_for_the_next_message(
    project: Project, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    agent = _acp(tmp_path, CLOSING_AGENT, writable=["~/.agent"])

    assert _run(agent, AgentRequest("hi", str(project.root), None)) == [SessionStarted("s1")]
    assert (tmp_path / "home" / ".agent").is_dir()
    assert not (tmp_path / "home" / ".agent" / "held").exists()


def test_acp_session_is_resumed_or_told_again(project: Project, tmp_path: Path) -> None:
    agent = _acp(tmp_path, model="b")
    root = str(project.root)

    resumed = _run(agent, AgentRequest("hi", root, "s1", history="former words"))
    lost = _run(agent, AgentRequest("hi", root, "lost", history="former words"))

    assert _text(resumed) == "n|b|text|True|False"
    assert _text(lost) == "n|b|text|True|True"


def test_acp_check_lists_models_or_explains(tmp_path: Path) -> None:
    refusing = """
import json
for _ in range(2):
    i = json.loads(input())["id"]
    print(json.dumps({"id": i, "result": {}} if i == 1 else
                     {"id": i, "error": {"code": -32000, "message": "sign in"}}), flush=True)
"""
    offered = asyncio.run(_acp(tmp_path).catalog()).models
    assert [m.id for m in offered] == ["", "a", "b"]
    with pytest.raises(T4Error, match=r"requires a sign-in or an API key: sign in"):
        asyncio.run(_acp(tmp_path, refusing).catalog())
    with pytest.raises(InvalidInputError, match="stopped"):
        asyncio.run(_acp(tmp_path, "print('usage: ...')").catalog())


def test_acp_key_is_used_when_the_agent_wants_a_choice(tmp_path: Path) -> None:
    asking = """
import json, sys
signed = False
for line in sys.stdin:
    m = json.loads(line)
    answer = {"result": {"authMethods": [{"id": "web"}, {"id": "gemini-api-key"}]}}
    if m["method"] == "authenticate":
        signed = m["params"]["methodId"] == "gemini-api-key"
    elif m["method"] == "session/new":
        models = {"availableModels": [{"modelId": "g"}]}
        refusal = {"error": {"code": -32000, "message": "sign in"}}
        answer = {"result": {"sessionId": "s", "models": models}} if signed else refusal
    print(json.dumps({"id": m["id"], **answer}), flush=True)
"""
    keyed = _acp(tmp_path, asking, environment={"GEMINI_API_KEY": "k"})
    assert [m.id for m in asyncio.run(keyed.catalog()).models] == ["", "g"]
    with pytest.raises(T4Error, match="requires a sign-in"):
        asyncio.run(_acp(tmp_path, asking, environment={"GEMINI_API_KEY": ""}).catalog())


def test_closed_gemini_sign_in_names_its_successor() -> None:
    said = "This client is no longer supported for Gemini Code Assist for individuals. To ..."
    error = AcpError("Gemini CLI", -32000, said)
    assert str(error).startswith("Google has closed Gemini CLI to personal accounts.")
    assert "Antigravity" in error.localized("fr")


def test_antigravity_relays_the_tools_of_the_application() -> None:
    def call(server: str = "t4", tool: str = "write_figure", **fields: Any) -> dict[str, Any]:
        given = {"ServerName": server, "ToolName": tool, "Arguments": {"name": "a"}}
        return {
            "sessionUpdate": "tool_call",
            "toolCallId": "c",
            "name": "call_mcp_tool",
            "title": f"MCP Tool {tool}",
            "kind": "execute",
            "rawInput": given,
        } | fields

    started = parse_update(call(), new_block=True)
    assert started == [ToolStarted("c", "write_figure", {"name": "a"})]

    def allowed(asked: dict[str, Any]) -> bool:
        options = [{"optionId": "yes", "kind": "allow_once"}]
        answer = permission({"toolCall": asked, "options": options})
        return bool(answer["outcome"]["outcome"] == "selected")

    assert allowed(call())
    assert not allowed(call(server="other"))
    assert not allowed(call(tool="run_command"))
    assert not allowed(call(name="run_command"))
    assert not allowed(call(rawInput={"CommandLine": "list_files"}))


def test_acp_tool_names_and_permissions() -> None:
    assert tool_name({"title": "File t4/list_files.json"}) == "File t4/list_files.json"
    assert tool_name({"title": "mcp__t4__write_figure"}) == "write_figure"
    assert tool_name({"title": "t4_view_figure"}) == "view_figure"
    assert tool_name({"title": "Read /etc/hosts"}) == "Read /etc/hosts"
    options = [{"optionId": "always", "kind": "allow_always"}]
    allowed = permission({"toolCall": {"kind": "other"}, "options": options})
    assert allowed["outcome"]["optionId"] == "always"
    refused = permission({"toolCall": {"kind": "execute"}, "options": options})
    assert refused == {"outcome": {"outcome": "cancelled"}}


def test_agent_sandbox_hides_the_project_and_personal_folders(tmp_path: Path) -> None:
    home, project = tmp_path / "home", tmp_path / "home" / "data"
    for folder in (project, home / ".ssh", home / ".tool", home / ".config/gh", home / "papers"):
        folder.mkdir(parents=True)
        (folder / "file").write_text("x")
    (home / ".netrc").write_text("x")
    code = f"""
import os
home = {str(home)!r}
for name in ("data", ".ssh", ".config/gh", "papers", ".netrc", ".tool"):
    path = os.path.join(home, name)
    print(name, os.path.isdir(path) and bool(os.listdir(path)) or os.path.isfile(path))
for name in (".tool/new", ".state/new"):
    try:
        open(os.path.join(home, name), "w"); print(name, "written")
    except OSError:
        print(name, "refused")
print("bus", os.listdir("/run/user") if os.path.exists("/run/user") else [])
"""
    command = confined(
        [sys.executable, "-c", code],
        hidden=[project],
        writable=[home / ".state"],
        socket=None,
        home=home,
    )

    done = subprocess.run(command, capture_output=True, text=True, check=False)

    assert done.returncode == 0, done.stderr
    shown = done.stdout.splitlines()
    for line in ("data False", ".ssh False", ".config/gh False", "papers False", ".netrc False"):
        assert line in shown
    for line in (".tool True", ".tool/new refused", ".state/new written", "bus []"):
        assert line in shown
    assert (home / ".state" / "new").exists()


# --- OpenAI compatible ------------------------------------------------------------


def _stream(*deltas: dict[str, Any]) -> bytes:
    lines = [f"data: {json.dumps({'choices': [{'delta': d}]})}\n\n" for d in deltas]
    return "".join([": comment\n\n", *lines, "data: [DONE]\n\n"]).encode()


def _call_delta(index: int, identifier: str, name: str, arguments: str) -> dict[str, Any]:
    function = {"name": name, "arguments": arguments}
    return {"tool_calls": [{"index": index, "id": identifier, "function": function}]}


def _openai(
    tmp_path: Path, handler: Callable[[httpx.Request], httpx.Response], **options: Any
) -> OpenAIConnector:
    return OpenAIConnector(
        tmp_path / "work",
        key="k",
        name="Test",
        base_url="http://api.test/v1",
        model="m",
        api_key="secret",
        transport=httpx.MockTransport(handler),
        **options,
    )


def test_agent_finds_the_folders_of_its_own_account(tmp_path: Path) -> None:
    home, account = tmp_path / "home", tmp_path / "account"
    shared, own = home / ".agent", account / ".agent"
    for folder, text in ((shared, "machine"), (own, "own")):
        folder.mkdir(parents=True)
        (folder / "who").write_text(text, encoding="utf-8")
    command = ["/bin/sh", "-c", f"cat {shared}/who; touch {shared}/new"]
    line = confined(
        command, hidden=[], writable=[shared], socket=None, home=home, kept_in={shared: own}
    )

    done = subprocess.run(line, capture_output=True, text=True, check=True)
    assert (done.stdout, (own / "new").exists(), (shared / "new").exists()) == ("own", True, False)


def test_openai_loop_calls_tools_and_resumes(project: Project, tmp_path: Path) -> None:
    sent: list[dict[str, Any]] = []
    answers = [
        _stream(
            {"content": "Let me "},
            {"content": "look."},
            _call_delta(0, "a", "list_files", ""),
            _call_delta(0, "b", "describe_data", '{"file": '),
            {"tool_calls": [{"index": 0, "function": {"arguments": '"measures.csv"}'}}]},
            _call_delta(1, "c", "view_sample", "{not json"),
        ),
        _stream({"content": "Three rows."}),
        _stream({"content": "Yes."}),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer secret"
        sent.append(json.loads(request.content))
        return httpx.Response(200, content=answers[len(sent) - 1])

    agent = _openai(tmp_path, handler)
    events = _run(agent, AgentRequest("hi", str(project.root)))
    session = next(e.session for e in events if isinstance(e, SessionStarted))

    assert _text(events) == "Let me look.Three rows."
    assert ToolStarted("b", "describe_data", {"file": "measures.csv"}) in events
    finished = {e.call_id: e.ok for e in events if isinstance(e, ToolFinished)}
    assert finished == {"a": True, "b": True, "c": False}
    assert {t["function"]["name"] for t in sent[0]["tools"]} >= {"write_figure", "explain_figure"}
    roles = [m["role"] for m in sent[1]["messages"]]
    assert roles == ["system", "user", "assistant", "tool", "tool", "tool"]
    assert "dupont" not in json.dumps(sent)

    _run(agent, AgentRequest("sure?", str(project.root), session))
    assert [m["content"] for m in sent[2]["messages"][-2:]] == ["Three rows.", "sure?"]


def test_openai_image_follows_the_tool_answers(project: Project, tmp_path: Path) -> None:
    from conftest import SCRIPT

    from t4science.figures.store import FigureStore

    project.set_preferences(mode="open")
    store = FigureStore(project)
    store.write_script("f", SCRIPT.format(extra=""))
    assert store.run("f").ok
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        call = _call_delta(0, "a", "view_figure", '{"name": "f"}')
        return httpx.Response(200, content=_stream(call if len(sent) == 1 else {"content": "ok"}))

    _run(_openai(tmp_path, handler), AgentRequest("hi", str(project.root)))

    assert sent[1]["messages"][-2]["role"] == "tool"
    assert sent[1]["messages"][-1]["content"][0]["type"] == "image_url"


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (401, "{}", "refused the API key"),
        (429, '{"error": {"message": "slow down"}}', "HTTP 429 slow down"),
        (400, '[{"error": {"message": "bad"}}]', "HTTP 400 bad"),
        (502, "<html>", "HTTP 502 <html>"),
    ],
)
def test_openai_errors_are_explained(
    project: Project, tmp_path: Path, status: int, body: str, message: str
) -> None:
    agent = _openai(tmp_path, lambda _: httpx.Response(status, text=body))

    with pytest.raises(InvalidInputError, match=message):
        _run(agent, AgentRequest("hi", str(project.root)))
    with pytest.raises(InvalidInputError, match=message):
        asyncio.run(agent.check())


def test_openai_check_lists_models(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "models/b"}, {"id": "a"}]})
        return httpx.Response(200, json={"choices": []})

    offered = asyncio.run(_openai(tmp_path, handler).catalog()).models
    assert [m.id for m in offered] == ["a", "b"]


def test_long_exchanges_lose_their_oldest_outputs() -> None:
    big = {"role": "tool", "tool_call_id": "x", "content": "a" * (MAX_HISTORY_CHARS // 10)}
    messages = [{"role": "system", "content": "s"}, *[big] * 20]

    kept = shorten(messages)

    assert kept[1]["content"] == REMOVED
    assert kept[-1] == big
    assert len(kept) == len(messages)
    assert shorten(messages[:5]) == messages[:5]


# --- change of provider -----------------------------------------------------------


def test_another_provider_receives_the_former_exchanges(project: Project) -> None:
    requests: dict[str, list[AgentRequest]] = {"one": [], "two": []}

    class Agent:
        def __init__(self, key: str) -> None:
            self.key = self.name = key

        def available(self) -> bool:
            return True

        async def run(self, request: AgentRequest) -> Any:
            requests[self.key].append(request)
            yield SessionStarted(f"session of {self.key}")
            if request.prompt == "fail":
                raise InvalidInputError("{name} refused the API key.", name=self.name)
            yield TextDelta(f"answer of {self.key}", new_block=True)

    async def scenario() -> None:
        file = project.conversations_dir / "a.json"
        conversation = Conversation(project, file, lambda c: Agent(c.provider), lambda: "fr")
        for provider, text in (("one", "a"), ("one", "b"), ("two", "fail"), ("two", "c")):
            conversation.send(text, text, Choice(provider))
            while conversation.running:
                await asyncio.sleep(0.01)
        update = await anext(conversation.updates())
        assert update is not None
        errors = [i["text"] for i in update["items"] if i["role"] == "error"]
        assert errors == ["two a refusé la clé d'API."]

    asyncio.run(scenario())

    assert [r.session for r in requests["one"]] == [None, "session of one"]
    assert [r.session for r in requests["two"]] == [None, None]
    assert requests["two"][0].history == (
        "User: a\n\nAssistant: answer of one\n\nUser: b\n\nAssistant: answer of one"
    )


def test_claude_models_and_efforts_are_read() -> None:
    models = [
        {"value": "default", "resolvedModel": "o", "displayName": "Default"}
        | {"supportedEffortLevels": ["low", "max"]},
        {"value": "opus", "resolvedModel": "o", "displayName": "Opus", "description": "Hard work"},
        {"value": "old", "resolvedModel": "old", "displayName": "Old", "overflow": True},
    ]
    answer = {"models": models, "account": {"subscriptionType": "Pro"}, "claude_code_version": "2"}
    line = json.dumps({"type": "control_response", "response": {"response": answer}}).encode()

    catalog = parse_catalog(line)

    assert catalog is not None
    assert (catalog.version, catalog.account) == ("2", "Pro")
    assert [(m.id, m.name, m.efforts, m.older) for m in catalog.models] == [
        ("", "Opus", ("low", "max"), False),
        ("opus", "Opus", (), False),
        ("old", "Old", (), True),
    ]
    assert parse_catalog(b'{"type": "system"}') is None


def test_codex_models_and_efforts_are_read() -> None:
    listed = {"slug": "g", "display_name": "G", "visibility": "list"}
    listed |= {"supported_reasoning_levels": [{"effort": "low"}, {"effort": "high"}]}
    output = json.dumps({"models": [listed, {"slug": "h", "visibility": "hide"}]}).encode()

    assert [(m.id, m.efforts) for m in parse_models(output)] == [
        ("", ("low", "high")),
        ("g", ("low", "high")),
    ]
    assert [m.id for m in parse_models(b"error")] == [""]


def test_choice_reaches_each_agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claude, "find_program", lambda *_: "/bin/agent")
    monkeypatch.setattr(codex, "find_program", lambda *_: "/bin/agent")
    options = {"model": "m", "effort": "high"}

    first = claude.ClaudeConnector(tmp_path, **options)._base_command()
    second = codex.CodexConnector(tmp_path, **options)._command(None, tools=False, image=False)
    third = OpenAIConnector(tmp_path, key="k", name="n", base_url="http://x", **options)._body([])

    assert first[-4:] == ["--model", "m", "--effort", "high"]
    assert 'model_reasoning_effort="high"' in second
    assert third == {"model": "m", "messages": [], "reasoning_effort": "high"}


def test_models_without_tools_are_left_out() -> None:
    def parse(**entry: Any) -> Any:
        return parse_model({"id": "a/b"} | entry)

    assert parse(supported_parameters=["reasoning"]) is None
    assert parse(supported_parameters=["tools"], name="B").efforts == ()
    assert parse().name == "a/b"


def test_catalog_is_kept_and_survives_a_failure(tmp_path: Path) -> None:
    class Agent:
        calls = 0

        def program(self) -> str | None:
            return None

        async def catalog(self) -> Catalog:
            self.calls += 1
            if self.calls > 1:
                raise InvalidInputError("The message is empty.")
            return Catalog([Model("a", efforts=("low",))], "1")

    async def scenario() -> None:
        agent: Any = Agent()
        provider = Provider(id="p", name="P", kind="codex")
        first = await Catalogs(tmp_path / "c.json").get(provider, agent)
        again = await Catalogs(tmp_path / "c.json").get(provider, agent)
        assert first == again
        assert agent.calls == 1
        with pytest.raises(InvalidInputError):
            await Catalogs(tmp_path / "c.json").get(provider, agent, refresh=True)
        moved = provider.model_copy(update={"command": "other"})
        with pytest.raises(InvalidInputError):
            await Catalogs(tmp_path / "c.json").get(moved, agent)

    asyncio.run(scenario())
