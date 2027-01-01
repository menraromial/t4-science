"""The `t4` command, started as the desktop application does."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def test_the_server_stops_when_the_desktop_application_disappears(tmp_path: Path) -> None:
    command = [sys.executable, "-m", "t4science.cli", "--no-browser", "--stop-with-input"]
    environment = os.environ | {
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    with subprocess.Popen(
        [*command, "--port", "0"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=environment,
    ) as server:
        assert server.stdin is not None
        assert server.stdout is not None
        try:
            assert b"/api/login?token=" in server.stdout.readline()
            assert server.poll() is None
            server.stdin.close()
            server.wait(timeout=15)
        finally:
            server.kill()
