"""Commande `t4` : lance le serveur local et ouvre le navigateur."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import socket
import threading
import webbrowser
from pathlib import Path
from typing import Final

import uvicorn

from t4science.agents.claude import ClaudeConnector
from t4science.api.app import create_app
from t4science.errors import T4Error
from t4science.workspace import Workspace

DEFAULT_PORT: Final = 4747
WEB_DIR: Final = Path(__file__).resolve().parent / "web_dist"


def _directory(variable: str, fallback: str) -> Path:
    return Path(os.environ.get(variable) or Path.home() / fallback) / "t4-science"


def _free_port(wanted: int) -> int:
    """Le port voulu, ou un port libre s'il est déjà pris."""
    with socket.socket() as probe:
        # sans cette option, une relance juste après un arrêt changerait de port
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", wanted))
        except OSError:
            probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def main() -> None:
    """Point d'entrée de la commande `t4`."""
    parser = argparse.ArgumentParser(prog="t4", description="Figures de recherche assistées par IA")
    parser.add_argument("dossier", nargs="?", help="dossier de données à ouvrir")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--sans-navigateur", action="store_true")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")

    agent_dir = _directory("XDG_DATA_HOME", ".local/share") / "agent"
    workspace = Workspace(
        _directory("XDG_CONFIG_HOME", ".config"), lambda: ClaudeConnector(agent_dir)
    )
    if options.dossier:
        try:
            asyncio.run(workspace.open(options.dossier))
        except T4Error as error:
            parser.error(str(error))
    port = _free_port(options.port)
    url = f"http://127.0.0.1:{port}"
    print(f"T4 Science : {url}  (Ctrl+C pour arrêter)", flush=True)
    if not options.sans_navigateur:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(
        create_app(workspace, WEB_DIR),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=2,
    )
