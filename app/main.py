"""FastAPI application factory.

Responsibilities:
- Construct the app for a given SQLite database path (`create_app(db_path)`).
- Run boot-time, idempotent schema migrations (04-TECHNICAL-CONSTRAINTS.md).
- Enforce the standard error envelope on every error (400..500, AC-7.2).
- Provide strict 404/405 handling and generic 500 masking (SEC-024).
- Configure a restrictive CORS policy (SEC-025: no wildcard + credentials).
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import config, db, errors
from .routers import auth, health, me, workspace_resources, workspaces

logger = logging.getLogger("issuetrack")

# Restrictive CORS policy: explicit local origins, credentials NOT combined
# with a wildcard (SEC-025). Configurable via a comma-separated env string.
_DEFAULT_ALLOWED_ORIGINS = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]

# Static browser UI assets (AC-7.3). Resolved relative to the repo root so the
# app works regardless of the process working directory.
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def _allowed_origins() -> list[str]:
    raw = os.environ.get("IT_CORS_ORIGINS", "")
    if raw.strip():
        return [o.strip() for o in raw.split(",") if o.strip()]
    return _DEFAULT_ALLOWED_ORIGINS


def create_app(db_path: str | None = None) -> FastAPI:
    """Build the FastAPI app against `db_path` (defaults to config.DB_PATH)."""
    resolved_db_path = db_path or config.DB_PATH
    config.ensure_parent_dir(resolved_db_path)
    db.migrate(resolved_db_path)

    app = FastAPI(
        title="IssueTrack Lite v2",
        version="0.1.0",
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    app.state.db_path = resolved_db_path

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_allowed_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    # --- Standard error envelope handlers (AC-7.2) -----------------------
    @app.exception_handler(errors.ApiError)
    async def _api_error_handler(_request: Request,
                                 exc: errors.ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code,
                            content=exc.to_payload())

    @app.exception_handler(RequestValidationError)
    async def _request_validation_handler(
        _request: Request, exc: RequestValidationError) -> JSONResponse:
        details = []
        for err in exc.errors():
            loc = ".".join(str(p) for p in err.get("loc", []) if p != "body")
            details.append({"field": loc or "body",
                            "reason": err.get("msg", "invalid")})
        payload = errors.validation_error(
            "Request validation failed", details or None).to_payload()
        return JSONResponse(status_code=422, content=payload)

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        _request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return JSONResponse(status_code=404,
                                content=errors.not_found_error().to_payload())
        if exc.status_code == 405:
            return JSONResponse(
                status_code=405,
                content={"error": {"code": "METHOD_NOT_ALLOWED",
                                   "message": "Method not allowed"}})
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": "ERROR",
                               "message": "Request failed"}})

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(
        _request: Request, exc: Exception) -> JSONResponse:
        # Log a safe operational message only; never leak details (SEC-024).
        logger.error("Unhandled server error: %s", type(exc).__name__)
        return JSONResponse(status_code=500,
                            content=errors.internal_error().to_payload())

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(workspaces.router)
    app.include_router(workspace_resources.router)

    # --- Static browser UI (AC-7.3) --------------------------------------
    # `GET /` serves the single-page shell; `/static/*` serves the CSS/JS
    # bundle. Only these two paths are UI-facing: every other unknown path
    # (including `/api/*`) still falls through to the JSON error envelope
    # handlers above, so JSON clients are never handed HTML (AC-7.2).
    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)),
                  name="static")

        @app.get("/", include_in_schema=False)
        def _index() -> FileResponse:
            return FileResponse(STATIC_DIR / "index.html",
                                media_type="text/html; charset=utf-8")

    return app
