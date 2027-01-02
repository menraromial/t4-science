"""Claude Code connector: drives the installed `claude` command, with its existing sign-in.

The agent is started without any built-in tool (`--tools ""`) and without the configuration of the
user. It only has the tools of `t4science.mcp_server`.
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
from collections.abc import AsyncIterator, Mapping
from pathlib import Path
from typing import Any, Final

from t4science.agents.base import (
    AgentEvent,
    AgentFailed,
    AgentRequest,
    Catalog,
    Model,
    SessionStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from t4science.agents.confine import tool_arguments
from t4science.agents.process import agent_environment, find_program, spawn
from t4science.agents.prompt import SEARCH_PROMPT, SYSTEM_PROMPT
from t4science.errors import InvalidInputError

SERVER: Final = "t4"
TOOL_PREFIX: Final = f"mcp__{SERVER}__"
CATALOG_SECONDS: Final = 30
# the user may take time to answer a request of a tool
TOOL_PATIENCE: Final = {"MCP_TOOL_TIMEOUT": str(900_000)}


def _user_message(request: AgentRequest) -> bytes:
    text = request.prompt if request.session else request.opening_prompt()
    content: list[dict[str, Any]] = [{"type": "text", "text": text}]
    if request.image_png is not None:
        encoded = base64.b64encode(request.image_png).decode()
        source = {"type": "base64", "media_type": "image/png", "data": encoded}
        content.insert(0, {"type": "image", "source": source})
    message = {"type": "user", "message": {"role": "user", "content": content}}
    return json.dumps(message).encode() + b"\n"


def parse_line(line: bytes) -> list[AgentEvent]:
    """Translate a line of the JSON stream of Claude Code."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return []
    match event.get("type"):
        case "system" if event.get("subtype") == "init":
            return [SessionStarted(event["session_id"])]
        case "stream_event":
            return _parse_stream(event["event"])
        case "assistant":
            return [
                ToolStarted(b["id"], b["name"].removeprefix(TOOL_PREFIX), b.get("input") or {})
                for b in event["message"]["content"]
                if b.get("type") == "tool_use"
            ]
        case "user":
            content = event["message"]["content"]
            blocks = content if isinstance(content, list) else []
            return [
                ToolFinished(b["tool_use_id"], not b.get("is_error", False))
                for b in blocks
                if b.get("type") == "tool_result"
            ]
        case "result" if event.get("is_error"):
            reason = event.get("result") or "; ".join(map(str, event.get("errors") or []))
            return [AgentFailed(str(reason or event.get("subtype") or "error"))]
    return []


def _parse_stream(event: dict[str, Any]) -> list[AgentEvent]:
    if event["type"] == "content_block_start" and event["content_block"]["type"] == "text":
        return [TextDelta("", new_block=True)]
    if event["type"] == "content_block_delta" and event["delta"]["type"] == "text_delta":
        return [TextDelta(event["delta"]["text"])]
    return []


def parse_catalog(line: bytes) -> Catalog | None:
    """Catalog in the answer to the initialisation, or None for another line."""
    try:
        event = json.loads(line)
        answer = event["response"]["response"]
        found = answer["models"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return None
    names = {m.get("resolvedModel"): m["displayName"] for m in found if m["value"] != "default"}
    models = [
        Model(
            id="" if m["value"] == "default" else m["value"],
            name=names.get(m.get("resolvedModel"), "")
            if m["value"] == "default"
            else m["displayName"],
            description="" if m["value"] == "default" else str(m.get("description", "")),
            efforts=tuple(m.get("supportedEffortLevels") or ()),
            older=bool(m.get("overflow")),
        )
        for m in found
    ]
    account = answer.get("account") or {}
    version = str(answer.get("claude_code_version", ""))
    return Catalog(models, version, str(account.get("subscriptionType") or ""))


class ClaudeConnector:
    """Starts one `claude -p` per request and resumes the same session."""

    searches = True

    def __init__(
        self,
        work_dir: Path,
        *,
        key: str = "claude",
        name: str = "Claude Code",
        program: str = "claude",
        model: str = "",
        effort: str = "",
        environment: Mapping[str, str] | None = None,
    ) -> None:
        self.key = key
        self.name = name
        self._work_dir = work_dir
        self._program = program
        self._model = model
        self._effort = effort
        self._environment = agent_environment(environment or {})

    def available(self) -> bool:
        return self.program() is not None

    def program(self) -> str | None:
        return find_program(self._program, self._environment)

    def _base_command(self, tools: str = "") -> list[str]:
        program = self.program()
        if program is None:
            raise InvalidInputError("{name} is not installed on this machine.", name=self.name)
        command = [program, "-p", "--tools", tools, "--strict-mcp-config", "--setting-sources", ""]
        command += ["--model", self._model] if self._model else []
        return [*command, "--effort", self._effort] if self._effort else command

    def _command(self, request: AgentRequest) -> list[str]:
        server = {
            "command": sys.executable,
            "args": tool_arguments(request.project_root, request.gate),
        }
        command = [
            *self._base_command(),
            "--verbose",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--include-partial-messages",
            "--allowedTools",
            f"mcp__{SERVER}",
            "--mcp-config",
            json.dumps({"mcpServers": {SERVER: server}}),
            "--system-prompt",
            SYSTEM_PROMPT,
            "--system-prompt-snapshot",
            "off",
        ]
        return [*command, "--resume", request.session] if request.session else command

    async def catalog(self) -> Catalog:
        """Models and version, given by the first exchange of the protocol of the command."""
        question = {
            "type": "control_request",
            "request_id": "1",
            "request": {"subtype": "initialize"},
        }
        command = [*self._base_command(), "--verbose", "--input-format", "stream-json"]
        command += ["--output-format", "stream-json", "--no-session-persistence"]
        async with (
            asyncio.timeout(CATALOG_SECONDS),
            spawn(command, self._work_dir, self._environment) as process,
        ):
            await process.write(json.dumps(question).encode() + b"\n")
            process.close_input()
            async for line in process.lines():
                if catalog := parse_catalog(line):
                    return catalog
        return Catalog()

    async def check(self) -> None:
        await self._ask(self._base_command(), "Answer with the single word OK.")

    async def search(self, query: str) -> str:
        """Search of Claude Code, which is its only tool here."""
        command = [*self._base_command("WebSearch"), "--allowedTools", "WebSearch"]
        return await self._ask([*command, "--system-prompt", SEARCH_PROMPT], query)

    async def _ask(self, command: list[str], text: str) -> str:
        """Answer to a single question, which leaves no session."""
        command = [*command, "--output-format", "json", "--no-session-persistence"]
        async with spawn(command, self._work_dir, self._environment) as process:
            await process.write(text.encode())
            process.close_input()
            output = b"".join([line async for line in process.lines()])
            code, detail = await process.finish()
        try:
            answer = json.loads(output)
        except json.JSONDecodeError:
            answer = {}
        if code != 0 or answer.get("is_error"):
            reason = str(answer.get("result") or detail or code)
            raise InvalidInputError("{name} answered: {detail}", name=self.name, detail=reason)
        return str(answer.get("result") or "")

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        """Handle a request and give the events as they come."""
        failed = False
        environment = self._environment | TOOL_PATIENCE
        async with spawn(self._command(request), self._work_dir, environment) as process:
            await process.write(_user_message(request))
            process.close_input()
            async for line in process.lines():
                for event in parse_line(line):
                    failed = failed or isinstance(event, AgentFailed)
                    yield event
            code, detail = await process.finish()
            if code != 0 and not failed:
                yield stopped(self.name, code, detail)


def stopped(name: str, code: int, detail: str) -> AgentFailed:
    """Error of an agent that ended by itself."""
    if detail:
        return AgentFailed("{name} answered: {detail}", {"name": name, "detail": detail})
    return AgentFailed("{name} stopped (code {code}).", {"name": name, "code": code})
