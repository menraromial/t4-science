"""Application HTTP locale. Les règles métier sont dans les modules qu'elle appelle."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, Final

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from t4science.api.schemas import OpenProject, SaveScript, SendMessage, SetFormat, SetMode
from t4science.data import reader
from t4science.errors import BusyError, InvalidInputError, NotFoundError, T4Error
from t4science.figures.explanation import TITLES, format_result, render
from t4science.figures.report import RunResult, list_defects
from t4science.figures.store import Figure, FigureStore
from t4science.figures.style import Style
from t4science.figures.templates import load_templates
from t4science.mcp_server import shrink_png
from t4science.project import Project
from t4science.workspace import Workspace

logger = logging.getLogger(__name__)

STATUS: Final = {NotFoundError: 404, InvalidInputError: 422, BusyError: 409}
LOCAL_HOSTS: Final = {"127.0.0.1", "localhost", "testserver"}
CSP: Final = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


def _project_view(project: Project) -> dict[str, Any]:
    return {"root": str(project.root), "name": project.root.name, "mode": project.mode()}


def _figure_view(figure: Figure) -> dict[str, Any]:
    hidden = {"report", "results", "explanation", "explanation_stale", "explanation_restyled"}
    hidden.add("style")
    view = {k: v for k, v in asdict(figure).items() if k not in hidden}
    report = figure.report
    view["report"] = report and {
        "width_mm": report.largeur_mm,
        "height_mm": report.hauteur_mm,
        "defects": list_defects(report.defauts, with_detail=True),
    }
    view["results"] = [
        {"key": r.cle, "group": r.groupe, "value": format_result(r)} for r in figure.results
    ]
    view["explanation"] = _explanation_view(figure)
    return view


def _explanation_view(figure: Figure) -> dict[str, Any] | None:
    saved = figure.explanation
    if saved is None:
        return None
    results = saved.resultats if figure.explanation_stale else figure.results
    texts = saved.explication.model_dump()
    return {
        "stale": figure.explanation_stale,
        "restyled": figure.explanation_restyled,
        "sections": [
            {"id": key, "title": title, "text": render(texts[key], results)}
            for key, title in TITLES.items()
            if texts[key].strip()
        ],
    }


def _run_view(result: RunResult) -> dict[str, Any]:
    return {"ok": result.ok, "output": result.output}


def create_app(workspace: Workspace, web_dir: Path | None = None) -> FastAPI:
    """Assemble l'application."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        workspace.live.close()

    app = FastAPI(
        title="T4 Science", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    _add_guards(app)
    _add_project_routes(app, workspace)
    _add_figure_routes(app, workspace)
    _add_style_routes(app, workspace)
    _add_chat_routes(app, workspace)
    if web_dir is not None and web_dir.is_dir():
        app.mount("/", StaticFiles(directory=web_dir, html=True))
    return app


def _add_guards(app: FastAPI) -> None:
    @app.middleware("http")
    async def only_local(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """L'application exécute du code : aucun autre site ne doit pouvoir l'appeler."""
        foreign = request.headers.get("sec-fetch-site", "same-origin") not in {
            "same-origin",
            "none",
        }
        unsafe = request.method not in {"GET", "HEAD"}
        if (
            request.url.hostname not in LOCAL_HOSTS
            or foreign
            or (unsafe and request.headers.get("x-t4") != "1")
        ):
            return JSONResponse({"detail": "Requête refusée."}, status_code=403)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(T4Error)
    async def expected_error(_: Request, error: T4Error) -> JSONResponse:
        status = next((s for kind, s in STATUS.items() if isinstance(error, kind)), 500)
        return JSONResponse({"detail": str(error)}, status_code=status)


def _add_project_routes(app: FastAPI, workspace: Workspace) -> None:
    @app.get("/api/state")
    def state() -> dict[str, Any]:
        return {
            "project": _project_view(workspace.project) if workspace.is_open else None,
            "recent": workspace.recent(),
            "home": str(Path.home()),
            "templates": load_templates(),
        }

    @app.get("/api/folders")
    def folders(path: str = "") -> dict[str, Any]:
        """Sous-dossiers, pour choisir un projet sans taper son chemin."""
        base = Path(path or Path.home()).expanduser().resolve()
        try:
            names = sorted(
                (p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")),
                key=str.lower,
            )
        except OSError as error:
            raise NotFoundError("Ce dossier ne peut pas être lu.") from error
        return {"path": str(base), "parent": str(base.parent), "folders": names}

    @app.post("/api/project")
    async def open_project(body: OpenProject) -> dict[str, Any]:
        return _project_view(await workspace.open(body.path))

    @app.put("/api/project/mode")
    def set_mode(body: SetMode) -> dict[str, Any]:
        workspace.project.set_mode(body.mode)
        return _project_view(workspace.project)

    @app.get("/api/files")
    def files() -> list[dict[str, Any]]:
        return [asdict(f) for f in workspace.project.files()]

    @app.get("/api/data/profile")
    def data_profile(path: str, member: str = "") -> dict[str, Any]:
        return asdict(reader.profile(workspace.project.resolve(path), member))

    @app.get("/api/data/preview")
    def data_preview(
        path: str,
        member: str = "",
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
    ) -> dict[str, Any]:
        return asdict(reader.preview(workspace.project.resolve(path), member, offset, limit))


def _add_figure_routes(app: FastAPI, workspace: Workspace) -> None:
    @app.get("/api/figures")
    def figures() -> list[str]:
        return workspace.figures.names()

    @app.get("/api/figures/{name}")
    def figure(name: str) -> dict[str, Any]:
        return _figure_view(workspace.figures.get(name))

    @app.put("/api/figures/{name}/script")
    def save_script(name: str, body: SaveScript) -> dict[str, Any]:
        workspace.figures.write_script(name, body.script)
        return _run_view(workspace.figures.run(name))

    @app.put("/api/figures/{name}/format")
    def set_format(name: str, body: SetFormat) -> dict[str, Any]:
        workspace.figures.get(name)
        workspace.figures.set_format(
            name, body.template, body.width, decimal_comma=body.decimal_comma
        )
        return _run_view(workspace.figures.run(name))

    @app.post("/api/figures/{name}/restore")
    def restore(name: str) -> dict[str, Any]:
        workspace.figures.restore_previous(name)
        return _run_view(workspace.figures.run(name))

    @app.get("/api/figures/{name}/export/{filename}")
    def export(name: str, filename: str, download: bool = False) -> FileResponse:
        path = workspace.figures.export(name, filename)
        return FileResponse(
            path,
            filename=f"{name}{path.suffix}" if download else None,
            headers={"Cache-Control": "no-cache"},
        )


def _style_view(figures: FigureStore, name: str) -> dict[str, Any]:
    preview = figures.preview(name)
    return {
        "style": figures.get(name).style.as_json(),
        "preview": preview and {"svg": preview.svg} | preview.description,
    }


def _add_style_routes(app: FastAPI, workspace: Workspace) -> None:
    @app.get("/api/figures/{name}/style")
    def style(name: str) -> dict[str, Any]:
        return _style_view(workspace.figures, name)

    @app.put("/api/figures/{name}/style")
    def set_style(name: str, body: Style) -> dict[str, Any]:
        """Aperçu d'une retouche. Les exports suivent à l'appel de `style/export`."""
        result = workspace.figures.set_style(name, body)
        return _run_view(result) | _style_view(workspace.figures, name)

    @app.post("/api/figures/{name}/style/export")
    def export_style(name: str) -> dict[str, Any]:
        return _run_view(workspace.figures.refresh(name))


def _add_chat_routes(app: FastAPI, workspace: Workspace) -> None:
    @app.post("/api/chat", status_code=202)
    async def send(body: SendMessage) -> None:
        text, image = body.text, None
        if body.figure:
            text = f"[Figure affichée à l'écran : {body.figure}]\n{text}"
            if body.attach_image:
                image = shrink_png(workspace.figures.export(body.figure, "figure.png"))
        workspace.conversation.send(body.text, text, image)

    @app.post("/api/chat/stop", status_code=204)
    async def stop() -> None:
        await workspace.conversation.stop()

    @app.post("/api/chat/reset", status_code=204)
    async def reset() -> None:
        await workspace.conversation.reset()

    @app.get("/api/chat/events")
    async def events() -> StreamingResponse:
        conversation = workspace.conversation

        async def stream() -> AsyncIterator[str]:
            async for update in conversation.updates():
                yield ": ok\n\n" if update is None else f"data: {json.dumps(update)}\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream")
