"""Sign-in to the providers, with simulated commands, agent, browser and server."""

from __future__ import annotations

import asyncio
import json
import shlex
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from t4science import signin
from t4science.agents import browser, openrouter
from t4science.agents.acp import sign_in_methods
from t4science.api.app import create_app
from t4science.settings import Secrets
from t4science.workspace import Workspace

# A command that signs in like Codex: its page calls it back. Like Claude Code, it takes a code.
COMMAND = f"""#!{sys.executable}
import json, os, subprocess, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

folder = os.environ.get("CLAUDE_CONFIG_DIR") or os.environ.get("CODEX_HOME")
state = Path(folder, "token") if folder else Path(os.environ["TEST_STATE"])
words = sys.argv[1:]
if "logout" in words:
    state.unlink()
    sys.exit()
if "status" in words:
    if words[0] == "auth":
        print(json.dumps({{"loggedIn": state.exists(), "email": "someone@example.org"}}))
    else:
        print("Logged in using ChatGPT" if state.exists() else "Not logged in")
    sys.exit(0 if state.exists() else 1)
if words[0] == "auth":
    subprocess.run(["xdg-open", "https://example.org/sign-in"])
    print("\\x1b[1mIf the browser did not open, visit:\\x1b[0m", file=sys.stderr)
    print("https://example.org/other", file=sys.stderr, flush=True)
    good = sys.stdin.readline() == "good-code\\n"
else:
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers()
        def log_message(self, *words): pass
    server = HTTPServer(("127.0.0.1", 0), Page)
    subprocess.run([os.environ["BROWSER"], f"http://127.0.0.1:{{server.server_port}}/callback"])
    server.handle_request()
    good = True
if not good:
    sys.exit("Invalid code")
state.touch()
"""

DRAFT = {"name": "Codex", "kind": "codex", "env": {"TEST_STATE": None}}

ACP_AGENT = r"""
import json, subprocess, sys, time
for line in sys.stdin:
    m = json.loads(line)
    answer = {"protocolVersion": 1, "authMethods": [{"id": "web", "name": "Log in with browser"}]}
    if m["method"] == "authenticate":
        # like Antigravity, whose own page leads to the one of Google
        for page in (m["params"]["methodId"], "next"):
            subprocess.run(["xdg-open", "https://example.org/" + page])
            time.sleep(0.4)
        answer = {}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": answer}), flush=True)
"""


@pytest.fixture
def pages(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Addresses opened by the application, which visits the local ones like a browser."""
    opened: list[str] = []

    def visit(address: str) -> None:
        opened.append(address)
        if urlsplit(address).hostname == "127.0.0.1":
            urllib.request.urlopen(address, timeout=5).close()  # noqa: S310

    monkeypatch.setattr(browser, "open_page", visit)
    return opened


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    found = Workspace(tmp_path / "config", tmp_path / "data")
    program = tmp_path / "agent"
    program.write_text(COMMAND, encoding="utf-8")
    program.chmod(0o700)
    secrets = Secrets(env={"TEST_STATE": str(tmp_path / "signed-in")})
    for kind in ("claude", "codex"):
        found.settings.replace(kind, {"name": kind, "kind": kind, "command": str(program)}, secrets)
    return found


@pytest.fixture
def client(workspace: Workspace) -> Iterator[TestClient]:
    with TestClient(create_app(workspace), headers={"X-T4": "1"}) as found:
        yield found


def _start(client: TestClient, way: str, **target: str) -> None:
    assert client.post("/api/sign-in", json={"way": way} | target).status_code == 202


def _wait(client: TestClient, key: str = "state", value: Any = "done") -> dict[str, Any]:
    """View of the sign-in once it has `value`. A failure is never waited for."""
    view: dict[str, Any] = {}
    for _ in range(200):
        view = client.get("/api/sign-in").json()
        if view[key] == value or view["state"] == "failed":
            break
        time.sleep(0.05)
    assert view[key] == value, view
    return view


def test_command_receives_the_answer_of_the_browser(client: TestClient, pages: list[str]) -> None:
    access = client.get("/api/sign-in/access", params={"provider": "codex"}).json()
    assert (access["ways"], access["signed_in"]) == ([{"id": "chatgpt", "name": ""}], False)

    _start(client, "chatgpt", provider="codex")
    view = _wait(client)

    assert pages == [view["url"]]
    access = client.get("/api/sign-in/access", params={"provider": "codex"}).json()
    assert access["signed_in"] is True


def test_code_is_passed_to_the_command(client: TestClient, pages: list[str]) -> None:
    _start(client, "claude-plan", provider="claude")
    _wait(client, "url", "https://example.org/sign-in")
    view = _wait(client, "other_url", "https://example.org/other")
    assert view["asks_code"]
    assert client.post("/api/sign-in/code", json={"code": "a\nb"}).status_code == 422
    client.post("/api/sign-in/code", json={"code": " good-code "})
    _wait(client)

    assert pages == ["https://example.org/sign-in"]
    access = client.get("/api/sign-in/access", params={"provider": "claude"}).json()
    assert (access["signed_in"], access["account"]) == (True, "someone@example.org")
    assert client.post("/api/sign-in/code", json={"code": "late"}).status_code == 422


def test_removing_a_provider_deletes_its_account_only(
    client: TestClient, pages: list[str], tmp_path: Path
) -> None:
    def access() -> tuple[bool, bool]:
        found = client.get("/api/sign-in/access", params={"provider": "codex"}).json()
        return found["signed_in"], found["own"]

    def accounts() -> int:
        return len(list((tmp_path / "data" / "accounts").glob("*/token")))

    machine = tmp_path / "signed-in"
    machine.touch()
    assert access() == (True, False)
    for _ in range(2):  # the second account takes the place of the first one
        _start(client, "chatgpt", provider="codex")
        _wait(client)
        assert (access(), accounts()) == ((True, True), 1)
    client.put("/api/providers/codex", json=DRAFT | {"command": str(tmp_path / "agent")})
    assert access() == (True, True)  # the form does not know the account, and keeps it

    (own,) = (tmp_path / "data" / "accounts").iterdir()
    (own / "locked").mkdir()
    (own / "locked" / "file").touch()
    (own / "locked").chmod(0o500)  # Mistral Vibe protects some of its folders
    client.delete("/api/providers/codex")
    assert list((tmp_path / "data" / "accounts").iterdir()) == []
    assert machine.exists()


def test_failed_sign_in_keeps_the_former_account(client: TestClient, pages: list[str]) -> None:
    def access() -> bool:
        params = {"provider": "claude"}
        return bool(client.get("/api/sign-in/access", params=params).json()["signed_in"])

    for code, state in (("good-code", "done"), ("wrong", "failed")):
        _start(client, "claude-plan", provider="claude")
        _wait(client, "asks_code", True)
        client.post("/api/sign-in/code", json={"code": code})
        _wait(client, "state", state)
        assert access()


def test_failures_are_explained(client: TestClient, pages: list[str]) -> None:
    client.put("/api/settings", json={"language": "fr"})
    _start(client, "claude-plan", provider="claude")
    _wait(client, "asks_code", True)
    client.post("/api/sign-in/code", json={"code": "wrong"})
    assert "Invalid code" in _wait(client, "state", "failed")["error"]

    _start(client, "other", provider="claude")
    assert "façon de se connecter" in _wait(client, "state", "failed")["error"]
    assert client.post("/api/sign-in", json={"way": "x", "preset": "none"}).status_code == 404


def test_cancel_stops_the_command(client: TestClient, pages: list[str], tmp_path: Path) -> None:
    _start(client, "claude-plan", provider="claude")
    _wait(client, "other_url", "https://example.org/other")
    assert client.delete("/api/sign-in").status_code == 204

    assert client.get("/api/sign-in").json() is None
    assert list((tmp_path / "data" / "agent").iterdir()) == []
    assert list((tmp_path / "data" / "accounts").iterdir()) == []


def test_sign_in_has_a_limit(
    client: TestClient, pages: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(signin, "LIMIT_SECONDS", 0.5)
    _start(client, "claude-plan", provider="claude")
    assert "in time" in _wait(client, "state", "failed")["error"]


def test_agent_opens_its_page_from_the_sandbox(
    client: TestClient, workspace: Workspace, pages: list[str]
) -> None:
    command = f"{shlex.quote(sys.executable)} -c {shlex.quote(ACP_AGENT)}"
    added = workspace.settings.add({"name": "A", "kind": "acp", "command": command}, Secrets())
    access = client.get("/api/sign-in/access", params={"provider": added.id}).json()
    assert access["ways"] == [{"id": "web", "name": "Log in with browser"}]
    assert access["signed_in"] is None

    _start(client, "web", provider=added.id)
    _wait(client)
    assert pages == ["https://example.org/web", "https://example.org/next"]
    access = client.get("/api/sign-in/access", params={"provider": added.id}).json()
    assert (access["signed_in"], access["own"]) == (True, True)


# like Kimi Code: a command of its own, installed in the folder where it keeps its sign-in
KIMI = f"""#!{sys.executable}
import subprocess, sys, time
from pathlib import Path

state = Path.home() / ".kimi-code"
if sys.argv[1:] != ["login", "--region", "global"]:
    sys.exit("unexpected words")
page = "https://example.org/device?user_code=AB12-CD34"
print("Opening browser:", page, file=sys.stderr)
print("or enter code: AB12-CD34", file=sys.stderr, flush=True)
subprocess.run(["xdg-open", page])
time.sleep(1)
try:
    (state / "bin" / "kimi").write_text("changed")
except OSError:
    (state / "token").write_text("signed in")
"""


def test_command_of_an_agent_signs_in_with_a_code(
    client: TestClient, pages: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    target = {"preset": "Kimi Code"}
    assert not client.get("/api/sign-in/access", params=target).json()["installed"]
    program = home / ".kimi-code" / "bin" / "kimi"  # its installer leaves the PATH as it is
    program.parent.mkdir(parents=True)
    program.write_text(KIMI, encoding="utf-8")
    program.chmod(0o700)

    access = client.get("/api/sign-in/access", params=target).json()
    assert [way["id"] for way in access["ways"]] == ["kimi-global", "kimi-china"]
    _start(client, "kimi-global", **target)
    _wait(client, "device_code", "AB12-CD34")
    _wait(client)

    assert pages == ["https://example.org/device?user_code=AB12-CD34"]
    (token,) = (tmp_path / "data" / "accounts").glob("*/.kimi-code/token")
    assert token.read_text(encoding="utf-8") == "signed in"
    assert not (home / ".kimi-code" / "token").exists()
    assert program.read_text(encoding="utf-8") == KIMI


def test_only_browser_methods_are_offered() -> None:
    methods = [
        {"id": "oauth-personal", "name": "Log in with Google"},
        {"id": "gemini-api-key", "name": "Use an API key"},
        {"id": "agent-platform", "name": "Gemini Enterprise Agent Platform"},
        {"id": "shell", "type": "terminal"},
        {"id": "opencode-login", "description": "Run `opencode auth login` in the terminal"},
        {"id": "copilot-login", "_meta": {"terminal-auth": {"command": "copilot"}}},
    ]
    assert sign_in_methods({"authMethods": methods}) == [("oauth-personal", "Log in with Google")]
    assert sign_in_methods({}) == []


# --- OpenRouter -------------------------------------------------------------------


@pytest.fixture
def key_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[dict[str, str]]]:
    received: list[dict[str, str]] = []

    class Keys(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append(body)
            self.send_response(200 if body["code"] == "abc" else 403)
            self.end_headers()
            self.wfile.write(b'{"key": "sk-or-secret"}')

        def log_message(self, *_: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Keys)
    Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(openrouter, "KEY_URL", f"http://127.0.0.1:{server.server_port}/keys")
    yield received
    server.shutdown()
    server.server_close()


def _asked(client: TestClient) -> dict[str, str]:
    for _ in range(100):
        if url := client.get("/api/sign-in").json()["url"]:
            return {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}
        time.sleep(0.02)
    raise AssertionError("no page")


def _call_back(asked: dict[str, str], query: str) -> int:
    address = asked["callback_url"].replace("localhost", "127.0.0.1")
    try:
        with urllib.request.urlopen(f"{address}?{query}", timeout=5) as page:  # noqa: S310
            return int(page.status)
    except urllib.error.HTTPError as error:
        return error.code


def test_openrouter_gives_a_key(
    client: TestClient, workspace: Workspace, pages: list[str], key_server: list[dict[str, str]]
) -> None:
    access = client.get("/api/sign-in/access", params={"preset": "OpenRouter"}).json()
    assert access["ways"] == [{"id": "openrouter", "name": ""}]

    _start(client, "openrouter", preset="OpenRouter")
    asked = _asked(client)
    assert _call_back(asked, "code=abc&state=forged") == 404
    assert key_server == []
    assert _call_back(asked, f"code=abc&state={asked['state']}") == 200

    assert _wait(client)["provider"] == "openrouter"
    assert workspace.settings.provider("openrouter").model == "openrouter/auto"
    assert workspace.settings.secrets("openrouter").api_key == "sk-or-secret"
    assert "sk-or-secret" not in client.get("/api/sign-in").text
    assert len(key_server[0]["code_verifier"]) >= 43


def test_openrouter_refusal_saves_nothing(
    client: TestClient, workspace: Workspace, pages: list[str], key_server: list[dict[str, str]]
) -> None:
    for answer in ("error=access_denied", "code=expired"):
        _start(client, "openrouter", preset="OpenRouter")
        asked = _asked(client)
        _call_back(asked, f"{answer}&state={asked['state']}")
        _wait(client, "state", "failed")
    assert len(workspace.settings.load().providers) == 2


def test_other_apis_have_no_sign_in(workspace: Workspace) -> None:
    access = asyncio.run(workspace.sign_ins.access("", "Groq"))
    assert (access.ways, access.signed_in) == ([], None)
