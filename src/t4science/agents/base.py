"""Contract shared by the agents. A connector turns the output of an agent into these events."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from t4science.errors import T4Error


@dataclass(frozen=True)
class AgentRequest:
    """A request of the user.

    `session` resumes the former exchanges of the same agent. `history` is their text, for an agent
    that cannot resume them.
    """

    prompt: str
    project_root: str
    session: str | None = None
    image_png: bytes | None = None
    history: str = ""
    other_folders: tuple[str, ...] = ()
    gate: str = ""  # socket of `agents.gate`, where the tools ask for what the user must allow

    def opening_prompt(self, instructions: str = "") -> str:
        """Text that opens a new session: instructions, former exchanges, request."""
        parts = [instructions] if instructions else []
        if self.history:
            parts.append(f"[Conversation so far]\n{self.history}\n[End of the conversation so far]")
        return "\n\n".join([*parts, self.prompt])


@dataclass(frozen=True)
class SessionStarted:
    """Identifier to give back to continue the conversation."""

    session: str


@dataclass(frozen=True)
class TextDelta:
    """Piece of an answer. `new_block` opens a new message."""

    text: str
    new_block: bool = False


@dataclass(frozen=True)
class ToolStarted:
    """The agent calls a tool."""

    call_id: str
    tool: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolFinished:
    """The tool has answered."""

    call_id: str
    ok: bool


@dataclass(frozen=True)
class AgentFailed:
    """The agent stopped on an error. `message` is a template of the catalogue, or raw text."""

    message: str
    values: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def of(cls, error: T4Error) -> AgentFailed:
        return cls(error.message, error.values)


AgentEvent = SessionStarted | TextDelta | ToolStarted | ToolFinished | AgentFailed


@dataclass(frozen=True)
class Model:
    """A model offered by a provider. The empty identifier is the default model of the agent."""

    id: str
    name: str = ""
    description: str = ""
    efforts: tuple[str, ...] = ()
    older: bool = False


@dataclass(frozen=True)
class Catalog:
    """What a provider tells about itself, without any request to a model."""

    models: list[Model] = field(default_factory=list)
    version: str = ""
    account: str = ""


class AgentConnector(Protocol):
    """An AI agent that can answer."""

    name: str
    key: str  # a session can only be resumed by an agent with the same key
    searches: bool  # whether `search` may work

    def available(self) -> bool:
        """True if the agent is installed, or reached over the network."""
        ...

    def program(self) -> str | None:
        """Path of the command of the agent. None without a command, or if it is missing."""
        ...

    async def check(self) -> None:
        """Send a very short question, after `catalog`. Raises T4Error if it fails."""
        ...

    async def catalog(self) -> Catalog:
        """Models and version. Raises T4Error if the provider cannot be reached."""
        ...

    def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        """Handle a request. Closing the iterator stops the agent."""
        ...

    async def search(self, query: str) -> str:
        """Results of a web search made by the provider, which only receives the query."""
        ...
