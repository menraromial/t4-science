"""Projet ouvert dans l'application, et mémoire des projets récents."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Final

from t4science.agents.base import AgentConnector
from t4science.chat import Conversation
from t4science.errors import NotFoundError
from t4science.figures.live import LiveFigures
from t4science.figures.store import FigureStore
from t4science.project import Project, write_atomic

MAX_RECENT: Final = 8


class Workspace:
    """Un seul projet ouvert à la fois : l'application sert une seule personne."""

    def __init__(self, config_dir: Path, agent_factory: Callable[[], AgentConnector]) -> None:
        self._recent_file = config_dir / "recents.json"
        self._agent_factory = agent_factory
        self._project: Project | None = None
        self.live = LiveFigures()
        self._conversation: Conversation | None = None

    @property
    def is_open(self) -> bool:
        return self._project is not None

    @property
    def project(self) -> Project:
        if self._project is None:
            raise NotFoundError("Aucun projet n'est ouvert.")
        return self._project

    @property
    def conversation(self) -> Conversation:
        if self._conversation is None:
            raise NotFoundError("Aucun projet n'est ouvert.")
        return self._conversation

    @property
    def figures(self) -> FigureStore:
        return FigureStore(self.project, self.live)

    async def open(self, path: str) -> Project:
        """Ouvre un dossier et reprend sa conversation."""
        project = Project.open(Path(path))
        if self._project == project:
            return project
        if self._conversation is not None:
            await self._conversation.stop()
        self._project = project
        self._conversation = Conversation(project, self._agent_factory())
        self._remember(project.root)
        return project

    def recent(self) -> list[str]:
        """Dossiers ouverts récemment et toujours présents."""
        try:
            paths = json.loads(self._recent_file.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return []
        return [p for p in paths if isinstance(p, str) and Path(p).is_dir()]

    def _remember(self, root: Path) -> None:
        self._recent_file.parent.mkdir(parents=True, exist_ok=True)
        others = [p for p in self.recent() if p != str(root)]
        write_atomic(self._recent_file, json.dumps([str(root), *others][:MAX_RECENT]))
