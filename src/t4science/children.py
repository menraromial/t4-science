"""Programs started in a sandbox, all stopped at once when the application closes."""

from __future__ import annotations

import os
import signal
import subprocess
import threading
from typing import Any, Final

from t4science.errors import BusyError


class Children:
    """Running programs. Once stopped, no other one can start."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: set[subprocess.Popen[Any]] = set()
        self._stopping = False

    def start(self, command: list[str], **options: Any) -> subprocess.Popen[Any]:
        """Start a program in a process group of its own."""
        with self._lock:
            self._refuse_if_stopping()
            self._running = {p for p in self._running if p.poll() is None}
            process = subprocess.Popen(command, start_new_session=True, **options)
            self._running.add(process)
        return process

    def run(self, command: list[str], seconds: float) -> tuple[int | None, str]:
        """Exit code and combined output. There is no code when the program was too long."""
        process = self.start(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            errors="replace",
        )
        code = None
        try:
            output, _ = process.communicate(timeout=seconds)
            code = process.returncode
        except subprocess.TimeoutExpired:
            kill(process)
            output, _ = process.communicate()
        with self._lock:
            self._running.discard(process)
            # the result of a program stopped halfway must not be kept as if it had failed
            self._refuse_if_stopping()
        return code, output

    def stop(self) -> None:
        """Stop every program, and refuse the next ones."""
        with self._lock:
            self._stopping = True
            for process in self._running:
                if process.poll() is None:
                    kill(process)

    def _refuse_if_stopping(self) -> None:
        if self._stopping:
            raise BusyError("T4 Science is closing.")


def kill(process: subprocess.Popen[Any]) -> None:
    """Kill a program with those it started."""
    os.killpg(process.pid, signal.SIGKILL)


CHILDREN: Final = Children()
