"""Versions of the installed agents, their update, and the lists of models that follow."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx
import pytest

from t4science.agents.base import Catalog, Model
from t4science.catalogs import Catalogs
from t4science.errors import BusyError, InvalidInputError
from t4science.settings import Provider
from t4science.upgrades import Upgrades, is_newer, stamp

# an agent that writes its own new version, as the real ones do
AGENT = """\
#!/bin/sh
here=$(dirname "$0")
case "$1" in
  --version) echo "agent $(cat "$here/version")" ;;
  update) {update} ;;
esac
"""


def _agent(folder: Path, name: str, update: str) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "version").write_text("1.9.0")
    program = folder / name
    program.write_text(AGENT.replace("{update}", update))
    program.chmod(0o755)
    return str(program)


def _upgrades(folder: Path, answer: Any, status: int = 200) -> Upgrades:
    transport = httpx.MockTransport(lambda _: httpx.Response(status, json=answer))
    return Upgrades(folder / "work", transport)


def test_versions_are_compared_by_their_numbers() -> None:
    assert is_newer("1.10.0", "1.9.3")
    assert not is_newer("1.9.3", "1.10.0")
    assert not is_newer("1.9.3", "1.9.3")
    assert not is_newer("", "1.9.3")
    assert not is_newer("1.9.3", "")


def test_an_agent_updates_itself_when_asked(tmp_path: Path) -> None:
    program = _agent(tmp_path, "codex", 'echo 1.10.0 > "$here/version"')
    upgrades = _upgrades(tmp_path, {"latest": "1.10.0"})

    before = asyncio.run(upgrades.versions(program))
    assert (before.installed, before.latest, before.newer) == ("1.9.0", "1.10.0", True)

    after = asyncio.run(upgrades.update(program, "Codex"))
    assert (after.installed, after.newer) == ("1.10.0", False)


@pytest.mark.parametrize("update", ["echo no right to write >&2; exit 1", "echo use apt instead"])
def test_an_update_that_changes_nothing_is_told(tmp_path: Path, update: str) -> None:
    program = _agent(tmp_path, "codex", update)
    with pytest.raises(InvalidInputError, match=r"no right to write|use apt instead"):
        asyncio.run(_upgrades(tmp_path, {"latest": "1.10.0"}).update(program, "Codex"))


def test_two_updates_of_an_agent_do_not_overlap(tmp_path: Path) -> None:
    program = _agent(tmp_path, "codex", 'sleep 0.3; echo 1.10.0 > "$here/version"')
    upgrades = _upgrades(tmp_path, {"latest": "1.10.0"})

    async def scenario() -> None:
        first = asyncio.create_task(upgrades.update(program, "Codex"))
        await asyncio.sleep(0.05)
        with pytest.raises(BusyError):
            await upgrades.update(program, "Codex")
        assert (await first).installed == "1.10.0"

    asyncio.run(scenario())


def test_unknown_agents_and_silent_publishers_offer_nothing(tmp_path: Path) -> None:
    other = _agent(tmp_path, "my-agent", "true")
    known = _agent(tmp_path, "codex", "true")

    assert not asyncio.run(_upgrades(tmp_path, {"latest": "9.0"}).versions(other)).latest
    assert not asyncio.run(_upgrades(tmp_path, {"latest": "9.0"}).versions(None)).latest
    silent = asyncio.run(_upgrades(tmp_path, {}, status=503).versions(known))
    assert (silent.installed, silent.latest, silent.newer) == ("1.9.0", "", False)
    with pytest.raises(InvalidInputError, match="cannot be updated from here"):
        asyncio.run(_upgrades(tmp_path, {}).update(other, "Mine"))


def test_the_stable_channel_of_claude_is_followed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    program = _agent(tmp_path, "claude", "true")
    upgrades = _upgrades(tmp_path, {"latest": "1.10.0", "stable": "1.9.0"})

    assert asyncio.run(upgrades.versions(program)).newer
    (tmp_path / "settings.json").write_text('{"autoUpdatesChannel": "stable"}')
    assert not asyncio.run(upgrades.versions(program)).newer


def test_a_new_version_of_an_agent_renews_its_models(tmp_path: Path) -> None:
    program = tmp_path / "current"
    for version in ("1", "2"):
        (tmp_path / version).write_text(version)
    program.symlink_to(tmp_path / "1")

    class Agent:
        calls = 0

        def program(self) -> str | None:
            return str(program)

        async def catalog(self) -> Catalog:
            self.calls += 1
            return Catalog([Model(f"model-{self.calls}")], str(self.calls))

    async def scenario() -> None:
        agent: Any = Agent()
        catalogs = Catalogs(tmp_path / "c.json")
        provider = Provider(id="p", name="P", kind="codex")
        for _ in range(2):
            assert (await catalogs.get(provider, agent)).models[0].id == "model-1"
        program.unlink()
        program.symlink_to(tmp_path / "2")
        assert (await catalogs.get(provider, agent)).models[0].id == "model-2"

    asyncio.run(scenario())
    assert stamp(None) == stamp(str(tmp_path / "missing")) == ""
