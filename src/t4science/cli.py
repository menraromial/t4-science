"""The `t4` command: starts the local server and opens the browser."""

from __future__ import annotations

import argparse
import logging
import os
import re
import secrets
import signal
import socket
import sys
import threading
import webbrowser
from contextlib import suppress
from pathlib import Path
from typing import Final

import uvicorn

from t4science import __version__
from t4science.api.app import create_app
from t4science.children import CHILDREN
from t4science.errors import T4Error
from t4science.files import write_atomic
from t4science.workspace import Workspace

DEFAULT_PORT: Final = 4747
WEB_DIR: Final = Path(__file__).resolve().parent / "web_dist"


def _directory(variable: str, fallback: str) -> Path:
    return Path(os.environ.get(variable) or Path.home() / fallback) / "t4-science"


def _free_port(wanted: int) -> int:
    """The wanted port, or a free one if it is already taken."""
    with socket.socket() as probe:
        # without this option, a restart right after a stop would change the port
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", wanted))
        except OSError:
            probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _token(config_dir: Path) -> str:
    """Secret shared with the browser. It is kept, so that a bookmark still works tomorrow."""
    file = config_dir / "token"
    try:
        found = file.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        found = ""
    if re.fullmatch(r"[\w-]{40,}", found):
        return found
    config_dir.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    write_atomic(file, token, mode=0o600)
    return token


def _stop_with_input() -> None:
    """Stop when the standard input closes, which also happens when the parent process crashes."""
    while sys.stdin.buffer.read(1024):
        pass
    os.kill(os.getpid(), signal.SIGTERM)


class _Server(uvicorn.Server):
    """Server that does not wait for the open pages, nor for what runs in a sandbox."""

    def __init__(self, config: uvicorn.Config, workspace: Workspace) -> None:
        super().__init__(config)
        self._workspace = workspace

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self._workspace.closing.set()
        CHILDREN.stop()
        await super().shutdown(sockets)


def main() -> None:
    """Entry point of the `t4` command."""
    parser = argparse.ArgumentParser(prog="t4", description="AI assisted figures for research")
    parser.add_argument("folder", nargs="?", help="data folder to open")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="only print the address")
    parser.add_argument(
        "--stop-with-input", action="store_true", help="stop when the standard input closes"
    )
    parser.add_argument("--version", action="version", version=f"T4 Science {__version__}")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # it tells each request

    config_dir = _directory("XDG_CONFIG_HOME", ".config")
    workspace = Workspace(config_dir, _directory("XDG_DATA_HOME", ".local/share"))
    project = ""
    if options.folder:
        try:
            project = workspace.add([Path(options.folder)]).id
        except T4Error as error:
            parser.error(error.localized(workspace.settings.load().language))
    token = _token(config_dir)
    port = _free_port(options.port)
    url = f"http://127.0.0.1:{port}/api/login?token={token}"
    if project:
        url += f"&project={project}"
    print(f"T4 Science: {url}\n(Ctrl+C to stop)", flush=True)
    if not options.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    if options.stop_with_input:
        threading.Thread(target=_stop_with_input, daemon=True).start()
    config = uvicorn.Config(
        create_app(workspace, WEB_DIR, token),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=2,
    )
    server = _Server(config, workspace)
    with suppress(KeyboardInterrupt):  # raised again by uvicorn once it has stopped
        server.run()
    if not server.started:
        sys.exit(1)


if __name__ == "__main__":
    main()
