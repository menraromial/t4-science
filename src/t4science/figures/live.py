"""Figure gardée en mémoire dans le bac à sable, pour voir chaque retouche sans tout recalculer."""

from __future__ import annotations

import json
import os
import select
import signal
import subprocess
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from t4science.errors import T4Error
from t4science.figures.sandbox import MAX_OUTPUT_CHARS, TIMEOUT_SECONDS, live_command
from t4science.project import Project

RENDER_SECONDS: Final = 60
IDLE_SECONDS: Final = 600
JOURNAL: Final = "journal.txt"

Key = tuple[Path, str, str]


@dataclass(frozen=True)
class Request:
    """Une retouche à dessiner. `key` identifie le script et ses réglages."""

    project: Project
    directory: Path
    key: Key
    style: dict[str, Any]
    full: bool
    collect: Callable[[Path], None]


class LiveError(T4Error):
    """Le script ou une retouche a échoué ; le message est la sortie du script."""


class _Process:
    """Un script exécuté une fois, prêt à redessiner sa figure."""

    def __init__(self, project: Project, directory: Path, key: Key) -> None:
        self.key = key
        self._staging = tempfile.TemporaryDirectory(prefix=".atelier-", dir=directory)
        self.out = Path(self._staging.name)
        self._popen = subprocess.Popen(
            live_command(project, directory, self.out),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    @property
    def alive(self) -> bool:
        return self._popen.poll() is None

    def wait_ready(self) -> None:
        self._read(TIMEOUT_SECONDS)

    def render(self, style: dict[str, Any], *, full: bool) -> None:
        if self._popen.stdin is None:
            raise RuntimeError("Entrée du sous-processus absente")
        try:
            self._popen.stdin.write(json.dumps({"style": style, "complet": full}).encode() + b"\n")
            self._popen.stdin.flush()
        except BrokenPipeError as error:
            raise LiveError("L'atelier de retouche s'est arrêté.") from error
        self._read(RENDER_SECONDS)

    def _read(self, timeout: float) -> None:
        if self._popen.stdout is None:
            raise RuntimeError("Sortie du sous-processus absente")
        ready, _, _ = select.select([self._popen.stdout], [], [], timeout)
        if not ready:
            self.kill()
            raise LiveError(f"Arrêt après {timeout:.0f} s.")
        line = self._popen.stdout.readline()
        try:
            succeeded = json.loads(line)["ok"]
        except (json.JSONDecodeError, KeyError, TypeError):
            self.kill()
            succeeded = False
        if succeeded is not True:
            raise LiveError(self._journal() or line.decode(errors="replace") or "Atelier arrêté.")

    def _journal(self) -> str:
        try:
            text = (self.out / JOURNAL).read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return ""
        return text[-MAX_OUTPUT_CHARS:]

    def kill(self) -> None:
        if self.alive:
            os.killpg(self._popen.pid, signal.SIGKILL)
        self._popen.wait()

    def close(self) -> None:
        self.kill()
        for stream in (self._popen.stdin, self._popen.stdout):
            if stream is not None:
                stream.close()
        self._staging.cleanup()


class LiveFigures:
    """Une seule figure en mémoire à la fois, celle que l'utilisateur retouche.

    Tout passe par un fil d'exécution unique et durable : bubblewrap arrête le script quand le fil
    qui l'a lancé se termine.
    """

    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="atelier")
        self._current: _Process | None = None
        self._idle: threading.Timer | None = None

    def render(self, request: Request) -> None:
        """Redessine la figure, puis confie le dossier produit à `request.collect`."""
        self._executor.submit(self._render, request).result()

    def _render(self, request: Request) -> None:
        if self._idle is not None:
            self._idle.cancel()
        current = self._current
        if current is None or current.key != request.key or not current.alive:
            self._close()
            current = self._current = _Process(request.project, request.directory, request.key)
            current.wait_ready()
        current.render(request.style, full=request.full)
        # dans ce fil : une autre demande pourrait sinon effacer le dossier pendant la collecte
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
        """Libère la mémoire ; la prochaine retouche relancera le script."""
        self._executor.submit(self._close).result()
