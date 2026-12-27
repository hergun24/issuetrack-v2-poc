"""Workspace tenancy and membership endpoints (AC-2.1 .. AC-2.7, AC-2.9).

Route authorization model (06-API-CONTRACT-REFERENCE.md):
- `GET/POST /api/workspaces`       -> `bearer` (any authenticated user)
- `GET /api/workspaces/{wid}/...`  -> `bearer` + current workspace membership
- member mutations, `POST`/`PATCH`/`DELETE` -> `admin` (current workspace ADMIN)

Non-members always receive `404 NOT_FOUND`; MEMBERs attempting admin-only
actions receive `403 FORBIDDEN` (SEC-010, SEC-014). Every membership mutation
and its `ActivityEvent` commit in one `BEGIN IMMEDIATE` transaction (SEC-032).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from .. import db, deps, errors, validation
from ..store import activity, issues, users, workspaces

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


def _db_path(request: Request) -> str | None:
    return getattr(request.app.state, "db_path", None)


def _require_admin_in_tx(conn: sqlite3.Connection, wid: str,
                         actor_user_id: str) -> sqlite3.Row:
    """Re-verify ADMIN inside the write transaction (no TOCTOU window).

    The dependency already authorized the request, but a concurrent demotion
    could land between that check and the write transaction; re-checking under
    `BEGIN IMMEDIATE` makes role enforcement race-free (SEC-014, AC-2.9).
    """
    return workspaces.require_admin(conn, wid, actor_user_id)


@router.get("")
def list_workspaces(
    request: Request,
    user: sqlite3.Row = Depends(deps.get_current_user),
) -> dict[str, Any]:
    """List only the workspaces the caller is a member of, with their role."""
    with db.get_connection(_db_path(request)) as conn:
        items = workspaces.list_for_user(conn, user["id"])
    return {"items": items}


@router.post("", status_code=201)
def create_workspace(
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    user: sqlite3.Row = Depends(deps.get_current_user),
) -> dict[str, Any]:
    """Create a workspace; the creator becomes its initial ADMIN (AC-2.1).

    Persists the ADMIN membership and the `WORKSPACE_CREATED` event in the
    same transaction as the workspace row.
    """
    parsed = validation.parse_workspace_create(body)
    with db.write_transaction(_db_path(request)) as conn:
        workspace = workspaces.create_workspace(conn, parsed["name"],
                                                user["id"])
        activity.record(conn, workspace_id=workspace["id"], actor_id=user["id"],
                        action="WORKSPACE_CREATED", target_type="workspace",
                        target_id=workspace["id"])
        return {"id": workspace["id"], "name": workspace["name"],
                "role": "ADMIN"}


@router.get("/{wid}/members")
def list_members(
    wid: str,
    request: Request,
    member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Role-safe member directory (AC-2.7).

    `email` is included only when the caller is a current ADMIN; MEMBER
    callers receive `{user_id, display_name, role}` with `email` omitted.
    """
    include_email = member["role"] == "ADMIN"
    with db.get_connection(_db_path(request)) as conn:
        rows = workspaces.list_members(conn, wid)
    return {"items": [workspaces.to_member_public(r, include_email)
                      for r in rows]}


@router.post("/{wid}/members", status_code=201)
def add_member(
    wid: str,
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    actor: sqlite3.Row = Depends(deps.require_workspace_admin),
) -> dict[str, Any]:
    """Add an existing registered user by email (AC-2.3).

    Unknown email or an existing member -> `422 VALIDATION_ERROR`; no user
    account is ever created here.
    """
    parsed = validation.parse_member_add(body)
    with db.write_transaction(_db_path(request)) as conn:
        _require_admin_in_tx(conn, wid, actor["user_id"])
        target = users.find_by_email_lc(conn, parsed["email"])
        if target is None:
            raise errors.validation_error(
                "Request validation failed",
                [{"field": "email", "reason": "is not a registered user"}],
            )
        if workspaces.member_exists(conn, wid, target["id"]):
            raise errors.validation_error(
                "Request validation failed",
                [{"field": "email", "reason": "is already a member"}],
            )
        try:
            added = workspaces.add_member(conn, wid, target["id"],
                                          parsed["role"])
        except sqlite3.IntegrityError as exc:
            raise errors.validation_error(
                "Request validation failed",
                [{"field": "email", "reason": "is already a member"}],
            ) from exc
        activity.record(conn, workspace_id=wid, actor_id=actor["user_id"],
                        action="MEMBER_ADDED", target_type="user",
                        target_id=target["id"])
        return workspaces.to_member_public(added, include_email=True)


@router.patch("/{wid}/members/{userId}")
def patch_member_role(
    wid: str,
    userId: str,
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    actor: sqlite3.Row = Depends(deps.require_workspace_admin),
) -> dict[str, Any]:
    """Change a member's role immediately (AC-2.4, AC-2.5).

    Demoting the last remaining ADMIN -> `409 CONFLICT`. The target's next
    request re-reads membership from the database, so the new role applies
    without token re-issue (AC-2.9).
    """
    parsed = validation.parse_member_role_patch(body)
    with db.write_transaction(_db_path(request)) as conn:
        _require_admin_in_tx(conn, wid, actor["user_id"])
        existing = workspaces.find_member(conn, wid, userId)
        if existing is None:
            raise errors.not_found_error()
        try:
            updated = workspaces.update_member_role(conn, wid, userId,
                                                    parsed["role"])
        except workspaces.LastAdminError as exc:
            raise errors.last_admin_conflict_error() from exc
        if existing["role"] != parsed["role"]:
            activity.record(conn, workspace_id=wid, actor_id=actor["user_id"],
                            action="MEMBER_ROLE_CHANGED", target_type="user",
                            target_id=userId)
        return workspaces.to_member_public(updated, include_email=True)


@router.delete("/{wid}/members/{userId}", status_code=204,
               response_class=Response)
def delete_member(
    wid: str,
    userId: str,
    request: Request,
    actor: sqlite3.Row = Depends(deps.require_workspace_admin),
) -> Response:
    """Remove a member (AC-2.5, AC-2.8, AC-2.9).

    Removing the last remaining ADMIN -> `409 CONFLICT`. Removing a MEMBER
    -> `204`, every non-deleted issue of this workspace assigned to the
    removed user is unassigned (`assignee_id = null`), `MEMBER_REMOVED` plus
    one `MEMBER_ISSUES_UNASSIGNED` per affected issue are recorded in the
    same transaction, and the removed user's next request resolves to `404`.
    Issues in other workspaces are untouched.
    """
    with db.write_transaction(_db_path(request)) as conn:
        _require_admin_in_tx(conn, wid, actor["user_id"])
        existing = workspaces.find_member(conn, wid, userId)
        if existing is None:
            raise errors.not_found_error()
        try:
            workspaces.remove_member(conn, wid, userId)
        except workspaces.LastAdminError as exc:
            raise errors.last_admin_conflict_error() from exc
        activity.record(conn, workspace_id=wid, actor_id=actor["user_id"],
                        action="MEMBER_REMOVED", target_type="user",
                        target_id=userId)
        for issue_id in issues.unassign_member_issues(conn, wid, userId):
            activity.record(conn, workspace_id=wid, actor_id=actor["user_id"],
                            action="MEMBER_ISSUES_UNASSIGNED",
                            target_type="issue", target_id=issue_id)
    return Response(status_code=204)
