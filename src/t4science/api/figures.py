"""Figures of a project."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse

from t4science.api.schemas import SaveScript, SetFormat
from t4science.figures.explanation import SECTIONS, format_result, render
from t4science.figures.report import RunResult, list_defects
from t4science.figures.store import Figure, FigureStore
from t4science.figures.style import Style
from t4science.i18n import Language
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


def _run_view(result: RunResult) -> dict[str, Any]:
    return {"ok": result.ok, "output": result.output}


def _style_view(figures: FigureStore, name: str) -> dict[str, Any]:
    preview = figures.preview(name)
    return {
        "style": figures.get(name).style.as_json(),
        "preview": preview and {"svg": preview.svg} | preview.description,
    }


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter(prefix="/projects/{pid}/figures")

    def store(pid: str) -> FigureStore:
        return workspace.session(pid).figures

    @routes.get("")
    def figures(pid: str) -> list[str]:
        return store(pid).names()

    @routes.get("/{name}")
    def figure(pid: str, name: str) -> dict[str, Any]:
        return _figure_view(store(pid).get(name), workspace.settings.load().language)

    @routes.put("/{name}/script")
    def save_script(pid: str, name: str, body: SaveScript) -> dict[str, Any]:
        store(pid).write_script(name, body.script)
        return _run_view(store(pid).run(name))

    @routes.put("/{name}/format")
    def set_format(pid: str, name: str, body: SetFormat) -> dict[str, Any]:
        store(pid).get(name)
        store(pid).set_format(name, body.template, body.width, decimal_comma=body.decimal_comma)
        return _run_view(store(pid).run(name))

    @routes.post("/{name}/restore")
    def restore(pid: str, name: str) -> dict[str, Any]:
        store(pid).restore_previous(name)
        return _run_view(store(pid).run(name))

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
        return _run_view(result) | _style_view(store(pid), name)

    @routes.post("/{name}/style/export")
    def export_style(pid: str, name: str) -> dict[str, Any]:
        return _run_view(store(pid).refresh(name))

    return routes
