"""Own-profile endpoints: GET /api/me, PATCH /api/me (AC-1.4)."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Request

from .. import db, deps, validation
from ..store import users

router = APIRouter(tags=["profile"])


@router.get("/api/me")
def get_me(user: sqlite3.Row = Depends(deps.get_current_user)
           ) -> dict[str, str]:
    return users.to_public(user)


@router.patch("/api/me")
def patch_me(
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    user: sqlite3.Row = Depends(deps.get_current_user),
) -> dict[str, str]:
    """Update the caller's own display_name only.

    Any other field in the payload (`id`, `email`, another user's identifier)
    is ignored, so neither the caller's email nor any other user's record can
    be mutated through this endpoint (AC-1.4).
    """
    patch = validation.parse_profile_patch(body)
    with db.get_connection(getattr(request.app.state, "db_path", None)) as conn:
        updated = users.update_display_name(conn, user["id"],
                                            patch["display_name"])
        return users.to_public(updated)
