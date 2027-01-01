"""Files that the application downloads when the user asks for them."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import httpx

from t4science.errors import BusyError, InvalidInputError

TIMEOUT: Final = httpx.Timeout(20, read=300)


@dataclass(frozen=True)
class Remote:
    """A file to download, which is always the same."""

    url: str
    size: int
    sha256: str


class Download:
    """Downloads one file at a time and checks it. `progress` is empty when nothing is going on."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._task: asyncio.Task[None] | None = None
        self.progress: dict[str, Any] = {}

    def start(
        self, name: str, file: Remote, path: Path, finish: Callable[[Path, Path], object]
    ) -> None:
        """Start a download. `finish` turns the checked file into `path`."""
        if self._task is not None and not self._task.done():
            raise BusyError("A download is already running.")
        self.progress = {"model": name, "received": 0, "size": file.size}
        self._task = asyncio.create_task(self._fetch(name, file, path, finish))

    async def cancel(self) -> None:
        """Stop the download."""
        if self._task is not None:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    async def _fetch(
        self, name: str, file: Remote, path: Path, finish: Callable[[Path, Path], object]
    ) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{path.name}.part")
        digest = hashlib.sha256()
        error = ""
        try:
            async with (
                httpx.AsyncClient(
                    timeout=TIMEOUT, follow_redirects=True, transport=self._transport
                ) as client,
                client.stream("GET", file.url) as response,
            ):
                response.raise_for_status()
                with part.open("wb") as stream:
                    async for chunk in response.aiter_bytes(1 << 20):
                        stream.write(chunk)
                        digest.update(chunk)
                        self.progress["received"] += len(chunk)
            if digest.hexdigest() != file.sha256:
                error = "The downloaded file is damaged."
            else:
                finish(part, path)
        except (httpx.HTTPError, OSError, InvalidInputError) as problem:
            error = str(problem) or type(problem).__name__
        finally:
            part.unlink(missing_ok=True)
            self.progress = {"model": name, "error": error} if error else {}
