"""The `t4` command, started as the desktop application does."""

from __future__ import annotations

import http.cookiejar
import os
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from t4science.children import Children
from t4science.errors import BusyError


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


def test_ctrl_c_stops_at_once_even_with_a_page_open(tmp_path: Path) -> None:
    environment = os.environ | {
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
    }
    errors = tmp_path / "errors.txt"
    with (
        errors.open("wb") as log,
        subprocess.Popen(
            [sys.executable, "-m", "t4science.cli", "--no-browser", "--port", "0"],
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
            env=environment,
        ) as server,
    ):
        assert server.stdout is not None
        try:
            url = server.stdout.readline().split()[-1]
            jar = urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
            browser = urllib.request.build_opener(jar)
            _open(browser, url)
            with browser.open(url.split("/api/")[0] + "/api/events", timeout=20) as page:
                assert page.readline().startswith(b"data: ")
                server.send_signal(signal.SIGINT)
                server.wait(timeout=15)
        finally:
            server.kill()
    assert server.returncode == 0
    assert errors.read_text() == ""


def _open(browser: urllib.request.OpenerDirector, url: str) -> None:
    for _ in range(100):
        try:
            browser.open(url, timeout=5).close()
        except urllib.error.HTTPError:  # the server answers, the web pages may not be built
            return
        except urllib.error.URLError:
            time.sleep(0.1)
        else:
            return


def test_closing_stops_a_running_program_and_refuses_the_next_one() -> None:
    children = Children()
    assert children.run(["sh", "-c", "echo done; exit 3"], 10) == (3, "done\n")
    assert children.run(["sh", "-c", "echo slow; sleep 30"], 0.5) == (None, "slow\n")

    timer = threading.Timer(0.3, children.stop)
    timer.start()
    start = time.monotonic()
    with pytest.raises(BusyError):
        children.run(["sh", "-c", "sleep 30"], 60)
    assert time.monotonic() - start < 10
    with pytest.raises(BusyError):
        children.start(["true"])
