"""Versions of the agents installed on this machine, and their update when the user asks for it.

The publisher of the agent gives the number of its latest version. The agent updates itself, with
its own command, since it alone knows how it was installed.
"""

from __future__ import annotations

import asyncio
import json
import os
import platform
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import httpx

from t4science.agents.process import agent_environment, spawn
from t4science.errors import BusyError, InvalidInputError

ASK_SECONDS: Final = 10
VERSION_SECONDS: Final = 20
UPDATE_SECONDS: Final = 15 * 60
MAX_AGE_SECONDS: Final = 3600
DETAIL_LENGTH: Final = 400
NUMBER: Final = re.compile(r"\d+(?:\.\d+)+")
TERMINAL_CODES: Final = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def _npm(package: str) -> str:
    return f"https://registry.npmjs.org/-/package/{package}/dist-tags"


def _antigravity() -> str:
    machine = "arm64" if platform.machine().lower() in {"arm64", "aarch64"} else "amd64"
    system = "darwin" if sys.platform == "darwin" else "linux"
    host = "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app"
    return f"{host}/manifests/{system}_{machine}.json"


@dataclass(frozen=True)
class Publisher:
    """Where the latest version is told, and the arguments of the command that install it."""

    page: str
    action: tuple[str, ...] = ("update",)


# the agents whose documentation gives a command to update them, by name of program
PUBLISHERS: Final = {
    "claude": Publisher(_npm("@anthropic-ai/claude-code")),
    "codex": Publisher(_npm("@openai/codex")),
    "agy": Publisher(_antigravity()),
    "copilot": Publisher(_npm("@github/copilot")),
    "auggie": Publisher(_npm("@augmentcode/auggie"), ("upgrade",)),
    "kimi": Publisher(_npm("@moonshot-ai/kimi-code"), ("upgrade", "--yes")),
}


@dataclass(frozen=True)
class Versions:
    """Version of an agent and the one its publisher offers. Empty when it is not known."""

    installed: str = ""
    latest: str = ""
    newer: bool = False


def stamp(program: str | None) -> str:
    """Changes when the program is replaced, without starting it."""
    if program is None:
        return ""
    try:
        real = Path(program).resolve(strict=True)
        found = real.stat()
    except OSError:
        return ""
    return f"{real} {found.st_size} {found.st_mtime_ns}"


def is_newer(latest: str, installed: str) -> bool:
    """Compare two versions by their numbers."""

    def numbers(version: str) -> list[int]:
        return [int(n) for n in version.split(".")]

    return bool(latest and installed) and numbers(latest) > numbers(installed)


def _first_number(text: str) -> str:
    found = NUMBER.search(text)
    return found[0] if found else ""


def _channel(name: str) -> str:
    """Channel of the releases that the user follows, which Claude Code lets them choose."""
    if name != "claude":
        return "latest"
    folder = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    try:
        settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
        return "stable" if settings["autoUpdatesChannel"] == "stable" else "latest"
    except (OSError, ValueError, KeyError, TypeError):
        return "latest"


class Upgrades:
    """Compares the agents with what their publishers offer, and updates them one at a time."""

    def __init__(self, work_dir: Path, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._work_dir = work_dir
        self._transport = transport
        self._published: dict[str, tuple[float, dict[str, Any]]] = {}
        self._busy: set[str] = set()

    async def versions(self, program: str | None) -> Versions:
        """Versions of an agent. Without an answer of the publisher, nothing newer is told."""
        name = _name(program)
        if program is None or name not in PUBLISHERS:
            return Versions()
        installed, latest = await asyncio.gather(self._installed(program), self._latest(name))
        return Versions(installed, latest, is_newer(latest, installed))

    async def update(self, program: str | None, agent: str) -> Versions:
        """Let an agent update itself. Raises T4Error if its version stays the same."""
        name = _name(program)
        if program is None or name not in PUBLISHERS:
            raise InvalidInputError("{name} cannot be updated from here.", name=agent)
        if name in self._busy:
            raise BusyError("{name} is already being updated.", name=agent)
        self._busy.add(name)
        try:
            before = await self.versions(program)
            line = [program, *PUBLISHERS[name].action]
            code, said = await self._run(line, UPDATE_SECONDS)
            after = await self.versions(program)
        except TimeoutError as error:
            raise InvalidInputError("{name} did not answer.", name=agent) from error
        finally:
            self._busy.discard(name)
        if code != 0 or (after.newer and after.installed == before.installed):
            detail = said[-DETAIL_LENGTH:] or str(code)
            raise InvalidInputError(
                "{name} could not be updated: {detail}", name=agent, detail=detail
            )
        return after

    async def _installed(self, program: str) -> str:
        try:
            _, said = await self._run([program, "--version"], VERSION_SECONDS)
        except (TimeoutError, InvalidInputError):
            return ""
        return _first_number(said)

    async def _latest(self, name: str) -> str:
        page = PUBLISHERS[name].page
        asked, answer = self._published.get(page, (0.0, {}))
        if time.monotonic() - asked > MAX_AGE_SECONDS or not answer:
            try:
                async with httpx.AsyncClient(
                    transport=self._transport, timeout=ASK_SECONDS
                ) as client:
                    response = await client.get(page)
                response.raise_for_status()
                answer = dict(response.json())
            except (httpx.HTTPError, ValueError, TypeError):
                return ""
            self._published[page] = (time.monotonic(), answer)
        told = answer.get(_channel(name)) or answer.get("latest") or answer.get("version")
        return _first_number(str(told or ""))

    async def _run(self, command: list[str], seconds: float) -> tuple[int, str]:
        """Exit code and text of a command, the errors last."""
        async with (
            asyncio.timeout(seconds),
            spawn(command, self._work_dir, agent_environment({})) as process,
        ):
            process.close_input()
            output = b"".join([line async for line in process.lines()])
            code, errors = await process.finish()
        text = f"{output.decode(errors='replace')}\n{errors}"
        return code, TERMINAL_CODES.sub("", text).strip()


def _name(program: str | None) -> str:
    return Path(program).name if program else ""
