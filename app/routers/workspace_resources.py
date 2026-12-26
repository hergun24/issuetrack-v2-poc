"""Workspace-scoped read/stub routes (AC-2.2, AC-2.6, AC-2.7 support).

Issue #3 scope: the projects/issues/comments/dashboard domains arrive in
later slices, but the member-only read routes must already exist so that
tenant-isolation tests can prove `404` for non-members on every
workspace-scoped URL and `200` with an empty/paginated envelope for members.

Only GET is implemented here: mutating verbs on these stub collections are
out of Issue #3 scope and are therefore not registered (an unregistered verb
on an existing path yields the standard `405 METHOD_NOT_ALLOWED` envelope).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Request

from .. import db, deps, validation
from ..store import activity

router = APIRouter(prefix="/api/workspaces", tags=["workspace-resources"])


@router.get("/{wid}/projects")
def list_projects(
    wid: str,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Stub collection; real project domain lands in the projects slice."""
    return {"items": []}


@router.get("/{wid}/issues")
def list_issues(
    wid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Stub paginated collection; filter/pagination logic ships with issues."""
    page, page_size = deps.parse_page_params(request)
    return validation.build_pagination_envelope([], page, page_size, 0)


@router.get("/{wid}/issues/{iid}/comments")
def list_issue_comments(
    wid: str,
    iid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Stub paginated collection; real comments domain lands later."""
    page, page_size = deps.parse_page_params(request)
    return validation.build_pagination_envelope([], page, page_size, 0)


@router.get("/{wid}/activity")
def list_activity(
    wid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Newest-first paginated activity feed for workspace members (AC-5.4)."""
    page, page_size = deps.parse_page_params(request)
    with db.get_connection(getattr(request.app.state, "db_path", None)) as conn:
        rows = activity.list_for_workspace(conn, wid, page_size,
                                           (page - 1) * page_size)
        total = activity.count_for_workspace(conn, wid)
    return validation.build_pagination_envelope(
        [activity.to_public(r) for r in rows], page, page_size, total)


@router.get("/{wid}/dashboard")
def get_dashboard(
    wid: str,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Empty dashboard aggregates; real metrics ship with the issues slice."""
    return {
        "status_totals": {"OPEN": 0, "IN_PROGRESS": 0, "RESOLVED": 0,
                          "CLOSED": 0},
        "priority_totals": {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0},
        "overdue_count": 0,
        "overdue_issue_ids": [],
    }
