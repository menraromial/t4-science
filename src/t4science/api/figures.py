"""Figures of a project."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse

from t4science.api.schemas import EditDiagram, KeepDiagram, NewDiagram, SaveScript, SetFormat
from t4science.errors import NotFoundError
from t4science.figures import changes, tikz
from t4science.figures.explanation import SECTIONS, format_result, render
from t4science.figures.models import diagrams
from t4science.figures.report import RunResult, list_defects
from t4science.figures.store import Figure, FigureStore
from t4science.figures.style import Style
from t4science.i18n import Language, translate
from t4science.workspace import Workspace


def _figure_view(figure: Figure, language: Language) -> dict[str, Any]:
    hidden = {"report", "results", "explanation", "explanation_stale", "explanation_restyled"}
    hidden.add("style")
    view = {k: v for k, v in asdict(figure).items() if k not in hidden}
    report = figure.report
    view["report"] = report and {
        "width_mm": report.width_mm,
        "height_mm": report.height_mm,
        "defects": list_defects(report.defects, with_detail=True, language=language),
    }
    view["results"] = [
        {"key": r.key, "group": r.group, "value": format_result(r, language)}
        for r in figure.results
    ]
    view["explanation"] = _explanation_view(figure, language)
    if figure.kind == "diagram":
        view["sketch"] = figure.sketch and figure.sketch.model_dump()
        view["elements"] = [e.model_dump() for e in tikz.elements(figure.script)]
    return view


def _explanation_view(figure: Figure, language: Language) -> dict[str, Any] | None:
    saved = figure.explanation
    if saved is None:
        return None
    results = saved.results if figure.explanation_stale else figure.results
    texts = saved.explanation.model_dump()
    return {
        "stale": figure.explanation_stale,
        "restyled": figure.explanation_restyled,
        "sections": [
            {"id": key, "text": render(texts[key], results, language)}
            for key in SECTIONS
            if texts[key].strip()
        ],
    }


def _run_view(result: RunResult, language: Language) -> dict[str, Any]:
    problems = [p.view(language) for p in result.problems]
    return {"ok": result.ok, "output": result.told(language), "problems": problems}


def _style_view(figures: FigureStore, name: str) -> dict[str, Any]:
    preview = figures.preview(name)
    figure = figures.get(name)
    return {
        "editable": figure.kind == "plot",
        "style": figure.style.as_json(),
        "script": figure.script,
        "lines": changes.places(figure.script) if figure.kind == "plot" else {},
        "preview": preview and {"svg": preview.svg} | preview.description,
    }


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter(prefix="/projects/{pid}/figures")

    def store(pid: str) -> FigureStore:
        return workspace.session(pid).figures

    def told(result: RunResult) -> dict[str, Any]:
        return _run_view(result, workspace.settings.load().language)

    @routes.get("")
    def figures(pid: str) -> list[str]:
        return store(pid).drawn()

    @routes.post("")
    def create_diagram(pid: str, body: NewDiagram) -> dict[str, Any]:
        """New diagram made from a model."""
        name = store(pid).create_diagram(body.name, workspace.models.source_of(body.model))
        return told(store(pid).run(name)) | {"name": name}

    @routes.get("/{name}")
    def figure(pid: str, name: str) -> dict[str, Any]:
        return _figure_view(store(pid).get(name), workspace.settings.load().language)

    @routes.put("/{name}/script")
    def save_script(pid: str, name: str, body: SaveScript) -> dict[str, Any]:
        store(pid).write_script(name, body.script, by_hand=body.by_hand)
        return told(store(pid).run(name))

    @routes.post("/{name}/model", status_code=201)
    def keep(pid: str, name: str, body: KeepDiagram) -> dict[str, str]:
        """Keep a diagram as a model, for every project."""
        return {"id": workspace.keep_model(pid, name, body.name, body.description)}

    @routes.put("/{name}/format")
    def set_format(pid: str, name: str, body: SetFormat) -> dict[str, Any]:
        store(pid).get(name)
        store(pid).set_format(name, body.template, body.width, decimal_comma=body.decimal_comma)
        return told(store(pid).run(name))

    @routes.post("/{name}/restore")
    def restore(pid: str, name: str) -> dict[str, Any]:
        store(pid).restore_previous(name)
        return told(store(pid).run(name))

    @routes.get("/{name}/export/{filename}")
    def export(pid: str, name: str, filename: str, download: bool = False) -> FileResponse:
        path = store(pid).export(name, filename)
        return FileResponse(
            path,
            filename=f"{name}{path.suffix}" if download else None,
            headers={"Cache-Control": "no-cache"},
        )

    @routes.get("/{name}/style")
    def style(pid: str, name: str) -> dict[str, Any]:
        return _style_view(store(pid), name)

    @routes.put("/{name}/style")
    def set_style(pid: str, name: str, body: Style) -> dict[str, Any]:
        """Preview of an edit. The exports follow at the call of `style/export`."""
        result = store(pid).set_style(name, body)
        return told(result) | _style_view(store(pid), name)

    @routes.post("/{name}/style/export")
    def export_style(pid: str, name: str) -> dict[str, Any]:
        return told(store(pid).refresh(name))

    return routes


def models(workspace: Workspace) -> APIRouter:
    """Models of diagrams, the same for every project."""
    routes = APIRouter(prefix="/diagrams")

    @routes.get("")
    def listed() -> list[dict[str, Any]]:
        """Those of the user first."""
        language = workspace.settings.load().language
        own = [
            {"id": i, "name": m.name, "description": m.description, "own": True}
            for i, m in workspace.models.own().items()
        ]
        shipped = [
            {"id": i, "name": "", "description": translate(d, language), "own": False}
            for i, d in diagrams().items()
        ]
        return own + shipped

    @routes.post("/edit")
    def edit(body: EditDiagram) -> dict[str, Any]:
        """Source after changes made on the image. Nothing is saved or drawn."""
        source = body.source
        for change in body.edits:
            source = tikz.apply(source, change)
        return {"source": source, "elements": [e.model_dump() for e in tikz.elements(source)]}

    @routes.delete("/{name}", status_code=204)
    def remove(name: str) -> None:
        workspace.models.remove(name)

    @routes.get("/{name}/picture")
    def picture(name: str) -> FileResponse:
        path = workspace.models.picture_of(name)
        if path is None or not path.is_file():
            raise NotFoundError("File not found: {path}", path=name)
        return FileResponse(path, headers={"Cache-Control": "no-cache"})

    return routes
