"""Sign-in to a provider in the browser."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter

from t4science.api.schemas import SendCode, StartSignIn
from t4science.workspace import Workspace


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter()
    sign_ins = workspace.sign_ins

    @routes.get("/sign-in/access")
    async def access(provider: str = "", preset: str = "") -> dict[str, Any]:
        """Ways to sign in to a saved provider or to a preset."""
        return asdict(await sign_ins.access(provider, preset))

    @routes.get("/sign-in")
    def view() -> dict[str, Any] | None:
        return sign_ins.view()

    @routes.post("/sign-in", status_code=202)
    async def start(body: StartSignIn) -> dict[str, Any] | None:
        await sign_ins.start(body.provider, body.preset, body.way)
        return sign_ins.view()

    @routes.post("/sign-in/code", status_code=204)
    async def send(body: SendCode) -> None:
        sign_ins.send(body.code)

    @routes.delete("/sign-in", status_code=204)
    async def cancel() -> None:
        await sign_ins.cancel()

    return routes
