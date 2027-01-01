"""Figure styles of the user."""

from __future__ import annotations

from fastapi import APIRouter

from t4science import fonts
from t4science.figures.templates import Template
from t4science.workspace import Workspace


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter(prefix="/styles")

    @routes.get("/fonts")
    def available_fonts() -> dict[str, list[str]]:
        """Fonts that a figure can use, and the usual ones among them."""
        names = list(fonts.installed())
        return {"usual": [name for name in fonts.USUAL if name in names], "all": names}

    @routes.post("", status_code=201)
    async def add(body: Template) -> dict[str, str]:
        return {"id": workspace.save_style("", body)}

    @routes.put("/{identifier}")
    async def change(identifier: str, body: Template) -> dict[str, str]:
        return {"id": workspace.save_style(identifier, body)}

    @routes.delete("/{identifier}", status_code=204)
    async def remove(identifier: str) -> None:
        workspace.remove_style(identifier)

    return routes
