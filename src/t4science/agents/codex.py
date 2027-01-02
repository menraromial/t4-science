"""Codex connector: drives the installed `codex exec` command, with its existing sign-in.

The shell, the web and the other tools of Codex are switched off, and its configuration is ignored.
It runs in the sandbox of `confine`, where the project does not exist.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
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
from t4science.agents.claude import CATALOG_SECONDS, stopped
from t4science.agents.confine import TOOL_SERVER, confined, tool_socket
from t4science.agents.process import agent_environment, find_program, spawn
from t4science.agents.prompt import SEARCH_PROMPT, SYSTEM_PROMPT
from t4science.errors import InvalidInputError

DISABLED: Final = (
    "shell_tool",
    "unified_exec",
    "apps",
    "browser_use",
    "browser_use_external",
    "computer_use",
    "image_generation",
    "multi_agent",
    "plugins",
    "memories",
    "goals",
)
INNER_IMAGE: Final = "/tmp/t4-figure.png"  # noqa: S108  # private /tmp of the sandbox


def parse_line(line: bytes) -> list[AgentEvent]:
    """Translate a line of the JSON output of `codex exec`."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return []
    kind = event.get("type")
    item = event.get("item") or {}
    if kind == "thread.started":
        return [SessionStarted(event["thread_id"])]
    if kind == "turn.failed":
        return [AgentFailed(_reason(event.get("error")))]
    if item.get("type") == "agent_message" and kind == "item.completed":
        return [TextDelta(str(item.get("text", "")), new_block=True)]
    if item.get("type") == "mcp_tool_call":
        if kind == "item.started":
            arguments = item.get("arguments")
            return [
                ToolStarted(
                    item["id"],
                    str(item.get("tool", "")),
                    arguments if isinstance(arguments, dict) else {},
                )
            ]
        if kind == "item.completed":
            refused = (item.get("result") or {}).get("is_error", False)
            return [ToolFinished(item["id"], item.get("status") != "failed" and not refused)]
    return []


def _reason(error: Any) -> str:
    """Message of an error, which Codex may wrap in the JSON answer of the server."""
    text = str(error.get("message", "") if isinstance(error, dict) else error or "")
    try:
        detail = json.loads(text)["error"]["message"]
    except (ValueError, KeyError, TypeError):
        return text or "error"
    return str(detail)


def parse_models(output: bytes) -> list[Model]:
    """Models of the JSON catalog, after the default one."""
    try:
        found = [m for m in json.loads(output)["models"] if m.get("visibility") == "list"]
    except (ValueError, KeyError, TypeError):
        found = []
    models = [
        Model(
            id=str(m["slug"]),
            name=str(m.get("display_name") or m["slug"]),
            description=str(m.get("description") or ""),
            efforts=tuple(str(e["effort"]) for e in m.get("supported_reasoning_levels") or []),
        )
        for m in found
    ]
    efforts = models[0].efforts if models else ("low", "medium", "high")
    return [Model("", efforts=efforts), *models]


class CodexConnector:
    """Starts one `codex exec` per request and resumes the same thread."""

    searches = True

    def __init__(
        self,
        work_dir: Path,
        *,
        key: str = "codex",
        name: str = "Codex",
        program: str = "codex",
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

    def _command(
        self, session: str | None, *, tools: bool, image: bool, search: bool = False
    ) -> list[str]:
        program = self.program()
        if program is None:
            raise InvalidInputError("{name} is not installed on this machine.", name=self.name)
        options = ["--json", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check"]
        options += ["--web-search", "live" if search else "disabled"]
        for feature in DISABLED:
            options += ["--disable", feature]
        settings: dict[str, Any] = {
            "sandbox_mode": "read-only",
            "approval_policy": "never",
            "developer_instructions": SEARCH_PROMPT if search else SYSTEM_PROMPT,
        }
        if tools:
            settings |= {
                "mcp_servers.t4.command": TOOL_SERVER[0],
                "mcp_servers.t4.args": list(TOOL_SERVER[1:]),
                "mcp_servers.t4.required": True,
                "mcp_servers.t4.tool_timeout_sec": 900,
                "mcp_servers.t4.default_tools_approval_mode": "approve",
            }
        for key, value in settings.items():
            # a JSON string, list, number or boolean is also valid TOML
            options += ["-c", f"{key}={json.dumps(value, ensure_ascii=False)}"]
        if self._model:
            options += ["-m", self._model]
        if self._effort:
            options += ["-c", f"model_reasoning_effort={json.dumps(self._effort)}"]
        if image:
            options += ["-i", INNER_IMAGE]
        action = ["resume", session] if session else []
        return [program, "exec", *action, *options, "-"]

    def _confined(
        self, command: list[str], hidden: list[str], socket: Path | None, image: Path | None
    ) -> list[str]:
        state = Path(self._environment.get("CODEX_HOME") or Path.home() / ".codex")
        shown = {INNER_IMAGE: image} if image is not None else {}
        places = map(Path, hidden)
        return confined(command, hidden=places, writable=[state], socket=socket, shown=shown)

    async def check(self) -> None:
        await self._ask("Answer with the single word OK.", search=False)

    async def search(self, query: str) -> str:
        """Search of Codex, which has no other tool here."""
        return await self._ask(query, search=True)

    async def _ask(self, text: str, *, search: bool) -> str:
        """Answer to a single question, which leaves no session."""
        command = self._command(None, tools=False, image=False, search=search)
        command.insert(2, "--ephemeral")
        line = self._confined(command, [str(self._work_dir)], None, None)
        answered: list[str] = []
        async with spawn(line, self._work_dir, self._environment) as process:
            await process.write(text.encode())
            process.close_input()
            async for output in process.lines():
                for event in parse_line(output):
                    if isinstance(event, TextDelta):
                        answered.append(event.text)
                    if isinstance(event, AgentFailed):
                        raise InvalidInputError(
                            "{name} answered: {detail}", name=self.name, detail=event.message
                        )
            code, detail = await process.finish()
        if code != 0 or not answered:
            raise InvalidInputError(
                "{name} answered: {detail}", name=self.name, detail=detail or code
            )
        return answered[-1]

    async def catalog(self) -> Catalog:
        """Models listed by the command for the signed-in account."""
        program = self.program()
        if program is None:
            raise InvalidInputError("{name} is not installed on this machine.", name=self.name)
        models = parse_models(await self._output([program, "debug", "models"]))
        version = (await self._output([program, "--version"])).decode(errors="replace")
        return Catalog(models, version.strip().rpartition(" ")[2])

    async def _output(self, command: list[str]) -> bytes:
        async with (
            asyncio.timeout(CATALOG_SECONDS),
            spawn(command, self._work_dir, self._environment) as process,
        ):
            process.close_input()
            return b"".join([line async for line in process.lines()])

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        """Handle a request and give the events as they come."""
        text = request.prompt if request.session else request.opening_prompt()
        failed = False
        with tempfile.TemporaryDirectory(prefix="t4-") as folder:
            image = Path(folder, "figure.png") if request.image_png is not None else None
            if image is not None and request.image_png is not None:
                image.write_bytes(request.image_png)
            command = self._command(request.session, tools=True, image=image is not None)
            async with tool_socket(request.project_root, request.gate) as socket:
                hidden = [request.project_root, *request.other_folders]
                line = self._confined(command, hidden, socket, image)
                async with spawn(line, self._work_dir, self._environment) as process:
                    await process.write(text.encode())
                    process.close_input()
                    async for output in process.lines():
                        for event in parse_line(output):
                            failed = failed or isinstance(event, AgentFailed)
                            yield event
                    code, detail = await process.finish()
                    if code != 0 and not failed:
                        yield stopped(self.name, code, detail)
