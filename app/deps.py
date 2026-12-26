"""FastAPI dependencies: strict JSON-body parsing and bearer authentication."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import Request

from . import config, db, errors
from .rate_limit import SlidingWindowLimiter
from .store import users, workspaces

# Module-level limiter shared by the app process (SEC-002 brute-force control).
login_limiter = SlidingWindowLimiter(config.LOGIN_RATE_LIMIT_MAX,
                                     config.LOGIN_RATE_LIMIT_WINDOW_S)


async def parse_json_body(request: Request) -> dict[str, Any]:
    """Parse the request body strictly into a JSON object.

    - Missing or empty body is treated as `{}`.
    - Malformed JSON syntax -> 400 VALIDATION_ERROR (AC-7.1).
    - Top-level JSON value that is not an object -> 422 VALIDATION_ERROR.
    - Payloads over the configured size cap -> 422 VALIDATION_ERROR (NFR-006).
    """
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > config.MAX_BODY_BYTES:
                raise errors.validation_error(
                    "Request body exceeds the maximum allowed size")
        except ValueError as exc:
            raise errors.validation_error(
                "Invalid Content-Length header") from exc

    raw = await request.body()
    if not raw:
        return {}

    if len(raw) > config.MAX_BODY_BYTES:
        raise errors.validation_error(
            "Request body exceeds the maximum allowed size")

    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise errors.malformed_json_error() from exc

    if not isinstance(parsed, dict):
        raise errors.validation_error("Request body must be a JSON object")
    return parsed


def _extract_bearer_token(request: Request) -> str:
    header = request.headers.get("authorization")
    if not header:
        raise errors.unauthenticated_error()
    parts = header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise errors.unauthenticated_error()
    return parts[1].strip()


def get_current_user(request: Request) -> sqlite3.Row:
    """Resolve the bearer token to a live user row or raise 401.

    A token invalidated by logout is rejected immediately (SEC-003, AC-1.3).
    """
    token = _extract_bearer_token(request)
    with db.get_connection(getattr(request.app.state, "db_path", None)) as conn:
        session = users.find_session_by_token(conn, token)
        if session is None:
            raise errors.unauthenticated_error()
        user = users.find_by_id(conn, session["user_id"])
        if user is None:
            raise errors.unauthenticated_error()
    request.state.token = token
    return user


def _db_path(request: Request) -> str | None:
    return getattr(request.app.state, "db_path", None)


def _resolve_workspace(conn: sqlite3.Connection, workspace_id: str
                       ) -> sqlite3.Row:
    """Fetch the workspace row or raise 404 (no existence leak)."""
    workspace = workspaces.find_workspace(conn, workspace_id)
    if workspace is None:
        raise errors.not_found_error()
    return workspace


def require_workspace_member(wid: str, request: Request
                             ) -> sqlite3.Row:
    """Dependency: caller must be a current member of `{wid}` (AC-2.6).

    Non-members and unknown workspaces receive an identical `404 NOT_FOUND`
    with no indication of whether the workspace exists (SEC-010, SEC-012).
    Role changes take effect on the very next request because membership is
    re-read from the database on every call (AC-2.4, AC-2.9).
    """
    user = get_current_user(request)
    with db.get_connection(_db_path(request)) as conn:
        _resolve_workspace(conn, wid)
        member = workspaces.find_member(conn, wid, user["id"])
        if member is None:
            raise errors.not_found_error()
    request.state.workspace_id = wid
    return member


def require_workspace_admin(wid: str, request: Request
                            ) -> sqlite3.Row:
    """Dependency: caller must be a current `ADMIN` of `{wid}` (SEC-014).

    Non-member -> 404, MEMBER -> 403, ADMIN -> membership row. Evaluated
    per-request, so a demotion is enforced immediately (AC-2.4, AC-2.9).
    """
    user = get_current_user(request)
    with db.get_connection(_db_path(request)) as conn:
        _resolve_workspace(conn, wid)
        member = workspaces.require_admin(conn, wid, user["id"])
    request.state.workspace_id = wid
    return member


def parse_page_params(request: Request) -> tuple[int, int]:
    """Read `page` (>=1) and `page_size` (1-100) query params with defaults.

    Invalid values are a semantic violation -> 422 VALIDATION_ERROR.
    """
    def _int_param(name: str, default: int, minimum: int,
                   maximum: int | None) -> int:
        raw = request.query_params.get(name)
        if raw is None or raw == "":
            return default
        try:
            value = int(raw)
        except ValueError as exc:
            raise errors.validation_error(
                "Request validation failed",
                [{"field": name, "reason": "must be an integer"}],
            ) from exc
        if value < minimum or (maximum is not None and value > maximum):
            reason = (f"must be between {minimum} and {maximum}"
                      if maximum is not None else f"must be >= {minimum}")
            raise errors.validation_error(
                "Request validation failed",
                [{"field": name, "reason": reason}],
            )
        return value

    page = _int_param("page", config.PAGE_DEFAULT, config.PAGE_DEFAULT, None)
    page_size = _int_param("page_size", config.PAGE_SIZE_DEFAULT,
                           config.PAGE_SIZE_MIN, config.PAGE_SIZE_MAX)
    return page, page_size
