"""Authentication endpoints: register, login, logout (AC-1.1 .. AC-1.3)."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from .. import db, deps, errors, security, validation
from ..store import users

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _db_path(request: Request) -> str | None:
    return getattr(request.app.state, "db_path", None)


@router.post("/register", status_code=201)
def register(request: Request,
             body: dict[str, Any] = Depends(deps.parse_json_body)
             ) -> dict[str, str]:
    """Create a user account (public).

    - Email is validated, lowercased, and unique case-insensitively.
    - Duplicate email -> 422 VALIDATION_ERROR without creating a second record.
    - The response never includes the password or its hash.
    """
    email, password, display_name = validation.parse_register(body)
    try:
        with db.get_connection(_db_path(request)) as conn:
            row = users.create_user(conn, email, password, display_name)
            return users.to_public(row)
    except sqlite3.IntegrityError as exc:
        raise errors.validation_error(
            "Request validation failed",
            [{"field": "email", "reason": "is already registered"}],
        ) from exc


@router.post("/login")
def login(request: Request,
          body: dict[str, Any] = Depends(deps.parse_json_body)
          ) -> dict[str, Any]:
    """Authenticate credentials and mint an opaque bearer token (public).

    Wrong password and unknown email yield the identical generic 401 body
    (AC-1.2, SEC-002). A burst beyond the configured threshold returns 429.
    """
    email, password = validation.parse_login(body)

    if not deps.login_limiter.check(email):
        raise errors.rate_limited_error()

    with db.get_connection(_db_path(request)) as conn:
        user = users.find_by_email_lc(conn, email)
        if user is None:
            # Flatten timing: spend comparable work to a real verification.
            security.burn_password_check(password)
            raise errors.authentication_failed_error()
        if not security.verify_password(password, user["password_hash"]):
            raise errors.authentication_failed_error()
        token = users.create_session(conn, user["id"])
        return {"token": token, "user": users.to_public(user)}


@router.post("/logout", status_code=204, response_class=Response)
def logout(request: Request,
           _user: sqlite3.Row = Depends(deps.get_current_user)) -> Response:
    """Invalidate exactly the bearer token used for this request (AC-1.3).

    Sibling sessions (other tokens) for the same user remain valid.
    """
    token = getattr(request.state, "token", None)
    if not token:
        raise errors.unauthenticated_error()
    with db.get_connection(_db_path(request)) as conn:
        users.delete_session_by_token(conn, token)
    return Response(status_code=204)
