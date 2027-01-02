"""Local HTTP application. The rules are in the modules it calls."""

from __future__ import annotations

import hmac
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from t4science.api import chat, documents, figures, latex, projects, settings, signin, styles, voice
from t4science.errors import BusyError, InvalidInputError, NotFoundError, T4Error
from t4science.i18n import translate
from t4science.workspace import Workspace

STATUS: Final = {NotFoundError: 404, InvalidInputError: 422, BusyError: 409}
LOCAL_HOSTS: Final = {"127.0.0.1", "localhost", "testserver"}
COOKIE: Final = "t4_token"
CSP: Final = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


def create_app(
    workspace: Workspace, web_dir: Path | None = None, token: str | None = None
) -> FastAPI:
    """Assemble the application. With a token, only a browser that has received it can use it."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await workspace.close()

    app = FastAPI(
        title="T4 Science", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    _add_guards(app, workspace, token)
    for module in (settings, signin, styles, projects, figures, documents, latex, chat, voice):
        app.include_router(module.router(workspace), prefix="/api")
    app.include_router(figures.models(workspace), prefix="/api")
    if web_dir is not None and web_dir.is_dir():
        app.mount("/", StaticFiles(directory=web_dir, html=True))
    return app


def _add_guards(app: FastAPI, workspace: Workspace, token: str | None) -> None:
    def known(request: Request) -> bool:
        """True if the browser holds the token. Other programs of the machine do not have it."""
        given = request.cookies.get(COOKIE, "")
        return token is None or hmac.compare_digest(given.encode(), token.encode())

    @app.get("/api/login")
    def login(token: str = "", project: str = "") -> Response:
        """Address opened at startup: gives the token to the browser, then shows the interface."""
        place = f"/#/p/{project}" if project.isalnum() else "/"
        response = RedirectResponse(place, status_code=303)
        response.set_cookie(
            COOKIE, token, max_age=365 * 86400, httponly=True, samesite="strict", path="/"
        )
        return response

    @app.middleware("http")
    async def only_local(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """The application runs code: no other site may call it."""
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
            return JSONResponse({"detail": "Request refused."}, status_code=403)
        if request.url.path != "/api/login" and not known(request):
            language = workspace.settings.load().language
            text = translate(
                "Open T4 Science from the address printed by the t4 command.", language
            )
            return PlainTextResponse(text, status_code=401)
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/assets/") and response.status_code < 400:
            # their names change with their content
            response.headers["Cache-Control"] = "max-age=31536000, immutable"
        elif not request.url.path.startswith("/api/"):
            # a page kept by the browser would show the former interface after an update
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(T4Error)
    async def expected_error(_: Request, error: T4Error) -> JSONResponse:
        detail = error.localized(workspace.settings.load().language)
        status = next((s for kind, s in STATUS.items() if isinstance(error, kind)), 500)
        return JSONResponse({"detail": detail}, status_code=status)
