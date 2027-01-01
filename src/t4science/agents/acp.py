"""Connector for any agent that speaks the Agent Client Protocol on its standard input and output.

The agent runs in the sandbox of `confine`. Protocol: https://agentclientprotocol.com
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import shlex
from collections.abc import AsyncIterator, Iterable, Mapping
from contextlib import aclosing
from pathlib import Path
from typing import Any, Final

from t4science import __version__
from t4science.agents.base import (
    AgentEvent,
    AgentRequest,
    Catalog,
    Model,
    SessionStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from t4science.agents.browser import Opener
from t4science.agents.confine import INNER_DIR, TOOL_SERVER, confined, tool_socket
from t4science.agents.process import AgentProcess, agent_environment, find_program, spawn
from t4science.agents.prompt import SYSTEM_PROMPT
from t4science.errors import InvalidInputError, T4Error

PROTOCOL_VERSION: Final = 1
AUTHENTICATION_REQUIRED: Final = -32000
START_SECONDS: Final = 90
SIGN_IN_SECONDS: Final = 3600  # the caller gives up before
EFFORT: Final = "thought_level"
REFUSED_KINDS: Final = {"execute", "edit", "delete", "move", "fetch"}
TOOLS: Final = (
    "list_files",
    "describe_data",
    "view_sample",
    "kit_help",
    "read_model",
    "list_figures",
    "read_figure",
    "write_figure",
    "explain_figure",
    "view_figure",
)


class AcpError(T4Error):
    """Error answered by the agent."""

    def __init__(self, name: str, code: int, detail: str) -> None:
        self.code = code
        if code == AUTHENTICATION_REQUIRED:
            super().__init__(
                "{name} requires a sign-in or an API key: {detail}", name=name, detail=detail
            )
        else:
            super().__init__("{name} answered: {detail}", name=name, detail=detail)


def tool_name(update: Mapping[str, Any]) -> str:
    """Name of a tool of the application, which each agent decorates in its own way."""
    title = f"{update.get('name') or ''} {update.get('title') or ''}".strip()
    known = next((t for t in TOOLS if re.search(rf"(?<![a-z]){t}(?![a-z])", title)), None)
    return known or title[:80] or "tool"


def permission(params: Mapping[str, Any]) -> dict[str, Any]:
    """Answer to a permission request: the agent may not run commands or change files."""
    refused = (params.get("toolCall") or {}).get("kind") in REFUSED_KINDS
    wanted = ("reject_once", "reject_always") if refused else ("allow_once", "allow_always")
    for kind in wanted:
        for option in params.get("options") or []:
            if option.get("kind") == kind:
                return {"outcome": {"outcome": "selected", "optionId": option["optionId"]}}
    return {"outcome": {"outcome": "cancelled"}}


def parse_update(update: Mapping[str, Any], *, new_block: bool) -> list[AgentEvent]:
    """Translate a session update."""
    match update.get("sessionUpdate"):
        case "agent_message_chunk":
            content = update.get("content") or {}
            text = str(content.get("text", "")) if content.get("type") == "text" else ""
            return [TextDelta(text, new_block=new_block)] if text else []
        case "tool_call":
            arguments = update.get("rawInput")
            events: list[AgentEvent] = [
                ToolStarted(
                    update["toolCallId"],
                    tool_name(update),
                    arguments if isinstance(arguments, dict) else {},
                )
            ]
            return events + _finished(update)
        case "tool_call_update":
            return _finished(update)
    return []


def _finished(update: Mapping[str, Any]) -> list[AgentEvent]:
    status = update.get("status")
    if status in {"completed", "failed"}:
        return [ToolFinished(update["toolCallId"], status == "completed")]
    return []


class _Link:
    """JSON-RPC exchange with a started agent."""

    def __init__(self, name: str, process: AgentProcess) -> None:
        self._name = name
        self._process = process
        self._lines = process.lines()
        self._number = 0

    async def call(
        self, method: str, params: dict[str, Any]
    ) -> AsyncIterator[dict[str, Any] | tuple[dict[str, Any]]]:
        """Send a request. Gives the updates as they come, then the result alone in a tuple."""
        self._number += 1
        number = self._number
        await self._send({"id": number, "method": method, "params": params})
        async for line in self._lines:
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue  # some agents print plain text at startup
            if not isinstance(message, dict):
                continue
            if "method" in message:
                if "id" in message:
                    await self._answer(message)
                elif message["method"] == "session/update":
                    yield (message.get("params") or {}).get("update") or {}
            elif message.get("id") == number:
                if error := message.get("error"):
                    raise AcpError(self._name, int(error.get("code", 0)), _detail(error))
                yield (message.get("result") or {},)
                return
        code, detail = await self._process.finish()
        raise InvalidInputError(
            "{name} stopped (code {code}). {detail}", name=self._name, code=code, detail=detail
        )

    async def result(
        self, method: str, params: dict[str, Any], seconds: float = START_SECONDS
    ) -> dict[str, Any]:
        """Send a request and wait for its result. Updates are ignored."""
        try:
            async with (
                asyncio.timeout(seconds),
                aclosing(self.call(method, params)) as messages,  # type: ignore[type-var]
            ):
                async for message in messages:
                    if isinstance(message, tuple):
                        return message[0]
        except TimeoutError as error:
            raise InvalidInputError(
                "{name} did not answer. Is it an Agent Client Protocol command?", name=self._name
            ) from error
        return {}

    async def _answer(self, message: dict[str, Any]) -> None:
        if message["method"] == "session/request_permission":
            answer: dict[str, Any] = {"result": permission(message.get("params") or {})}
        else:
            answer = {"error": {"code": -32601, "message": "Method not found"}}
        await self._send({"id": message["id"]} | answer)

    async def _send(self, message: dict[str, Any]) -> None:
        await self._process.write(json.dumps({"jsonrpc": "2.0"} | message).encode() + b"\n")


def _detail(error: Mapping[str, Any]) -> str:
    data = error.get("data")
    extra = data.get("details") or data.get("message") if isinstance(data, dict) else data
    return " ".join(str(part) for part in (error.get("message"), extra) if part)[:600]


def _option(session: Mapping[str, Any], category: str) -> tuple[str, list[dict[str, Any]]]:
    """Identifier of a setting of the session, and the values it accepts."""
    for option in session.get("configOptions") or []:
        if category in {option.get("category"), option.get("id")}:
            values = []
            for entry in option.get("options") or []:
                values += [o for o in entry.get("options", [entry]) if "value" in o]
            return str(option["id"]), values
    return "", []


def parse_models(session: Mapping[str, Any]) -> list[Model]:
    """Models offered by a session, in the current form of the protocol or the former one."""
    efforts = tuple(str(o["value"]) for o in _option(session, EFFORT)[1])
    found = [
        (str(o["value"]), str(o.get("name") or o["value"]), str(o.get("description") or ""))
        for o in _option(session, "model")[1]
    ] or [
        (str(m["modelId"]), str(m.get("name") or m["modelId"]), str(m.get("description") or ""))
        for m in (session.get("models") or {}).get("availableModels") or []
    ]
    return [Model("", efforts=efforts), *(Model(i, n, d, efforts) for i, n, d in found)]


def sign_in_methods(started: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Identifier and name of the sign-ins that the agent does by itself, in a browser.

    Some need a terminal, and say so in their description only. Keys are typed in the settings.
    """
    found = []
    for method in started.get("authMethods") or []:
        identifier, name = str(method.get("id", "")), str(method.get("name") or method.get("id"))
        terminal = (
            method.get("type", "agent") != "agent"
            or "terminal-auth" in (method.get("_meta") or {})
            or "terminal" in str(method.get("description", "")).lower()
        )
        if identifier and not terminal and not re.search(r"key|vertex|gateway", identifier, re.I):
            found.append((identifier, name[:80]))
    return found


class AcpConnector:
    """Starts the command of the agent for each request and loads the same session."""

    def __init__(
        self,
        work_dir: Path,
        *,
        key: str,
        name: str,
        command: str,
        model: str = "",
        effort: str = "",
        writable: Iterable[str] = (),
        environment: Mapping[str, str] | None = None,
        account: Path | None = None,
    ) -> None:
        self.key = key
        self.name = name
        self._work_dir = work_dir
        self._command = command
        self._model = model
        self._effort = effort
        self._writable = list(writable)
        self._account = account  # holds the folders of the agent in place of the home folder
        self._environment = agent_environment(environment or {})

    def _program(self) -> list[str] | None:
        try:
            words = shlex.split(self._command)
        except ValueError:
            return None
        found = find_program(words[0], self._environment) if words else None
        return [found, *words[1:]] if found else None

    def available(self) -> bool:
        return self._program() is not None

    def _confined(self, hidden: Iterable[Path], socket: Path | None, *shared: Path) -> list[str]:
        command = self._program()
        if command is None:
            raise InvalidInputError("{name} is not installed on this machine.", name=self.name)
        folders = [Path(p).expanduser() for p in self._writable]
        home = Path.home()
        for folder in folders:
            if not folder.resolve().is_relative_to(home) or folder.resolve() == home:
                raise InvalidInputError(
                    "The agent can only write to folders inside your home folder."
                )
        kept_in = {}
        if self._account is not None:
            places = (f.resolve().relative_to(home.resolve()) for f in folders)
            kept_in = {f: self._account / p for f, p in zip(folders, places, strict=True)}
        return confined(
            command,
            hidden=hidden,
            writable=[*folders, *shared],
            socket=socket,
            kept_in=kept_in,
        )

    async def _start(self, link: _Link) -> dict[str, Any]:
        return await link.result(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "clientCapabilities": {
                    "fs": {"readTextFile": False, "writeTextFile": False},
                    "terminal": False,
                },
                "clientInfo": {"name": "t4-science", "title": "T4 Science", "version": __version__},
            },
        )

    async def sign_in_methods(self) -> list[tuple[str, str]]:
        """Ways to sign in that the agent offers."""
        line = self._confined([self._work_dir], None)
        async with spawn(line, self._work_dir, self._environment) as process:
            return sign_in_methods(await self._start(_Link(self.name, process)))

    async def sign_in(self, method: str, browser: Opener) -> None:
        """Let the agent open its page and wait for the user."""
        line = self._confined([self._work_dir], None, browser.folder)
        environment = browser.environment(self._environment)
        async with spawn(line, self._work_dir, environment) as process:
            link = _Link(self.name, process)
            await self._start(link)
            await link.result("authenticate", {"methodId": method}, SIGN_IN_SECONDS)

    async def check(self) -> None:
        """Nothing more than `catalog`, which already starts the agent."""

    async def catalog(self) -> Catalog:
        """Start the agent and open an empty session, which lists the models."""
        line = self._confined([self._work_dir], None)
        async with spawn(line, self._work_dir, self._environment) as process:
            link = _Link(self.name, process)
            started = await self._start(link)
            session = await link.result("session/new", {"cwd": INNER_DIR, "mcpServers": []})
        version = str((started.get("agentInfo") or {}).get("version") or "")
        return Catalog(parse_models(session), version)

    async def _session(
        self, link: _Link, request: AgentRequest, *, can_load: bool
    ) -> tuple[str, bool]:
        """Identifier of the session, and whether it is a new one."""
        server = {
            "name": "t4",
            "command": TOOL_SERVER[0],
            "args": list(TOOL_SERVER[1:]),
            "env": [],
        }
        place = {"cwd": INNER_DIR, "mcpServers": [server]}
        session: dict[str, Any] | None = None
        identifier = request.session or ""
        if identifier and can_load:
            try:
                session = await link.result("session/load", {"sessionId": identifier} | place)
            except AcpError as error:
                if error.code == AUTHENTICATION_REQUIRED:
                    raise
        new = session is None
        if session is None:
            session = await link.result("session/new", place)
            identifier = str(session["sessionId"])
        for category, value in (("model", self._model), (EFFORT, self._effort)):
            option, _ = _option(session, category)
            if value and option:
                await link.result(
                    "session/set_config_option",
                    {"sessionId": identifier, "configId": option, "value": value},
                )
            elif value and category == "model" and session.get("models"):
                await link.result("session/set_model", {"sessionId": identifier, "modelId": value})
        return identifier, new

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        """Handle a request and give the events as they come."""
        async with tool_socket(request.project_root) as socket:
            folders = (request.project_root, *request.other_folders)
            line = self._confined(map(Path, folders), socket)
            async with spawn(line, self._work_dir, self._environment) as process:
                link = _Link(self.name, process)
                abilities = (await self._start(link)).get("agentCapabilities") or {}
                can_load = bool(abilities.get("loadSession"))
                session, new = await self._session(link, request, can_load=can_load)
                yield SessionStarted(session)
                text = request.opening_prompt(SYSTEM_PROMPT) if new else request.prompt
                prompt: list[dict[str, Any]] = [{"type": "text", "text": text}]
                if request.image_png and (abilities.get("promptCapabilities") or {}).get("image"):
                    encoded = base64.b64encode(request.image_png).decode()
                    prompt.append({"type": "image", "mimeType": "image/png", "data": encoded})
                new_block = True
                call = link.call("session/prompt", {"sessionId": session, "prompt": prompt})
                async with aclosing(call) as messages:  # type: ignore[type-var]
                    async for message in messages:
                        if isinstance(message, tuple):
                            break
                        for event in parse_update(message, new_block=new_block):
                            new_block = not isinstance(event, TextDelta)
                            yield event
