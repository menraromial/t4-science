"""Figure kept in memory in the sandbox, to draw each style edit at once."""

from __future__ import annotations

import json
import select
import subprocess
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from t4science.children import CHILDREN, kill
from t4science.errors import T4Error
from t4science.figures.sandbox import MAX_OUTPUT_CHARS, TIMEOUT_SECONDS, live_command
from t4science.project import Project

RENDER_SECONDS: Final = 60
IDLE_SECONDS: Final = 180
LOG: Final = "log.txt"

Key = tuple[Path, str, str]


@dataclass(frozen=True)
class Request:
    """Changes to draw. `code` is the script without them, `key` is its state and its settings."""

    project: Project
    directory: Path
    key: Key
    code: str
    style: dict[str, Any]
    full: bool
    collect: Callable[[Path], None]


class LiveError(T4Error):
    """The script or an edit failed. The message is the output of the script."""


class _Process:
    """A script that ran once, ready to redraw its figure."""

    def __init__(self, project: Project, directory: Path, key: Key) -> None:
        self.key = key
        self._staging = tempfile.TemporaryDirectory(prefix=".live-", dir=directory)
        self.out = Path(self._staging.name)
        self._popen = CHILDREN.start(
            live_command(project, directory, self.out),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

    @property
    def alive(self) -> bool:
        return self._popen.poll() is None

    def start(self, code: str) -> None:
        """Run the script, whose figure then waits for its changes."""
        self._send({"code": code})
        self._read(TIMEOUT_SECONDS)

    def render(self, style: dict[str, Any], *, full: bool) -> None:
        self._send({"style": style, "full": full})
        self._read(RENDER_SECONDS)

    def _send(self, request: dict[str, Any]) -> None:
        if self._popen.stdin is None:
            raise RuntimeError("Missing subprocess input")
        try:
            self._popen.stdin.write(json.dumps(request).encode() + b"\n")
            self._popen.stdin.flush()
        except BrokenPipeError as error:
            raise LiveError("The drawing process stopped.") from error

    def _read(self, timeout: float) -> None:
        if self._popen.stdout is None:
            raise RuntimeError("Missing subprocess output")
        ready, _, _ = select.select([self._popen.stdout], [], [], timeout)
        if not ready:
            self.kill()
            raise LiveError("Stopped after {seconds} s.", seconds=int(timeout))
        line = self._popen.stdout.readline()
        try:
            succeeded = json.loads(line)["ok"]
        except (json.JSONDecodeError, KeyError, TypeError):
            self.kill()
            succeeded = False
        if succeeded is not True:
            detail = self._log() or line.decode(errors="replace")
            raise LiveError(detail or "The drawing process stopped.")

    def _log(self) -> str:
        try:
            text = (self.out / LOG).read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return ""
        return text[-MAX_OUTPUT_CHARS:]

    def kill(self) -> None:
        if self.alive:
            kill(self._popen)
        self._popen.wait()

    def close(self) -> None:
        self.kill()
        for stream in (self._popen.stdin, self._popen.stdout):
            if stream is not None:
                stream.close()
        self._staging.cleanup()


class LiveFigures:
    """A single figure in memory at a time, the one the user is editing.

    Everything goes through one lasting thread: bubblewrap stops the script when the thread that
    started it ends.
    """

    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live")
        self._current: _Process | None = None
        self._idle: threading.Timer | None = None

    def render(self, request: Request) -> None:
        """Redraw the figure, then hand the output folder to `request.collect`."""
        self._executor.submit(self._render, request).result()

    def _render(self, request: Request) -> None:
        if self._idle is not None:
            self._idle.cancel()
        current = self._current
        if current is None or current.key != request.key or not current.alive:
            self._close()
            current = self._current = _Process(request.project, request.directory, request.key)
            current.start(request.code)
        current.render(request.style, full=request.full)
        # in this thread: another request could otherwise delete the folder during the collection
        request.collect(current.out)
        self._idle = threading.Timer(IDLE_SECONDS, self.close)
        self._idle.daemon = True
        self._idle.start()

    def _close(self) -> None:
        if self._idle is not None:
            self._idle.cancel()
        if self._current is not None:
            self._current.close()
            self._current = None

    def close(self) -> None:
        """Free the memory. The next edit will run the script again."""
        self._executor.submit(self._close).result()
