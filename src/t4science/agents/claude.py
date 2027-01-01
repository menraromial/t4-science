"""Connecteur Claude Code : pilote la commande `claude` installée, avec sa connexion existante.

L'agent est lancé sans aucun outil intégré (`--tools ""`) et sans la configuration de
l'utilisateur. Il ne dispose que des outils de `t4science.mcp_server`.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import signal
import sys
from collections.abc import AsyncIterator
from contextlib import suppress
from pathlib import Path
from typing import Any, Final

from t4science.agents.base import (
    AgentEvent,
    AgentFailed,
    AgentRequest,
    SessionStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from t4science.agents.prompt import SYSTEM_PROMPT

SERVER: Final = "t4"
TOOL_PREFIX: Final = f"mcp__{SERVER}__"
LINE_LIMIT: Final = 32 * 1024 * 1024
ERROR_TAIL: Final = 600


def _environment() -> dict[str, str]:
    """Environnement sans les variables d'une éventuelle session Claude Code englobante."""
    return {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}


def _user_message(request: AgentRequest) -> bytes:
    content: list[dict[str, Any]] = [{"type": "text", "text": request.prompt}]
    if request.image_png is not None:
        encoded = base64.b64encode(request.image_png).decode()
        source = {"type": "base64", "media_type": "image/png", "data": encoded}
        content.insert(0, {"type": "image", "source": source})
    message = {"type": "user", "message": {"role": "user", "content": content}}
    return json.dumps(message).encode() + b"\n"


def parse_line(line: bytes) -> list[AgentEvent]:
    """Traduit une ligne du flux JSON de Claude Code."""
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
            return [AgentFailed(str(event.get("result") or event.get("subtype") or "Erreur"))]
    return []


def _parse_stream(event: dict[str, Any]) -> list[AgentEvent]:
    if event["type"] == "content_block_start" and event["content_block"]["type"] == "text":
        return [TextDelta("", new_block=True)]
    if event["type"] == "content_block_delta" and event["delta"]["type"] == "text_delta":
        return [TextDelta(event["delta"]["text"])]
    return []


class ClaudeConnector:
    """Lance une exécution de `claude -p` par demande, en reprenant la même session."""

    name = "Claude Code"

    def __init__(self, work_dir: Path) -> None:
        self._work_dir = work_dir

    def available(self) -> bool:
        return shutil.which("claude") is not None

    def _command(self, request: AgentRequest) -> list[str]:
        server = {
            "command": sys.executable,
            "args": ["-m", "t4science.mcp_server", "--projet", request.project_root],
        }
        command = [
            "claude",
            "-p",
            "--verbose",
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
            "--include-partial-messages",
            "--tools",
            "",
            "--allowedTools",
            f"mcp__{SERVER}",
            "--strict-mcp-config",
            "--mcp-config",
            json.dumps({"mcpServers": {SERVER: server}}),
            "--setting-sources",
            "",
            "--system-prompt",
            SYSTEM_PROMPT,
            "--system-prompt-snapshot",
            "off",
        ]
        return [*command, "--resume", request.session] if request.session else command

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        """Traite une demande et rend les événements au fil de l'eau."""
        self._work_dir.mkdir(parents=True, exist_ok=True)
        process = await asyncio.create_subprocess_exec(
            *self._command(request),
            cwd=self._work_dir,
            env=_environment(),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=LINE_LIMIT,
            start_new_session=True,
        )
        if process.stdin is None or process.stdout is None or process.stderr is None:
            raise RuntimeError("Flux du sous-processus absents")
        errors = asyncio.create_task(process.stderr.read())
        failed = False
        try:
            with suppress(BrokenPipeError, ConnectionResetError):
                process.stdin.write(_user_message(request))
                await process.stdin.drain()
            process.stdin.close()
            async for line in process.stdout:
                for event in parse_line(line):
                    failed = failed or isinstance(event, AgentFailed)
                    yield event
            code = await process.wait()
            detail = (await errors).decode(errors="replace").strip()
            if code != 0 and not failed:
                yield AgentFailed(detail[-ERROR_TAIL:] or f"Claude Code s'est arrêté (code {code})")
        finally:
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGTERM)
                await process.wait()
            errors.cancel()
