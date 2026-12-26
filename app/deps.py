"""FastAPI dependencies: strict JSON-body parsing and bearer authentication."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from fastapi import Request

from . import config, db, errors
from .rate_limit import SlidingWindowLimiter
from .store import users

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
