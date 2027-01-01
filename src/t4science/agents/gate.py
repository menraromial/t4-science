"""Questions of the tools to the application, which alone knows what the user allows.

The tool server of an agent is another process. For anything outside the project it asks through a
Unix socket: one connection, one question and one answer, each on a line of JSON.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any, Final

from t4science.errors import InvalidInputError, T4Error

USER_SECONDS: Final = 600  # time left to the user for an answer
SEARCH_SECONDS: Final = 75
MAX_LINE: Final = 4_000_000

Question = dict[str, Any]
Answer = Callable[[Question], Awaitable[str]]


class Gate:
    """Side of the tools. Without a socket, nothing outside the project is allowed."""

    def __init__(self, path: str = "", patience: float = USER_SECONDS) -> None:
        self._path = path
        self._patience = patience

    def ask(self, kind: str, target: str, **more: Any) -> str:
        """Wait for the answer. Raises if the user refuses."""
        if not self._path:
            raise InvalidInputError("This needs the agreement of the user, who cannot be asked.")
        question = {"kind": kind, "target": target, "patience": self._patience} | more
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as link:
                link.connect(self._path)
                link.sendall(json.dumps(question).encode() + b"\n")
                with link.makefile("rb") as stream:
                    answer = json.loads(stream.readline(MAX_LINE) or b"{}")
        except (OSError, ValueError) as error:
            raise InvalidInputError("The application does not answer.") from error
        if not answer.get("ok"):
            raise InvalidInputError(str(answer.get("text") or "The user did not allow it."))
        return str(answer.get("text", ""))


@asynccontextmanager
async def served(answer: Answer) -> AsyncIterator[str]:
    """Socket where `answer` handles the questions. Leaving drops those still waiting."""

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            question = json.loads(await reader.readline())
            try:
                reply = {"ok": True, "text": await answer(question)}
            except T4Error as error:
                reply = {"ok": False, "text": str(error)}
            writer.write(json.dumps(reply).encode() + b"\n")
            await writer.drain()
        except (ValueError, ConnectionError):
            pass  # the agent has been stopped
        finally:
            writer.close()

    with tempfile.TemporaryDirectory(prefix="t4-") as folder:
        path = Path(folder, "gate.sock")
        tasks: set[asyncio.Task[None]] = set()

        def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            task = asyncio.create_task(serve(reader, writer))
            tasks.add(task)
            task.add_done_callback(tasks.discard)

        server = await asyncio.start_unix_server(accept, path=path, limit=MAX_LINE)
        os.chmod(path, 0o600)
        try:
            yield str(path)
        finally:
            server.close()
            for task in list(tasks):
                task.cancel()
            with suppress(asyncio.CancelledError):
                await asyncio.gather(*tasks, return_exceptions=True)
