"""Conversations of a project."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import Response, StreamingResponse

from t4science import attachments
from t4science.agents.prompt import framed
from t4science.api.schemas import Decide, RenameConversation, SendMessage
from t4science.api.streams import event_stream
from t4science.chat import Conversation
from t4science.data import documents
from t4science.errors import InvalidInputError, T4Error
from t4science.mcp_server import shrink_png
from t4science.settings import ANSWER_LANGUAGES
from t4science.workspace import Workspace


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter(prefix="/projects")
    one = "/{pid}/conversations"

    def deliver(pid: str, conversation: Conversation, body: SendMessage) -> None:
        session = workspace.session(pid)
        image = None
        if body.figure and body.attach_image:
            image = shrink_png(session.figures.export(body.figure, "figure.png"))
        given = ((f.name, f.data) for f in body.files)
        files = attachments.checked(given, conversation.files())
        settings = workspace.settings.load()
        prompt = framed(
            body.text,
            figure=body.figure,
            document=body.document,
            language=ANSWER_LANGUAGES.get(settings.answer_language, ""),
            personal=settings.instructions,
            project=session.project.preferences().instructions,
            style=session.figures.current_template(body.figure),
            files=map(conversation.place, files),
            untitled=workspace.entry(pid).untitled,
        )
        conversation.send(body.text, prompt, body.choice(), image, files)
        workspace.settings.choose(body.provider, body.model, body.effort)

    @routes.post("/start", status_code=201)
    async def begin(body: SendMessage) -> dict[str, Any]:
        """Create a project from its first message."""
        pid = workspace.begin(request=body.text).id
        try:
            conversation = await start(pid, body)
        except T4Error:
            await workspace.give_up(pid)
            raise
        return {"project": pid, "conversation": conversation["id"]}

    @routes.post(one, status_code=201)
    async def start(pid: str, body: SendMessage) -> dict[str, Any]:
        """Open a conversation with its first message."""
        conversations = workspace.session(pid).conversations
        conversation = conversations.create()
        deliver(pid, conversation, body)
        conversations.keep(conversation)
        return conversation.summary()

    @routes.put(one + "/{cid}")
    async def rename(pid: str, cid: str, body: RenameConversation) -> dict[str, Any]:
        conversation = workspace.session(pid).conversations.get(cid)
        conversation.rename(body.title)
        return conversation.summary()

    @routes.delete(one + "/{cid}", status_code=204)
    async def delete(pid: str, cid: str) -> None:
        await workspace.session(pid).conversations.delete(cid)

    @routes.post(one + "/{cid}/messages", status_code=202)
    async def send(pid: str, cid: str, body: SendMessage) -> None:
        deliver(pid, workspace.session(pid).conversations.get(cid), body)

    @routes.get(one + "/{cid}/files/{name}")
    def given_file(pid: str, cid: str, name: str) -> Response:
        """File given with a message. Only pictures and PDF files can be shown."""
        path = workspace.session(pid).conversations.get(cid).file(name)
        if documents.is_picture(path):
            return Response(documents.picture(path.read_bytes()).png, media_type="image/png")
        if path.suffix.lower() == ".pdf":
            return Response(path.read_bytes(), media_type="application/pdf")
        raise InvalidInputError("Only a PDF or a picture can be shown.")

    @routes.post(one + "/{cid}/requests/{index}", status_code=204)
    async def decide(pid: str, cid: str, index: int, body: Decide) -> None:
        """Answer to a request of the agent."""
        workspace.session(pid).conversations.get(cid).decide(index, allow=body.allow)

    @routes.post(one + "/{cid}/stop", status_code=204)
    async def stop(pid: str, cid: str) -> None:
        await workspace.session(pid).conversations.get(cid).stop()

    @routes.get(one + "/{cid}/events")
    async def events(pid: str, cid: str) -> StreamingResponse:
        updates = workspace.session(pid).conversations.get(cid).updates()
        return event_stream(updates, workspace.closing)

    return routes
