"""Projects, their folders and their data."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Final

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from t4science.api.schemas import ChangeProject, CreateProject
from t4science.api.streams import event_stream
from t4science.data import reader
from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.templates import is_valid_format, load_templates
from t4science.workspace import Workspace

PLACES: Final = ("Documents", "Desktop", "Downloads", "Bureau", "Téléchargements")


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter()

    def one(identifier: str) -> dict[str, Any]:
        return next(p for p in workspace.overview() if p["id"] == identifier)

    @routes.get("/state")
    def state() -> dict[str, Any]:
        home = Path.home()
        return {
            "home": str(home),
            "places": [str(home / p) for p in PLACES if (home / p).is_dir()],
            "templates": load_templates(),
        }

    @routes.get("/events")
    async def events() -> StreamingResponse:
        """List of the projects and of their conversations, at each change."""
        return event_stream(workspace.updates())

    @routes.get("/folders")
    def folders(path: str = "") -> dict[str, Any]:
        """Subfolders, to choose a project without typing its path."""
        base = Path(path or Path.home()).expanduser().resolve()
        try:
            entries = sorted(
                (p for p in base.iterdir() if p.name[0] != "."), key=lambda p: p.name.lower()
            )
            names = [p.name for p in entries if p.is_dir()]
        except OSError as error:
            raise NotFoundError("This folder cannot be read.") from error
        files = len(entries) - len(names)
        return {"path": str(base), "parent": str(base.parent), "folders": names, "files": files}

    @routes.get("/projects")
    async def projects() -> list[dict[str, Any]]:
        return workspace.overview()

    @routes.post("/projects", status_code=201)
    async def create(body: CreateProject) -> dict[str, Any]:
        return one(workspace.add(body.folders, body.name).id)

    @routes.post("/projects/{pid}/open")
    async def opened(pid: str) -> dict[str, Any]:
        workspace.touch(pid)
        return one(pid)

    @routes.put("/projects/{pid}")
    async def change(pid: str, body: ChangeProject) -> dict[str, Any]:
        project = workspace.session(pid).project
        changes = body.model_dump(
            include={"mode", "template", "width", "instructions"}, exclude_none=True
        )
        if changes.get("template") and not is_valid_format(
            changes["template"], changes.get("width", "")
        ):
            raise InvalidInputError("This template does not exist in this width.")
        if changes:
            project.set_preferences(**changes)
        workspace.change(pid, name=body.name, folders=body.folders)
        return one(pid)

    @routes.delete("/projects/{pid}", status_code=204)
    async def remove(pid: str) -> None:
        await workspace.remove(pid)

    @routes.get("/projects/{pid}/files")
    def files(pid: str) -> list[dict[str, Any]]:
        return [asdict(f) for f in workspace.session(pid).project.files()]

    @routes.get("/projects/{pid}/data/profile")
    def data_profile(pid: str, path: str, member: str = "") -> dict[str, Any]:
        return asdict(reader.profile(workspace.session(pid).project.resolve(path), member))

    @routes.get("/projects/{pid}/data/preview")
    def data_preview(
        pid: str,
        path: str,
        member: str = "",
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> dict[str, Any]:
        file = workspace.session(pid).project.resolve(path)
        return asdict(reader.preview(file, member, offset, limit))

    return routes
