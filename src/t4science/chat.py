"""The conversations of a project: their course, their display and their storage."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import time
import uuid
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import aclosing, suppress
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Final, Literal

from t4science.access import KINDS, Access
from t4science.agents import gate
from t4science.agents.base import (
    AgentConnector,
    AgentEvent,
    AgentFailed,
    AgentRequest,
    SessionStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from t4science.errors import BusyError, InvalidInputError, NotFoundError, T4Error
from t4science.files import write_atomic
from t4science.i18n import DEFAULT_LANGUAGE, Language, translate
from t4science.project import APP_DIR, Project

logger = logging.getLogger(__name__)

Role = Literal["user", "assistant", "tool", "error", "request"]
COALESCE_SECONDS: Final = 0.05
KEEPALIVE_SECONDS: Final = 15
HISTORY_CHARS: Final = 20_000
TITLE_CHARS: Final = 60
TARGETS: Final = ("file", "name", "query", "address", "folder", "title")
PERFORMED: Final = {"folder", "style", "document-style", "model"}
UNASKED: Final = {
    "library",
    "latex",
    "title",
}  # told to a tool without asking the user
IDENTIFIER: Final = re.compile(r"[0-9a-f]{12}")


@dataclass(frozen=True)
class Choice:
    """Who answers: a provider, one of its models and an effort. Empty means its default."""

    provider: str
    model: str = ""
    effort: str = ""


Connect = Callable[[Choice], AgentConnector]
# what the application does for a tool once the user agrees: its kind, its target and the question
Perform = Callable[[str, str, gate.Question], str]


def first_words(text: str) -> str:
    """Beginning of a text, as a title."""
    text = " ".join(text.split())
    if len(text) <= TITLE_CHARS:
        return text
    return text[:TITLE_CHARS].rsplit(" ", 1)[0] + "…"


@dataclass
class Item:
    """An entry of the conversation. `revision` grows at each change.

    A "request" waits for the user: `tool` is its kind, `text` its target, and its status becomes
    "ok" if it is allowed.
    """

    role: Role
    text: str = ""
    tool: str = ""
    figure: str = ""
    document: str = ""
    files: list[str] = field(default_factory=list)  # given by the user with the message
    status: Literal["running", "ok", "failed"] = "ok"
    revision: int = 0
    at: float = 0


class Conversation:
    """One thread of messages. The answer goes on if the page is closed."""

    def __init__(
        self,
        project: Project,
        file: Path,
        connect: Connect,
        language: Callable[[], Language] = lambda: DEFAULT_LANGUAGE,
        on_change: Callable[[], None] = lambda: None,
        perform: Perform | None = None,
    ) -> None:
        self.id = file.stem
        self.title = ""
        self.updated = 0.0
        self.choice: Choice | None = None
        self._file = file
        self._folder = file.with_suffix("")  # of the given files
        self._on_change = on_change
        self._project = project
        self._connect = connect
        self._language = language
        self._agent_key = ""
        self._items: list[Item] = []
        self._session: str | None = None
        self._revision = 0
        self._task: asyncio.Task[None] | None = None
        self._changed = asyncio.Event()
        self._calls: dict[str, Item] = {}
        self._perform = perform
        self._access = Access()
        self._asking = asyncio.Lock()
        self._pending: tuple[Item, asyncio.Future[bool]] | None = None
        self._refused: set[tuple[str, str]] = set()
        self._load()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    # --- storage ------------------------------------------------------------

    def _load(self) -> None:
        try:
            raw = json.loads(self._file.read_text(encoding="utf-8"))
            self._session = raw["session"]
            self._agent_key = raw.get("agent", "claude:claude")
            self._items = [Item(**item) for item in raw["items"]]
            for item in self._items:
                if item.status == "running":  # the application was closed during an answer
                    item.status = "failed"
            self.title = str(raw.get("title") or self._first_words())
            self.updated = float(raw.get("updated") or self._file.stat().st_mtime)
            self.choice = Choice(**raw["choice"]) if raw.get("choice") else None
        except FileNotFoundError:
            return
        except (json.JSONDecodeError, KeyError, TypeError):
            logger.warning("Unreadable conversation, ignored: %s", self._file)
        self._revision = max((i.revision for i in self._items), default=0)

    def _save(self) -> None:
        data = {
            "title": self.title,
            "updated": self.updated,
            "choice": asdict(self.choice) if self.choice else None,
            "agent": self._agent_key,
            "session": self._session,
            "items": [asdict(i) for i in self._items],
        }
        self._file.parent.mkdir(exist_ok=True)
        write_atomic(self._file, json.dumps(data, ensure_ascii=False))

    def _first_words(self) -> str:
        """Title made from the first message."""
        return first_words(next((i.text for i in self._items if i.role == "user"), ""))

    def summary(self) -> dict[str, Any]:
        """What the sidebar shows."""
        return {
            "id": self.id,
            "title": self.title,
            "updated": self.updated,
            "running": self.running,
            "waiting": self._pending is not None,
            "choice": asdict(self.choice) if self.choice else None,
        }

    # --- commands -----------------------------------------------------------

    def rename(self, title: str) -> None:
        self.title = " ".join(title.split())[:120] or self._first_words()
        self._save()
        self._on_change()

    def files(self) -> list[str]:
        """Names of the files that the user gave in this conversation."""
        return [name for item in self._items if item.role == "user" for name in item.files]

    def place(self, name: str) -> str:
        """Where the agent finds a given file, as a name of the project."""
        return f"{APP_DIR}/{self._folder.parent.name}/{self.id}/{name}"

    def file(self, name: str) -> Path:
        """Path of a given file."""
        path = self._folder / name
        if name not in self.files() or path.resolve().parent != self._folder.resolve():
            raise NotFoundError("File not found: {path}", path=name)
        return path

    def send(
        self,
        text: str,
        prompt: str,
        choice: Choice,
        image_png: bytes | None = None,
        files: Mapping[str, bytes] | None = None,
    ) -> None:
        """Display `text` and send `prompt`, which adds the context of the screen, to the agent."""
        if self.running:
            raise BusyError("The agent is still answering the previous message.")
        if not text.strip():
            raise InvalidInputError("The message is empty.")
        agent = self._connect(choice)
        if not agent.available():
            raise InvalidInputError("{name} is not installed on this machine.", name=agent.name)
        if agent.key != self._agent_key:
            # a session belongs to its agent: another one starts from the text of the exchanges
            self._agent_key, self._session = agent.key, None
        self.choice = choice
        history = self._history()
        self._refused.clear()
        for name, content in (files or {}).items():
            self._folder.mkdir(parents=True, exist_ok=True)
            (self._folder / name).write_bytes(content)
        self._append(Item("user", text, files=list(files or ())))
        self.title = self.title or self._first_words()
        request = AgentRequest(
            prompt,
            str(self._project.root),
            self._session,
            image_png,
            history,
            tuple(map(str, self._project.folders().values())),
        )
        self._task = asyncio.create_task(self._run(agent, request))
        self._mark()

    async def stop(self) -> None:
        """Interrupt the current answer."""
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    def _mark(self) -> None:
        """Date the conversation, save it and tell the sidebar."""
        self.updated = time.time()
        self._save()
        self._on_change()

    def _history(self) -> str:
        """Former exchanges as text, the latest ones if they are long."""
        names = {"user": "User", "assistant": "Assistant"}
        parts = [
            "\n".join(
                [f"{names[i.role]}: {i.text}", *(f"[File: {self.place(f)}]" for f in i.files)]
            )
            for i in self._items
            if i.role in names and i.text
        ]
        return "\n\n".join(parts)[-HISTORY_CHARS:]

    # --- course -------------------------------------------------------------

    async def _run(self, agent: AgentConnector, request: AgentRequest) -> None:
        try:
            async with gate.served(lambda question: self._answer(agent, question)) as path:
                course = agent.run(replace(request, gate=path))
                async with aclosing(course) as events:  # type: ignore[type-var]
                    async for event in events:
                        self._apply(event)
        except asyncio.CancelledError:
            self._append(self._error("Answer interrupted."))
            raise
        except T4Error as error:
            self._fail(AgentFailed.of(error))
        except Exception:
            logger.exception("The agent failed")
            self._fail(AgentFailed("The agent stopped on an unexpected error."))
        finally:
            for item in self._calls.values():
                if item.status == "running":
                    item.status = "failed"
                    self._touch(item)
            self._calls.clear()
            self._task = None
            self._mark()
            self._touch()

    def _apply(self, event: AgentEvent) -> None:
        match event:
            case SessionStarted(session):
                self._session = session
            case TextDelta(text, new_block):
                last = self._items[-1]
                if new_block or last.role != "assistant":
                    last = Item("assistant")
                    self._append(last)
                last.text += text
                self._touch(last)
            case ToolStarted(call_id, tool, arguments):
                shown = "figure" in tool or "diagram" in tool
                figure = str(arguments.get("name", "")) if shown else ""
                document = str(arguments.get("document") or "")
                target = next((str(arguments[k]) for k in TARGETS if arguments.get(k)), "")
                if document and target and target != document:
                    target = f"{document}, {target}"
                item = Item(
                    "tool",
                    target or document,
                    tool=tool,
                    figure=figure,
                    document=document,
                    status="running",
                )
                self._calls[call_id] = item
                self._append(item)
            case ToolFinished(call_id, ok):
                if call_id in self._calls:
                    self._calls[call_id].status = "ok" if ok else "failed"
                    self._touch(self._calls[call_id])
            case AgentFailed():
                self._fail(event)

    # --- what the user must allow ---------------------------------------------

    async def _answer(self, agent: AgentConnector, question: gate.Question) -> str:
        """Answer a tool that needs something outside the project."""
        kind, target = str(question.get("kind")), str(question.get("target") or "")[:4000]
        if kind == "seen":
            self._access.see(str(question.get("text") or ""))
            return ""
        if kind in UNASKED and self._perform is not None:
            return self._perform(kind, target, question)
        if kind not in KINDS:
            raise InvalidInputError("Unknown question.")
        if kind == "search" and not agent.searches:
            raise InvalidInputError(
                "{name} cannot search the web. Ask the user for the address of a page, or to "
                "choose another provider such as Claude Code or Codex.",
                name=agent.name,
            )
        await self._allowed(kind, target, float(question.get("patience") or gate.USER_SECONDS))
        if kind in PERFORMED and self._perform is not None:
            return self._perform(kind, target, question)
        if kind == "search":
            try:
                async with asyncio.timeout(gate.SEARCH_SECONDS):
                    found = await agent.search(target)
            except TimeoutError as error:
                raise InvalidInputError("The search took too long.") from error
            self._access.see(found)
            return found
        return ""

    async def _allowed(self, kind: str, target: str, patience: float) -> None:
        """Return once the user agrees. Raises if they refuse or do not answer."""
        async with self._asking:
            written = [i.text for i in self._items if i.role == "user"]
            if self._access.allows(kind, target, written):
                return
            if kind == "document" and target in map(self.place, self.files()):
                return  # given by the user for the agent to see
            if (kind, target) in self._refused:
                raise InvalidInputError("The user has refused. Do not ask again.")
            item = Item("request", target, tool=kind, status="running")
            decision = asyncio.get_running_loop().create_future()
            self._pending = item, decision
            self._append(item)
            self._on_change()
            try:
                async with asyncio.timeout(patience):
                    agreed = await decision
            except TimeoutError as error:
                raise InvalidInputError(
                    "The user has not answered yet. Tell them what you need and stop here."
                ) from error
            finally:
                agreed_now = decision.done() and not decision.cancelled() and decision.result()
                item.status = "ok" if agreed_now else "failed"
                self._pending = None
                self._touch(item)
                self._on_change()
            if not agreed:
                self._refused.add((kind, target))
                raise InvalidInputError("The user has refused. Do not ask again.")
            self._access.grant(kind, target)

    def decide(self, index: int, *, allow: bool) -> None:
        """Answer of the user to the request displayed at this position."""
        item, decision = self._pending or (None, None)
        if item is None or decision is None or self._items[index : index + 1] != [item]:
            raise InvalidInputError("This request is no longer waiting.")
        if not decision.done():
            decision.set_result(allow)

    def _fail(self, failure: AgentFailed) -> None:
        """Show an error. If nothing was answered, the next message opens a new session."""
        if self._items[-1].role == "user":
            self._session = None
        self._append(self._error(failure.message, **failure.values))

    def _error(self, message: str, **values: Any) -> Item:
        return Item("error", translate(message, self._language(), **values))

    def _append(self, item: Item) -> None:
        item.at = time.time()
        self._items.append(item)
        self._touch(item)

    def _touch(self, item: Item | None = None) -> None:
        self._revision += 1
        if item is not None:
            item.revision = self._revision
        self._changed.set()
        self._changed = asyncio.Event()

    # --- display ------------------------------------------------------------

    async def updates(self) -> AsyncIterator[dict[str, Any] | None]:
        """New or changed entries with their position. None keeps the connection open."""
        seen = -1
        while True:
            changed = self._changed
            fresh = [
                {"index": i, **asdict(item)}
                for i, item in enumerate(self._items)
                if item.revision > seen
            ]
            seen = self._revision
            yield {"items": fresh, "count": len(self._items), "running": self.running}
            while True:
                try:
                    await asyncio.wait_for(changed.wait(), KEEPALIVE_SECONDS)
                    break
                except TimeoutError:
                    yield None
            await asyncio.sleep(COALESCE_SECONDS)


class Conversations:
    """The conversations of a project, one file each."""

    def __init__(
        self,
        project: Project,
        connect: Connect,
        language: Callable[[], Language],
        on_change: Callable[[], None],
        perform: Perform | None = None,
    ) -> None:
        self._folder = project.conversations_dir
        self._make: Callable[[Path], Conversation] = lambda file: Conversation(
            project, file, connect, language, on_change, perform
        )
        self._on_change = on_change
        files = self._folder.glob("*.json") if self._folder.is_dir() else []
        self._all = {f.stem: self._make(f) for f in files if IDENTIFIER.fullmatch(f.stem)}

    def summaries(self) -> list[dict[str, Any]]:
        """The latest first."""
        ordered = sorted(self._all.values(), key=lambda c: c.updated, reverse=True)
        return [c.summary() for c in ordered]

    def get(self, identifier: str) -> Conversation:
        found = self._all.get(identifier)
        if found is None:
            raise NotFoundError("This conversation does not exist.")
        return found

    def create(self) -> Conversation:
        """New conversation. Its file appears with its first message."""
        return self._make(self._folder / f"{uuid.uuid4().hex[:12]}.json")

    def keep(self, conversation: Conversation) -> None:
        """Add a conversation to the list, once its first message is accepted."""
        self._all[conversation.id] = conversation
        self._on_change()

    async def delete(self, identifier: str) -> None:
        """Delete a conversation and the files given in it. The figures stay."""
        conversation = self.get(identifier)
        await conversation.stop()
        del self._all[identifier]
        (self._folder / f"{identifier}.json").unlink(missing_ok=True)
        shutil.rmtree(self._folder / identifier, ignore_errors=True)
        self._on_change()

    async def stop(self) -> None:
        for conversation in self._all.values():
            await conversation.stop()
