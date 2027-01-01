"""Conversations of a project."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from t4science.agents.prompt import framed
from t4science.api.schemas import RenameConversation, SendMessage
from t4science.api.streams import event_stream
from t4science.chat import Conversation
from t4science.mcp_server import shrink_png
from t4science.settings import ANSWER_LANGUAGES
from t4science.workspace import Workspace


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter(prefix="/projects/{pid}/conversations")

    def deliver(pid: str, conversation: Conversation, body: SendMessage) -> None:
        session = workspace.session(pid)
        image = None
        if body.figure and body.attach_image:
            image = shrink_png(session.figures.export(body.figure, "figure.png"))
        settings = workspace.settings.load()
        prompt = framed(
            body.text,
            figure=body.figure,
            language=ANSWER_LANGUAGES.get(settings.answer_language, ""),
            personal=settings.instructions,
            project=session.project.preferences().instructions,
        )
        conversation.send(body.text, prompt, body.choice(), image)
        workspace.settings.choose(body.provider, body.model, body.effort)

    @routes.post("", status_code=201)
    async def start(pid: str, body: SendMessage) -> dict[str, Any]:
        """Open a conversation with its first message."""
        conversations = workspace.session(pid).conversations
        conversation = conversations.create()
        deliver(pid, conversation, body)
        conversations.keep(conversation)
        return conversation.summary()

    @routes.put("/{cid}")
    async def rename(pid: str, cid: str, body: RenameConversation) -> dict[str, Any]:
        conversation = workspace.session(pid).conversations.get(cid)
        conversation.rename(body.title)
        return conversation.summary()

    @routes.delete("/{cid}", status_code=204)
    async def delete(pid: str, cid: str) -> None:
        await workspace.session(pid).conversations.delete(cid)

    @routes.post("/{cid}/messages", status_code=202)
    async def send(pid: str, cid: str, body: SendMessage) -> None:
        deliver(pid, workspace.session(pid).conversations.get(cid), body)

    @routes.post("/{cid}/stop", status_code=204)
    async def stop(pid: str, cid: str) -> None:
        await workspace.session(pid).conversations.get(cid).stop()

    @routes.get("/{cid}/events")
    async def events(pid: str, cid: str) -> StreamingResponse:
        return event_stream(workspace.session(pid).conversations.get(cid).updates())

    return routes
