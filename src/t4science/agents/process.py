"""Life of the command of an agent: start, lines of output, end."""

from __future__ import annotations

import asyncio
import os
import shutil
import signal
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Final

from t4science.errors import InvalidInputError

LINE_LIMIT: Final = 32 * 1024 * 1024
ERROR_TAIL: Final = 600
# an installer adds its folder to the PATH of the next terminals, not to the one of this application
INSTALLED_IN: Final = ("~/.local/bin", "~/.kimi-code/bin")


def agent_environment(extra: Mapping[str, str]) -> dict[str, str]:
    """Environment of an agent, without the variables of a surrounding Claude Code session."""
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    return inherited | dict(extra)


def find_program(name: str, environment: Mapping[str, str]) -> str | None:
    """Path of a program, in the PATH given to the agent or where an installer has just put it."""
    places = [environment.get("PATH", os.defpath), *map(os.path.expanduser, INSTALLED_IN)]
    return shutil.which(os.path.expanduser(name), path=os.pathsep.join(places))


class AgentProcess:
    """Running command that talks through lines."""

    def __init__(self, process: asyncio.subprocess.Process) -> None:
        if process.stdin is None or process.stdout is None or process.stderr is None:
            raise RuntimeError("The streams of the subprocess are missing")
        self._process = process
        self._stdin = process.stdin
        self._stdout = process.stdout
        self._errors = asyncio.create_task(process.stderr.read())

    async def write(self, data: bytes) -> None:
        with suppress(BrokenPipeError, ConnectionResetError):
            self._stdin.write(data)
            await self._stdin.drain()

    def close_input(self) -> None:
        self._stdin.close()

    async def lines(self) -> AsyncIterator[bytes]:
        async for line in self._stdout:
            yield line

    async def finish(self) -> tuple[int, str]:
        """Exit code, and end of the error output."""
        code = await self._process.wait()
        detail = (await self._errors).decode(errors="replace").strip()
        return code, detail[-ERROR_TAIL:]

    async def kill(self) -> None:
        if self._process.returncode is None:
            with suppress(ProcessLookupError):
                os.killpg(self._process.pid, signal.SIGTERM)
            try:
                await asyncio.wait_for(self._process.wait(), 3)
            except TimeoutError:
                with suppress(ProcessLookupError):
                    os.killpg(self._process.pid, signal.SIGKILL)
                await self._process.wait()
        self._errors.cancel()


@asynccontextmanager
async def spawn(
    command: list[str], cwd: Path, environment: Mapping[str, str]
) -> AsyncIterator[AgentProcess]:
    """Start a command and stop it, with its children, at the end of the block."""
    cwd.mkdir(parents=True, exist_ok=True)
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=cwd,
            env=environment,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=LINE_LIMIT,
            start_new_session=True,
        )
    except OSError as error:
        raise InvalidInputError("{name} cannot be started.", name=command[0]) from error
    agent = AgentProcess(process)
    try:
        yield agent
    finally:
        await agent.kill()
