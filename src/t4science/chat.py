"""La conversation d'un projet : déroulé, diffusion à l'écran et enregistrement."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import aclosing, suppress
from dataclasses import asdict, dataclass
from typing import Any, Final, Literal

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
from t4science.errors import BusyError, InvalidInputError
from t4science.project import Project, write_atomic

logger = logging.getLogger(__name__)

Role = Literal["user", "assistant", "tool", "error"]
COALESCE_SECONDS: Final = 0.05
KEEPALIVE_SECONDS: Final = 15


@dataclass
class Item:
    """Une entrée de la conversation. `revision` augmente à chaque changement."""

    role: Role
    text: str = ""
    tool: str = ""
    figure: str = ""
    status: Literal["en_cours", "ok", "echec"] = "ok"
    revision: int = 0


class Conversation:
    """Une conversation à la fois par projet ; la réponse continue si la page est fermée."""

    def __init__(self, project: Project, agent: AgentConnector) -> None:
        self._project = project
        self._agent = agent
        self._items: list[Item] = []
        self._session: str | None = None
        self._revision = 0
        self._task: asyncio.Task[None] | None = None
        self._changed = asyncio.Event()
        self._calls: dict[str, Item] = {}
        self._load()

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    # --- enregistrement -----------------------------------------------------

    def _load(self) -> None:
        try:
            raw = json.loads(self._project.conversation_file.read_text(encoding="utf-8"))
            self._session = raw["session"]
            self._items = [Item(**item) for item in raw["items"]]
        except FileNotFoundError:
            return
        except (json.JSONDecodeError, KeyError, TypeError):
            logger.warning("Conversation illisible, ignorée : %s", self._project.conversation_file)
        self._revision = max((i.revision for i in self._items), default=0)

    def _save(self) -> None:
        data = {"session": self._session, "items": [asdict(i) for i in self._items]}
        write_atomic(self._project.conversation_file, json.dumps(data, ensure_ascii=False))

    # --- commandes ----------------------------------------------------------

    def send(self, text: str, prompt: str, image_png: bytes | None = None) -> None:
        """Affiche `text` et transmet à l'agent `prompt`, qui y ajoute le contexte d'écran."""
        if self.running:
            raise BusyError("L'agent répond encore à la demande précédente.")
        if not text.strip():
            raise InvalidInputError("La demande est vide.")
        if not self._agent.available():
            raise InvalidInputError(f"{self._agent.name} n'est pas installé sur cette machine.")
        self._append(Item("user", text))
        request = AgentRequest(prompt, str(self._project.root), self._session, image_png)
        self._task = asyncio.create_task(self._run(request))

    async def stop(self) -> None:
        """Interrompt la réponse en cours."""
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    async def reset(self) -> None:
        """Commence une nouvelle conversation ; les figures restent."""
        await self.stop()
        self._items, self._session = [], None
        self._save()
        self._touch()

    # --- déroulé ------------------------------------------------------------

    async def _run(self, request: AgentRequest) -> None:
        try:
            async with aclosing(self._agent.run(request)) as events:  # type: ignore[type-var]
                async for event in events:
                    self._apply(event)
        except asyncio.CancelledError:
            self._append(Item("error", "Réponse interrompue."))
            raise
        except Exception:
            logger.exception("Échec de l'agent")
            self._append(Item("error", "L'agent s'est arrêté sur une erreur inattendue."))
        finally:
            for item in self._calls.values():
                if item.status == "en_cours":
                    item.status = "echec"
                    self._touch(item)
            self._calls.clear()
            self._save()
            self._task = None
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
                figure = str(arguments.get("nom", "")) if "figure" in tool else ""
                target = str(arguments.get("fichier") or arguments.get("nom") or "")
                item = Item("tool", target, tool=tool, figure=figure, status="en_cours")
                self._calls[call_id] = item
                self._append(item)
            case ToolFinished(call_id, ok):
                if call_id in self._calls:
                    self._calls[call_id].status = "ok" if ok else "echec"
                    self._touch(self._calls[call_id])
            case AgentFailed(message):
                self._append(Item("error", message))

    def _append(self, item: Item) -> None:
        self._items.append(item)
        self._touch(item)

    def _touch(self, item: Item | None = None) -> None:
        self._revision += 1
        if item is not None:
            item.revision = self._revision
        self._changed.set()
        self._changed = asyncio.Event()

    # --- diffusion ----------------------------------------------------------

    async def updates(self) -> AsyncIterator[dict[str, Any] | None]:
        """Entrées nouvelles ou modifiées, avec leur rang ; None sert à garder la liaison."""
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
