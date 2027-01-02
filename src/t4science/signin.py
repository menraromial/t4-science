"""Sign-in to a provider in the browser.

The command of the provider does the sign-in and keeps its result, as it does in a terminal: the
application reads neither a password nor a token. OpenRouter is the exception, since its sign-in is
made to give a key to an application.

A sign-in made here has its own folder. The one of the machine, which a terminal and other
applications use, is never changed. Removing a provider also deletes the sign-in made for it.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from secrets import token_hex
from typing import Any, Final
from urllib.parse import urlsplit

from t4science.agents import browser, openrouter
from t4science.agents.acp import AcpConnector
from t4science.agents.base import AgentConnector
from t4science.agents.process import agent_environment, find_program, spawn
from t4science.agents.providers import PRESETS, account_folder, provider_environment
from t4science.errors import InvalidInputError, NotFoundError, T4Error
from t4science.i18n import translate
from t4science.settings import Provider, Secrets, SettingsStore, validated

logger = logging.getLogger(__name__)

LIMIT_SECONDS: Final = 600
STATUS_SECONDS: Final = 20
WATCH_SECONDS: Final = 0.2
# the program reads and writes on two streams; only one is followed here
MERGED: Final = ("/bin/sh", "-c", 'exec "$@" 2>&1', "sh")
COLOURS: Final = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
DEVICE_CODE: Final = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4,5}\b")

# arguments of the commands that sign in, for each way offered
COMMANDS: Final[dict[str, dict[str, tuple[str, ...]]]] = {
    "claude": {
        "claude-plan": ("auth", "login", "--claudeai"),
        "claude-console": ("auth", "login", "--console"),
    },
    "codex": {"chatgpt": ("login",)},
}
STATUS: Final = {"claude": ("auth", "status"), "codex": ("login", "status")}
LOGOUT: Final = {"claude": ("auth", "logout"), "codex": ("logout",)}


@dataclass(frozen=True)
class Way:
    """A way to sign in. The interface knows the names of the usual ones."""

    id: str
    name: str = ""


@dataclass(frozen=True)
class Access:
    """What is known of the access to a provider. `signed_in` is None when it cannot be told.

    `own`: the sign-in belongs to the application, and not to the machine.
    """

    installed: bool
    ways: list[Way]
    signed_in: bool | None = None
    account: str = ""
    own: bool = False


@dataclass
class Attempt:
    """A sign-in, as it is shown to the user."""

    provider: str
    state: str = "waiting"  # then done or failed
    url: str = ""
    other_url: str = ""  # page that gives a code to paste
    asks_code: bool = False
    device_code: str = ""
    error: T4Error | None = None


def _delete(folder: Path) -> None:
    """Delete a folder, with the parts that an agent has made read-only, as Mistral Vibe does."""
    for place, _, _ in folder.walk():
        with suppress(OSError):
            place.chmod(0o700)
    shutil.rmtree(folder, ignore_errors=True)


class SignIns:
    """Runs one sign-in at a time."""

    def __init__(
        self,
        work_dir: Path,
        store: SettingsStore,
        connect: Callable[[Provider, Secrets], AgentConnector],
    ) -> None:
        self._work_dir = work_dir
        self._store = store
        self._connect = connect
        self._attempt: Attempt | None = None
        self._task: asyncio.Task[None] | None = None
        self._typed: asyncio.Queue[str] = asyncio.Queue()

    # --- what is possible ---------------------------------------------------

    def _target(self, provider_id: str, preset: str) -> tuple[Provider, Secrets]:
        """A saved provider, or a preset that will be saved after the sign-in."""
        if provider_id:
            return self._store.provider(provider_id), self._store.secrets(provider_id)
        found = next((p for p in PRESETS if p["name"] == preset), None)
        if found is None:
            raise NotFoundError("This provider does not exist.")
        fields = {k: v for k, v in found.items() if k in Provider.model_fields}
        return validated(fields | {"id": "draft"}, complete=False), Secrets()

    async def access(self, provider_id: str, preset: str) -> Access:
        """Ways to sign in to a provider, and whether it is already done."""
        provider, secrets = self._target(provider_id, preset)
        agent = self._connect(provider, secrets)
        if not agent.available():
            return Access(False, [])
        if provider.kind == "openai":
            if urlsplit(provider.base_url).hostname != openrouter.HOST:
                return Access(True, [], bool(secrets.api_key) or None)
            return Access(True, [Way("openrouter")], bool(secrets.api_key))
        own = bool(provider.account)
        if isinstance(agent, AcpConnector):
            ways = [Way(identifier, name) for identifier, name in await agent.sign_in_methods()]
            return Access(True, ways, own or None, own=own)
        ways = [Way(name) for name in COMMANDS[provider.kind]]
        return Access(True, ways, *await self._status(provider, secrets), own)

    def _folder(self, provider: Provider) -> Path | None:
        return account_folder(provider.account, self._work_dir)

    def _new_account(self, provider: Provider) -> Provider:
        """The same provider, with an empty folder for its sign-in."""
        found = provider.model_copy(update={"account": token_hex(8)})
        if folder := self._folder(found):
            folder.mkdir(mode=0o700, parents=True)
        return found

    def _drop(self, provider: Provider) -> None:
        """Delete the folder of a sign-in made here."""
        if folder := self._folder(provider):
            _delete(folder)

    async def forget(self, provider: Provider, secrets: Secrets) -> None:
        """End the sign-in made for a provider that is being removed."""
        if not provider.account:
            return
        if provider.kind in LOGOUT:
            environment = self._environment(provider, secrets)
            # the folder is deleted in any case
            with suppress(T4Error, TimeoutError):
                command = self._command(provider, environment, LOGOUT[provider.kind])
                async with (
                    asyncio.timeout(STATUS_SECONDS),
                    spawn(command, self._work_dir, environment) as process,
                ):
                    process.close_input()
                    async for _ in process.lines():
                        pass
        self._drop(provider)

    def _environment(self, provider: Provider, secrets: Secrets) -> dict[str, str]:
        return agent_environment(provider_environment(provider, secrets, self._work_dir))

    def _command(
        self, provider: Provider, environment: dict[str, str], arguments: tuple[str, ...]
    ) -> list[str]:
        program = find_program(provider.command.strip() or provider.kind, environment)
        if program is None:
            raise InvalidInputError("{name} is not installed on this machine.", name=provider.name)
        return [*MERGED, program, *arguments]

    async def _status(self, provider: Provider, secrets: Secrets) -> tuple[bool | None, str]:
        """Answer of the command about its own sign-in."""
        environment = self._environment(provider, secrets)
        command = self._command(provider, environment, STATUS[provider.kind])
        try:
            async with (
                asyncio.timeout(STATUS_SECONDS),
                spawn(command, self._work_dir, environment) as process,
            ):
                process.close_input()
                output = b"".join([line async for line in process.lines()]).decode(errors="replace")
                code, _ = await process.finish()
        except TimeoutError:
            return None, ""
        if provider.kind == "codex":
            return code == 0, ""
        try:
            found = json.loads(output[output.index("{") :])
            return bool(found["loggedIn"]), str(found.get("email") or "")
        except (ValueError, KeyError, TypeError):
            return None, ""  # command older than this question

    # --- the sign-in --------------------------------------------------------

    async def start(self, provider_id: str, preset: str, way: str) -> None:
        """Open the page of the provider. Another sign-in under way is given up."""
        provider, secrets = self._target(provider_id, preset)
        await self.cancel()
        self._typed = asyncio.Queue()
        self._attempt = attempt = Attempt(provider_id)
        self._task = asyncio.create_task(self._run(attempt, provider, secrets, way))

    async def cancel(self) -> None:
        """Stop the sign-in under way, with its command."""
        task, self._task, self._attempt = self._task, None, None
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    def send(self, code: str) -> None:
        """Code that the user has copied from the page."""
        if self._attempt is None or not self._attempt.asks_code:
            raise InvalidInputError("No sign-in is waiting for a code.")
        self._typed.put_nowait(code.strip())

    def view(self) -> dict[str, Any] | None:
        """State of the sign-in under way, or of the last one."""
        if self._attempt is None:
            return None
        shown = vars(self._attempt).copy()
        error = shown.pop("error")
        return shown | {"error": error.localized(self._store.load().language) if error else ""}

    async def _run(self, attempt: Attempt, provider: Provider, secrets: Secrets, way: str) -> None:
        former = provider
        if provider.kind != "openai":
            provider = self._new_account(provider)
        try:
            async with asyncio.timeout(LIMIT_SECONDS):
                key = await self._sign_in(attempt, provider, secrets, way)
            if key:
                secrets = secrets.model_copy(update={"api_key": key})
            fields = provider.model_dump(exclude={"id"})
            if attempt.provider:
                self._store.replace(attempt.provider, fields, secrets)
                if former.account != provider.account:
                    self._drop(former)
            else:
                attempt.provider = self._store.add(fields, secrets).id
            attempt.state = "done"
        except TimeoutError:
            attempt.error = InvalidInputError("The sign-in was not completed in time.")
        except T4Error as error:
            attempt.error = error
        except Exception as error:  # the interface would wait for ever
            logger.exception("The sign-in stopped")
            attempt.error = T4Error("The sign-in stopped: {detail}", detail=type(error).__name__)
        finally:
            if attempt.error is not None:
                attempt.state = "failed"
            if attempt.state != "done" and provider.account != former.account:
                self._drop(provider)

    async def _sign_in(
        self, attempt: Attempt, provider: Provider, secrets: Secrets, way: str
    ) -> str:
        """Do the sign-in. Gives a key if the application has to keep one."""
        agent = self._connect(provider, secrets)
        if way == "openrouter" and provider.kind == "openai":
            farewell = translate(
                "T4 Science is connected. You can close this page.", self._store.load().language
            )
            return await openrouter.sign_in(lambda url: self._show(attempt, url), farewell)
        with browser.opener(self._work_dir) as opener:
            watch = asyncio.create_task(self._watch(attempt, opener))
            try:
                if isinstance(agent, AcpConnector):
                    command, environment = agent.sign_in_command(way, opener)
                    if command:
                        line = [*MERGED, *command]
                        await self._run_command(attempt, provider, secrets, line, environment)
                    else:
                        await agent.sign_in(way, opener)
                elif way in COMMANDS.get(provider.kind, {}):
                    environment = opener.environment(self._environment(provider, secrets))
                    line = self._command(provider, environment, COMMANDS[provider.kind][way])
                    await self._run_command(attempt, provider, secrets, line, environment)
                else:
                    raise InvalidInputError("{name} has no such sign-in.", name=provider.name)
            finally:
                watch.cancel()
        return ""

    def _show(self, attempt: Attempt, url: str) -> None:
        attempt.url = url
        # a text browser would keep this thread until the user leaves it
        opening = asyncio.get_running_loop().run_in_executor(None, browser.open_page, url)
        opening.add_done_callback(lambda done: done.cancelled() or done.exception())

    async def _watch(self, attempt: Attempt, opener: browser.Opener) -> None:
        """Open the pages of the command as they come: a first one can lead to another."""
        shown = 0
        while True:
            for url in opener.opened()[shown:]:
                self._show(attempt, url)
                shown += 1
            await asyncio.sleep(WATCH_SECONDS)

    async def _run_command(
        self,
        attempt: Attempt,
        provider: Provider,
        secrets: Secrets,
        command: list[str],
        environment: dict[str, str],
    ) -> None:
        """Follow the command of a sign-in: its page, its code and what it says."""
        said: list[str] = []
        async with spawn(command, self._work_dir, environment) as process:

            async def pass_codes() -> None:
                while True:
                    await process.write((await self._typed.get()).encode() + b"\n")

            attempt.asks_code = provider.kind == "claude"
            typing = asyncio.create_task(pass_codes())
            try:
                async for line in process.lines():
                    text = COLOURS.sub("", line.decode(errors="replace")).strip()
                    if address := browser.ADDRESS.search(text):
                        attempt.other_url = address.group()
                    elif text:
                        said.append(text)
                        if code := DEVICE_CODE.search(text):
                            attempt.device_code = code.group()
                status, _ = await process.finish()
            finally:
                typing.cancel()
        attempt.asks_code = False
        known = provider.kind in STATUS
        signed_in = (await self._status(provider, secrets))[0] if known else None
        if status != 0 or signed_in is False:
            raise InvalidInputError(
                "{name} answered: {detail}",
                name=provider.name,
                detail=" ".join(said[-3:])[-400:] or status,
            )
