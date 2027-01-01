"""LaTeX compilers of this machine, and the one that the application can download."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from t4science import machine
from t4science.latex.toolchain import NAMES, Toolchain, detail
from t4science.workspace import Workspace


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter(prefix="/latex")
    tectonic = workspace.tectonic

    @routes.get("")
    def state() -> dict[str, Any]:
        setup = workspace.latex()
        tools = Toolchain(setup)
        return {
            "engines": [
                {
                    "id": engine,
                    "name": NAMES[engine],
                    "detail": detail(path),
                    "path": str(path),
                    "own": str(path) == setup.own,
                }
                for engine, path in tools.engines().items()
            ],
            "folder_holds": not setup.folder or tools.folder_holds(),
            "install": machine.latex_command(),
            "tectonic": tectonic.state(),
        }

    @routes.post("/tectonic", status_code=202)
    async def download() -> None:
        tectonic.download()

    @routes.delete("/tectonic/download", status_code=204)
    async def cancel() -> None:
        await tectonic.cancel()

    @routes.delete("/tectonic", status_code=204)
    def delete() -> None:
        tectonic.delete()

    return routes
