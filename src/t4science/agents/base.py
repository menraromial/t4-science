"""Contrat commun aux agents. Un connecteur traduit la sortie d'un agent en ces événements."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class AgentRequest:
    """Une demande de l'utilisateur. `session` reprend une conversation existante."""

    prompt: str
    project_root: str
    session: str | None = None
    image_png: bytes | None = None


@dataclass(frozen=True)
class SessionStarted:
    """Identifiant à redonner pour poursuivre la conversation."""

    session: str


@dataclass(frozen=True)
class TextDelta:
    """Morceau de réponse. `new_block` ouvre un nouveau message."""

    text: str
    new_block: bool = False


@dataclass(frozen=True)
class ToolStarted:
    """L'agent appelle un outil de l'application."""

    call_id: str
    tool: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolFinished:
    """L'outil a répondu."""

    call_id: str
    ok: bool


@dataclass(frozen=True)
class AgentFailed:
    """L'agent s'est arrêté sur une erreur, décrite pour l'utilisateur."""

    message: str


AgentEvent = SessionStarted | TextDelta | ToolStarted | ToolFinished | AgentFailed


class AgentConnector(Protocol):
    """Un agent IA installé sur la machine."""

    name: str

    def available(self) -> bool:
        """Vrai si l'agent est installé."""
        ...

    def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        """Traite une demande. Fermer l'itérateur arrête l'agent."""
        ...
