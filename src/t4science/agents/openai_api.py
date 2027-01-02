"""Connector for the HTTP APIs compatible with OpenAI chat completions.

There is no agent at the other end, so the loop is here: the model asks for a tool, the application
runs it and sends the answer back. The exchanges are kept in the data folder of the application.
"""

from __future__ import annotations

import asyncio
import base64
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import aclosing
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import httpx

from t4science.agents.base import (
    AgentEvent,
    AgentFailed,
    AgentRequest,
    Catalog,
    Model,
    SessionStarted,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from t4science.agents.gate import Gate
from t4science.agents.prompt import SYSTEM_PROMPT
from t4science.errors import InvalidInputError
from t4science.files import write_atomic
from t4science.project import Project

if TYPE_CHECKING:
    from mcp.server.fastmcp import FastMCP

Message = dict[str, Any]
MAX_ROUNDS: Final = 60
EFFORTS: Final = ("low", "medium", "high")
MAX_HISTORY_CHARS: Final = 300_000
RECENT_MESSAGES: Final = 12
REMOVED: Final = "[former output removed, call the tool again if needed]"
TIMEOUT: Final = httpx.Timeout(20, read=600)


class _Answer:
    """Message of the model, assembled from the pieces of the stream."""

    def __init__(self) -> None:
        self.text = ""
        self._reasoning = ""
        self._calls: list[dict[str, Any]] = []
        self._positions: dict[int, int] = {}

    def add(self, delta: Message) -> str:
        """Add a piece and return the text it holds."""
        text = delta.get("content") or ""
        if isinstance(text, list):  # some servers send a list of parts
            text = "".join(str(p.get("text", "")) for p in text if isinstance(p, dict))
        self.text += text
        self._reasoning += delta.get("reasoning_content") or ""
        for piece in delta.get("tool_calls") or []:
            self._add_call(piece)
        return str(text)

    def _add_call(self, piece: dict[str, Any]) -> None:
        index = int(piece.get("index") or 0)
        identifier = piece.get("id")
        position = self._positions.get(index)
        # some servers give the same index to several calls: the identifier tells them apart
        if position is None or (identifier and identifier != self._calls[position]["id"]):
            self._calls.append(
                {
                    "id": identifier or f"call_{uuid.uuid4().hex[:12]}",
                    "type": "function",
                    "function": {"name": "", "arguments": ""},
                }
            )
            position = self._positions[index] = len(self._calls) - 1
        call = self._calls[position]
        function = piece.get("function") or {}
        call["function"]["name"] += function.get("name") or ""
        arguments = function.get("arguments") or ""
        call["function"]["arguments"] += (
            arguments if isinstance(arguments, str) else json.dumps(arguments)
        )
        if extra := piece.get("extra_content"):  # Gemini wants its signatures back
            call["extra_content"] = extra

    @property
    def calls(self) -> list[dict[str, Any]]:
        return [c for c in self._calls if c["function"]["name"]]

    def message(self) -> Message:
        message: Message = {"role": "assistant", "content": self.text or None}
        if self._reasoning:
            message["reasoning_content"] = self._reasoning
        if self.calls:
            message["tool_calls"] = self.calls
        elif not self.text:
            message["content"] = ""
        return message


def shorten(messages: list[Message]) -> list[Message]:
    """Remove the oldest tool outputs and images when the exchange becomes too long."""
    size = sum(len(json.dumps(m)) for m in messages)
    kept = list(messages)
    for i, message in enumerate(messages[: max(0, len(messages) - RECENT_MESSAGES)]):
        if size <= MAX_HISTORY_CHARS:
            break
        content = message.get("content")
        if message["role"] == "tool" and len(str(content)) > len(REMOVED):
            kept[i] = message | {"content": REMOVED}
        elif isinstance(content, list):
            texts = [p for p in content if p["type"] == "text"]
            kept[i] = message | {"content": texts or REMOVED}
        size -= len(json.dumps(message)) - len(json.dumps(kept[i]))
    return kept


def parse_model(entry: dict[str, Any]) -> Model | None:
    """Model of a list, or None if the server tells that it cannot call tools."""
    identifier = str(entry["id"]).removeprefix("models/")
    abilities = entry.get("supported_parameters")  # given by OpenRouter
    if isinstance(abilities, list):
        if "tools" not in abilities:
            return None
        efforts = EFFORTS if "reasoning" in abilities else ()
    else:
        efforts = EFFORTS
    return Model(identifier, str(entry.get("name") or identifier), efforts=efforts)


def _image(png: str) -> dict[str, Any]:
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png}"}}


class OpenAIConnector:
    """Talks to a model through an OpenAI compatible API."""

    searches = False  # these APIs have no common way to search the web

    def __init__(
        self,
        work_dir: Path,
        *,
        key: str,
        name: str,
        base_url: str,
        model: str,
        effort: str = "",
        api_key: str = "",
        images: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.key = key
        self.name = name
        self._sessions = work_dir / "api"
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._effort = effort
        self._api_key = api_key
        self._images = images
        self._transport = transport

    def available(self) -> bool:
        return True

    def program(self) -> str | None:
        return None

    def _client(self) -> httpx.AsyncClient:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        return httpx.AsyncClient(headers=headers, timeout=TIMEOUT, transport=self._transport)

    def _unreachable(self, error: Exception) -> InvalidInputError:
        detail = str(error) or type(error).__name__
        return InvalidInputError("Cannot reach {url}: {detail}", url=self._base_url, detail=detail)

    def _refused(self, status: int, body: bytes) -> InvalidInputError:
        if status in {401, 403}:
            return InvalidInputError("{name} refused the API key.", name=self.name)
        try:
            answer = json.loads(body)
            answer = answer[0] if isinstance(answer, list) else answer
            error = answer.get("error", answer)
            detail = str(error.get("message", error) if isinstance(error, dict) else error)
        except (ValueError, AttributeError, IndexError):
            detail = body.decode(errors="replace")
        detail = f"HTTP {status} {detail.strip()[:500]}".strip()
        return InvalidInputError("{name} answered: {detail}", name=self.name, detail=detail)

    # --- connection test ----------------------------------------------------

    async def check(self) -> None:
        if not self._model:
            return
        question = {"role": "user", "content": "Answer with the single word OK."}
        body = self._body([question])
        async with self._client() as client:
            try:
                response = await client.post(f"{self._base_url}/chat/completions", json=body)
            except (httpx.HTTPError, httpx.InvalidURL) as error:
                raise self._unreachable(error) from error
        if response.status_code != httpx.codes.OK:
            raise self._refused(response.status_code, response.content)

    async def catalog(self) -> Catalog:
        async with self._client() as client:
            try:
                return Catalog(await self._list_models(client))
            except (httpx.HTTPError, httpx.InvalidURL) as error:
                raise self._unreachable(error) from error

    def _body(self, messages: list[Message]) -> dict[str, Any]:
        body: dict[str, Any] = {"model": self._model, "messages": messages}
        return body | {"reasoning_effort": self._effort} if self._effort else body

    async def _list_models(self, client: httpx.AsyncClient) -> list[Model]:
        response = await client.get(f"{self._base_url}/models")
        if response.status_code in {401, 403}:
            raise self._refused(response.status_code, response.content)
        try:
            found = [parse_model(m) for m in response.json()["data"]]
            return sorted((m for m in found if m), key=lambda m: m.name.lower())
        except (ValueError, KeyError, TypeError):
            return []  # this list is optional

    # --- exchange -----------------------------------------------------------

    def _load(self, session: str) -> list[Message] | None:
        try:
            uuid.UUID(session)
            found = json.loads((self._sessions / f"{session}.json").read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None
        return found if isinstance(found, list) else None

    def _save(self, session: str, messages: list[Message]) -> None:
        self._sessions.mkdir(parents=True, exist_ok=True, mode=0o700)
        text = json.dumps(messages, ensure_ascii=False)
        write_atomic(self._sessions / f"{session}.json", text, mode=0o600)

    def _user_message(self, text: str, image_png: bytes | None) -> Message:
        if image_png is None or not self._images:
            return {"role": "user", "content": text}
        image = _image(base64.b64encode(image_png).decode())
        return {"role": "user", "content": [{"type": "text", "text": text}, image]}

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        """Handle a request: the model answers, and calls tools until it has finished."""
        from t4science.mcp_server import build_server  # the tools take time to load

        session = request.session or ""
        messages = self._load(session) if session else None
        text = request.prompt
        if messages is None:
            session = str(uuid.uuid4())
            messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            text = request.opening_prompt()
        yield SessionStarted(session)
        messages.append(self._user_message(text, request.image_png))
        server = build_server(Project(Path(request.project_root)), Gate(request.gate))
        tools = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.inputSchema,
                },
            }
            for tool in await server.list_tools()
        ]
        async with self._client() as client:
            for _ in range(MAX_ROUNDS):
                messages = shorten(messages)
                answer = _Answer()
                async with aclosing(self._stream(client, messages, tools, answer)) as events:  # type: ignore[type-var]
                    async for event in events:
                        yield event
                messages.append(answer.message())
                if answer.calls:
                    async with aclosing(self._call_tools(server, answer, messages)) as done:  # type: ignore[type-var]
                        async for event in done:
                            yield event
                self._save(session, messages)
                if not answer.calls:
                    return
        yield AgentFailed("{name} called too many tools without concluding.", {"name": self.name})

    async def search(self, query: str) -> str:
        raise InvalidInputError("{name} cannot search the web.", name=self.name)

    async def _stream(
        self,
        client: httpx.AsyncClient,
        messages: list[Message],
        tools: list[dict[str, Any]],
        answer: _Answer,
    ) -> AsyncIterator[AgentEvent]:
        body = self._body(messages) | {"tools": tools, "stream": True}
        started = False
        try:
            async with client.stream(
                "POST", f"{self._base_url}/chat/completions", json=body
            ) as response:
                if response.status_code != httpx.codes.OK:
                    raise self._refused(response.status_code, await response.aread())
                async for line in response.aiter_lines():
                    for delta in self._deltas(line):
                        if text := answer.add(delta):
                            yield TextDelta(text, new_block=not started)
                            started = True
        except (httpx.HTTPError, httpx.InvalidURL) as error:
            raise self._unreachable(error) from error

    def _deltas(self, line: str) -> list[Message]:
        """Pieces of message in a line of the event stream."""
        if not line.startswith("data:"):
            return []
        try:
            event = json.loads(line.removeprefix("data:"))
        except json.JSONDecodeError:
            return []  # "[DONE]"
        if event.get("error"):
            raise self._refused(200, json.dumps(event).encode())
        return [choice.get("delta") or {} for choice in event.get("choices") or []]

    async def _call_tools(
        self, server: FastMCP, answer: _Answer, messages: list[Message]
    ) -> AsyncIterator[AgentEvent]:
        images: list[dict[str, Any]] = []
        for call in answer.calls:
            name, raw = call["function"]["name"], call["function"]["arguments"]
            try:
                arguments = json.loads(raw or "{}")
                valid = isinstance(arguments, dict)
            except json.JSONDecodeError:
                valid = False
            arguments = arguments if valid else {}
            yield ToolStarted(call["id"], name, arguments)
            ok, text, png = False, "The arguments are not valid JSON.", None
            if valid:
                # the tools block: they get their own thread and event loop
                ok, text, png = await asyncio.to_thread(_call_tool, server, name, arguments)
            if png is not None:
                if self._images:
                    images.append(_image(png))
                    text = f"{text}\nThe image follows.".strip()
                else:
                    text = f"{text}\nThis model does not accept images.".strip()
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": text})
            yield ToolFinished(call["id"], ok)
        if images:
            messages.append({"role": "user", "content": images})


def _call_tool(
    server: FastMCP, name: str, arguments: dict[str, Any]
) -> tuple[bool, str, str | None]:
    """Success, text and image (base64 PNG) of a tool call."""
    from mcp.types import ImageContent, TextContent

    try:
        result: Any = asyncio.run(server.call_tool(name, arguments))
    except Exception as error:  # the model reads the reason and corrects its call
        return False, str(error), None
    blocks = result[0] if isinstance(result, tuple) else result
    text = "\n".join(b.text for b in blocks if isinstance(b, TextContent))
    png = next((b.data for b in blocks if isinstance(b, ImageContent)), None)
    return True, text, png
