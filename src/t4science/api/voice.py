"""Speech to text."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from t4science.api.schemas import DownloadModel
from t4science.errors import InvalidInputError
from t4science.voice import MAX_BYTES
from t4science.workspace import Workspace


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter(prefix="/voice")
    voice = workspace.voice

    @routes.get("")
    def state() -> dict[str, Any]:
        """Speech models of this machine, and whether the chosen way is ready."""
        chosen = workspace.settings.load().voice
        ready = bool(chosen.provider) or voice.installed(chosen.model)
        return voice.state() | {"ready": ready}

    @routes.post("/download", status_code=202)
    async def download(body: DownloadModel) -> None:
        voice.download(body.model)

    @routes.delete("/download", status_code=204)
    async def cancel() -> None:
        await voice.cancel()

    @routes.delete("/models/{model}", status_code=204)
    async def delete(model: str) -> None:
        voice.delete(model)

    @routes.post("/transcribe")
    async def transcribe(request: Request) -> dict[str, str]:
        """Text of the recording in the body of the request."""
        sound = bytearray()
        async for chunk in request.stream():
            sound += chunk
            if len(sound) > MAX_BYTES:
                raise InvalidInputError("This recording is too long.")
        chosen = workspace.settings.load().voice
        if not chosen.provider:
            return {"text": await voice.local(bytes(sound), chosen.model, chosen.language)}
        provider = workspace.settings.provider(chosen.provider)
        key = workspace.settings.secrets(provider.id).api_key
        text = await voice.remote(
            bytes(sound), provider.base_url, key, chosen.model, chosen.language, provider.name
        )
        return {"text": text}

    return routes
