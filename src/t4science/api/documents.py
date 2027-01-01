"""LaTeX documents of a project, and the styles they can have."""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse, Response

from t4science.api.schemas import (
    BringDocument,
    ChangeDocument,
    ChangeDocumentStyle,
    CreateDocument,
    CreateDocumentStyle,
    GiveFiles,
    SaveSource,
)
from t4science.data import documents as pages
from t4science.errors import InvalidInputError, NotFoundError
from t4science.i18n import Language
from t4science.latex.preview import try_style
from t4science.latex.store import Compiled, Document, DocumentStore, mark_of
from t4science.latex.styles import PREVIEW, DocumentStyle, checked_files, is_text
from t4science.latex.toolchain import Toolchain
from t4science.workspace import Workspace


def _compiled_view(compiled: Compiled | None, language: Language) -> dict[str, Any] | None:
    if compiled is None:
        return None
    view = compiled.model_dump(exclude={"problems", "mark"})
    return view | {"problems": [p.view(language) for p in compiled.problem_list()]}


def _view(document: Document, pictures: dict[str, int], language: Language) -> dict[str, Any]:
    return {
        "name": document.name,
        **document.description.model_dump(exclude={"drawn", "by_tools"}),
        "files": [
            {"name": name, "size": size, "text": is_text(name)} for name, size in document.files
        ],
        "pictures": [{"name": name, "pages": count} for name, count in pictures.items()],
        "figures": document.figures,
        "updated": document.updated,
        "compiled": _compiled_view(document.compiled, language),
    }


def router(workspace: Workspace) -> APIRouter:
    routes = APIRouter()
    _add_documents(routes, workspace)
    _add_styles(routes, workspace)
    return routes


def _add_documents(routes: APIRouter, workspace: Workspace) -> None:
    base = "/projects/{pid}/documents"

    def store(pid: str) -> DocumentStore:
        return workspace.session(pid).documents

    def view(pid: str, name: str) -> dict[str, Any]:
        found = store(pid)
        language = workspace.settings.load().language
        return _view(found.get(name), found.pictures(name), language)

    @routes.get(base)
    def documents(pid: str) -> dict[str, Any]:
        return {
            "available": bool(Toolchain(workspace.latex()).engines()),
            "documents": [view(pid, name) for name in store(pid).names()],
        }

    @routes.post(base, status_code=201)
    def create(pid: str, body: CreateDocument) -> dict[str, Any]:
        library = workspace.document_styles
        name = store(pid).create(
            body.title,
            library.get(body.style),
            library.files(body.style),
            body.figures,
            author=body.author,
            language=body.language,
        )
        return view(pid, name)

    @routes.post(f"{base}/files", status_code=201)
    def bring(pid: str, body: BringDocument) -> dict[str, Any]:
        """Copy a document written elsewhere into the project."""
        return view(pid, store(pid).bring([(f.name, f.data) for f in body.files], body.title))

    @routes.get(f"{base}/{{name}}")
    def document(pid: str, name: str) -> dict[str, Any]:
        return view(pid, name)

    @routes.put(f"{base}/{{name}}")
    def change(pid: str, name: str, body: ChangeDocument) -> dict[str, Any]:
        store(pid).change(name, body.model_dump(exclude_none=True))
        return view(pid, name)

    @routes.delete(f"{base}/{{name}}", status_code=204)
    def remove(pid: str, name: str) -> None:
        store(pid).remove(name)

    @routes.post(f"{base}/{{name}}/compile")
    def compile_(pid: str, name: str) -> dict[str, Any]:
        store(pid).compile(name)
        return view(pid, name)

    @routes.get(f"{base}/{{name}}/pages/{{page}}")
    def page_image(
        pid: str, name: str, page: int, width: Annotated[int, Query(ge=40, le=4000)] = 1000
    ) -> Response:
        image = pages.pdf_page(store(pid).pdf(name), page, width)
        # the address holds the date of the PDF: the same one always shows the same page
        return Response(image, media_type="image/png", headers={"Cache-Control": "max-age=3600"})

    @routes.get(f"{base}/{{name}}/pdf")
    def pdf(pid: str, name: str, download: bool = False) -> FileResponse:
        return FileResponse(
            store(pid).pdf(name),
            media_type="application/pdf",
            filename=f"{name}.pdf" if download else None,
            headers={"Cache-Control": "no-cache"},
        )

    @routes.get(f"{base}/{{name}}/zip")
    def archive(pid: str, name: str) -> Response:
        return Response(
            store(pid).archive(name),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{name}.zip"'},
        )

    @routes.get(f"{base}/{{name}}/source-at")
    def source_at(pid: str, name: str, page: int, x: float, y: float) -> dict[str, Any] | None:
        """Source of a place of a page, in points from its top left corner."""
        found = store(pid).source_at(name, page, x, y)
        return {"file": found[0], "line": found[1]} if found else None

    @routes.get(f"{base}/{{name}}/place")
    def place(pid: str, name: str, file: str, line: int) -> dict[str, Any] | None:
        """Where a line of a source is printed."""
        found = store(pid).place_of(name, file, line)
        return asdict(found) if found else None

    @routes.get(f"{base}/{{name}}/passage/{{figure}}")
    def passage(pid: str, name: str, figure: str) -> dict[str, str]:
        """LaTeX to insert to show a figure of the project."""
        return {"text": store(pid).passage(name, figure)}

    @routes.get(f"{base}/{{name}}/versions")
    def versions(pid: str, name: str) -> list[dict[str, Any]]:
        return store(pid).versions(name)

    @routes.post(f"{base}/{{name}}/versions/{{version}}")
    def restore(pid: str, name: str, version: str) -> dict[str, str]:
        return {"file": store(pid).restore(name, version)}

    @routes.post(f"{base}/{{name}}/files")
    def add(pid: str, name: str, body: GiveFiles) -> list[str]:
        return store(pid).add(name, [(f.name, f.data) for f in body.files])

    @routes.post(f"{base}/{{name}}/pictures")
    def add_pictures(pid: str, name: str, body: GiveFiles) -> list[str]:
        """Add pictures or PDF files to show, and give the names they receive."""
        return store(pid).add_pictures(name, [(f.name, f.data) for f in body.files])

    @routes.get(f"{base}/{{name}}/pictures/{{file:path}}")
    def thumbnail(
        pid: str, name: str, file: str, width: Annotated[int, Query(ge=40, le=1000)] = 240
    ) -> Response:
        image = store(pid).thumbnail(name, file, width)
        return Response(image, media_type="image/png", headers={"Cache-Control": "no-cache"})

    @routes.get(f"{base}/{{name}}/files/{{file:path}}")
    def read(pid: str, name: str, file: str) -> dict[str, str]:
        text = store(pid).read(name, file)
        return {"text": text, "mark": mark_of(text)}

    @routes.put(f"{base}/{{name}}/files/{{file:path}}")
    def write(pid: str, name: str, file: str, body: SaveSource) -> dict[str, str]:
        return {"mark": store(pid).write(name, file, body.text, by="user", known=body.known)}

    @routes.delete(f"{base}/{{name}}/files/{{file:path}}", status_code=204)
    def remove_file(pid: str, name: str, file: str) -> None:
        store(pid).remove_file(name, file)


def _add_styles(routes: APIRouter, workspace: Workspace) -> None:
    library = workspace.document_styles

    def view(identifier: str, style: DocumentStyle) -> dict[str, Any]:
        folder = library.folder(identifier)
        picture = folder / PREVIEW
        return {
            "id": identifier,
            "own": identifier in library.own(),
            "preview": picture.stat().st_mtime if picture.is_file() else None,
            **style.model_dump(),
        }

    @routes.get("/document-styles")
    def styles() -> list[dict[str, Any]]:
        return [view(i, s) for i, s in library.all().items()]

    @routes.get("/document-styles/{identifier}/preview")
    def preview(identifier: str) -> FileResponse:
        path = library.folder(identifier) / PREVIEW
        if not path.is_file():
            raise NotFoundError("File not found: {path}", path=PREVIEW)
        return FileResponse(path, headers={"Cache-Control": "max-age=3600"})

    @routes.post("/document-styles", status_code=201)
    def create(body: CreateDocumentStyle) -> dict[str, Any]:
        """Add a style, then try it on a sample, which also gives its picture."""
        if body.document:
            files = workspace.session(body.project).documents.look(body.document)
        elif body.files:
            files = checked_files((f.name, f.data) for f in body.files)
        else:
            raise InvalidInputError("Give at least one .tex, .sty or .cls file.")
        style = DocumentStyle(
            name=body.name, kind=body.kind, notes=body.notes, figure_style=body.figure_style
        )
        identifier = library.save(style, files)
        return view(identifier, style) | check(identifier)

    @routes.post("/document-styles/{identifier}/check")
    def check(identifier: str) -> dict[str, Any]:
        """Problems of a style on the sample, and its picture."""
        language = workspace.settings.load().language
        setup = workspace.latex()
        if not Toolchain(setup).engines():
            return {"problems": [], "preview": None}
        trial = try_style(library.get(identifier), library.files(identifier), setup)
        picture = library.folder(identifier) / PREVIEW
        if trial.png and identifier in library.own():
            picture.write_bytes(trial.png)
        return {
            "problems": [p.view(language) for p in trial.problems],
            "preview": picture.stat().st_mtime if picture.is_file() else None,
        }

    @routes.put("/document-styles/{identifier}")
    def change(identifier: str, body: ChangeDocumentStyle) -> dict[str, Any]:
        library.change(identifier, body.model_dump(exclude_none=True))
        return view(identifier, library.get(identifier))

    @routes.delete("/document-styles/{identifier}", status_code=204)
    def remove(identifier: str) -> None:
        library.remove(identifier)
