"""Workspace-scoped project, issue, comment, and dashboard routes.

Slice 3 (Issue #5) replaces the Slice 2 GET stubs with the full projects
lifecycle (AC-3.1..AC-3.3, AC-3.5) and the minimal issues/comments subset
required to prove AC-3.4 (archived projects are read-only: reads stay 200,
every write/delete -> `409 CONFLICT`) and AC-3.6 (archived-project issues are
excluded from the dashboard). The full issues domain (filters, 16 transitions,
deletion rules, comment pagination depth, issue activity events) ships in
Slice 4.

Authorization model (06-API-CONTRACT-REFERENCE.md):
- `GET/POST /projects`, issue & comment reads, dashboard -> `bearer` member
- `POST /projects` and issue/comment writes -> any current member (AC-3.2,
  AC-3.4 "member or Admin")
- `PATCH /projects/{pid}` (rename/describe/archive/unarchive) -> `admin`
  (AC-3.3, AC-3.5; MEMBER gets `403 FORBIDDEN`)

Every write re-validates its preconditions inside the caller's `BEGIN
IMMEDIATE` transaction so a concurrent role change or archiving cannot
authorize a stale write (SEC-014, SEC-032).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from .. import db, deps, errors, validation
from ..store import activity, issues, projects, workspaces

router = APIRouter(prefix="/api/workspaces", tags=["workspace-resources"])


def _db_path(request: Request) -> str | None:
    return getattr(request.app.state, "db_path", None)


def _require_project_writable(conn: sqlite3.Connection, workspace_id: str,
                              project_id: str) -> sqlite3.Row:
    """Project must exist in this workspace and be unarchived (AC-3.4).

    A body-supplied `project_id` that is unknown or belongs to another
    workspace is a `422 VALIDATION_ERROR` (SEC-013); an archived project is a
    `409 CONFLICT`. The write is rejected before any row is touched.
    """
    project = projects.find_project(conn, workspace_id, project_id)
    if project is None:
        raise errors.validation_error(
            "Request validation failed",
            [{"field": "project_id",
              "reason": "is not a project of this workspace"}],
        )
    if project["archived"]:
        raise errors.conflict_error(
            "Project is archived; all writes are rejected")
    return project


def _require_issue_writable(conn: sqlite3.Connection, workspace_id: str,
                            issue_id: str) -> sqlite3.Row:
    """Issue must exist, not be deleted, and live in a writable project."""
    issue = issues.find_issue(conn, workspace_id, issue_id)
    if issue is None:
        raise errors.not_found_error()
    _require_project_writable(conn, workspace_id, issue["project_id"])
    return issue


def _issue_patch_action(changes: dict[str, Any],
                        issue: sqlite3.Row) -> str | None:
    """Canonical activity action for an issue patch (contract rule).

    - status-only change            -> ISSUE_STATUS_CHANGED
    - assignee-only set to a member -> ISSUE_ASSIGNED
    - assignee-only clear to `null` -> ISSUE_UNASSIGNED
    - any other change              -> ISSUE_UPDATED
    - empty body / no actual change -> no event
    """
    if not changes:
        return None
    if set(changes) == {"status"}:
        return "ISSUE_STATUS_CHANGED"
    if set(changes) == {"assignee_id"}:
        if changes["assignee_id"] is None:
            return "ISSUE_UNASSIGNED"
        return "ISSUE_ASSIGNED"
    return "ISSUE_UPDATED"


def _validate_assignee(conn: sqlite3.Connection, workspace_id: str,
                       assignee_id: str | None) -> None:
    """A non-null assignee must be a current member of this workspace.

    (AC-4.4/SEC-013 subset: cross-workspace references -> `422`.)
    """
    if assignee_id is None:
        return
    if not workspaces.member_exists(conn, workspace_id, assignee_id):
        raise errors.validation_error(
            "Request validation failed",
            [{"field": "assignee_id",
              "reason": "is not a member of this workspace"}],
        )


# =========================================================================
# Projects (AC-3.1 .. AC-3.3, AC-3.5)
# =========================================================================


@router.get("/{wid}/projects")
def list_projects(
    wid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Active and archived projects of the workspace, with the `archived`
    flag (AC-3.1)."""
    with db.get_connection(_db_path(request)) as conn:
        rows = projects.list_for_workspace(conn, wid)
    return {"items": [projects.to_public(r) for r in rows]}


@router.post("/{wid}/projects", status_code=201)
def create_project(
    wid: str,
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    actor: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Any member can create a project; it is permanently bound to `{wid}`
    with `archived: false` (AC-3.2). `workspace_id` in the payload is
    ignored; `PROJECT_CREATED` is recorded in the same transaction."""
    parsed = validation.parse_project_create(body)
    with db.write_transaction(_db_path(request)) as conn:
        workspaces.require_membership(conn, wid, actor["user_id"])
        project = projects.create_project(conn, wid, parsed["name"],
                                          parsed["description"])
        activity.record(conn, workspace_id=wid, actor_id=actor["user_id"],
                        action="PROJECT_CREATED", target_type="project",
                        target_id=project["id"])
        return projects.to_public(project)


@router.get("/{wid}/projects/{pid}")
def get_project(
    wid: str,
    pid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Project detail; archived projects remain readable (AC-3.1, AC-3.4).
    Unknown or cross-workspace ids -> `404`."""
    with db.get_connection(_db_path(request)) as conn:
        project = projects.find_project(conn, wid, pid)
    if project is None:
        raise errors.not_found_error()
    return projects.to_public(project)


@router.patch("/{wid}/projects/{pid}")
def patch_project(
    wid: str,
    pid: str,
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    actor: sqlite3.Row = Depends(deps.require_workspace_admin),
) -> dict[str, Any]:
    """ADMIN-only metadata edit / archive / unarchive (AC-3.3, AC-3.5).

    - name/description-only change -> `PROJECT_UPDATED`
    - setting `archived: true`     -> `PROJECT_ARCHIVED`
    - setting `archived: false`    -> `PROJECT_UNARCHIVED`
    `workspace_id` is never mutated; MEMBERs get `403 FORBIDDEN`.
    """
    changes = validation.parse_project_patch(body)
    with db.write_transaction(_db_path(request)) as conn:
        workspaces.require_admin(conn, wid, actor["user_id"])
        project = projects.find_project(conn, wid, pid)
        if project is None:
            raise errors.not_found_error()

        new_name = changes.get("name", project["name"])
        new_description = (
            project["description"] if "description" not in changes
            else changes["description"])
        new_archived = (
            bool(project["archived"]) if "archived" not in changes
            else changes["archived"])

        updated = projects.update_project(
            conn, wid, pid, name=new_name,
            description=new_description, archived=new_archived)

        action: str | None
        if "archived" in changes:
            if changes["archived"] is True and not project["archived"]:
                action = "PROJECT_ARCHIVED"
            elif changes["archived"] is False and project["archived"]:
                action = "PROJECT_UNARCHIVED"
            else:
                action = None  # idempotent no-op: same archive state
        elif ("name" in changes and changes["name"] != project["name"]) or \
                ("description" in changes and
                 changes["description"] != project["description"]):
            action = "PROJECT_UPDATED"
        else:
            action = None

        if action is not None:
            activity.record(conn, workspace_id=wid,
                            actor_id=actor["user_id"], action=action,
                            target_type="project", target_id=pid)
        return projects.to_public(updated)


# =========================================================================
# Issues - minimal subset (AC-3.4 write rules)
# =========================================================================


@router.get("/{wid}/issues")
def list_issues(
    wid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """All non-deleted issues of the workspace, including those in archived
    projects (AC-3.4: reads stay 200). Filtered listing ships in Slice 4."""
    page, page_size = deps.parse_page_params(request)
    with db.get_connection(_db_path(request)) as conn:
        rows = issues.list_for_workspace(conn, wid)
        total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start:start + page_size]
    return validation.build_pagination_envelope(
        [issues.to_public(r) for r in page_rows], page, page_size, total)


@router.post("/{wid}/issues", status_code=201)
def create_issue(
    wid: str,
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    actor: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Any member can create an issue in an active project (AC-3.4).

    Unknown or cross-workspace `project_id` -> `422` (SEC-013); archived
    project -> `409`; non-member assignee -> `422`; `ISSUE_CREATED` is
    recorded atomically."""
    parsed = validation.parse_issue_create(body)
    with db.write_transaction(_db_path(request)) as conn:
        workspaces.require_membership(conn, wid, actor["user_id"])
        _require_project_writable(conn, wid, parsed["project_id"])
        _validate_assignee(conn, wid, parsed["assignee_id"])
        issue = issues.create_issue(
            conn, wid, parsed["project_id"], parsed["title"],
            parsed["description"], parsed["type"], issues.DEFAULT_STATUS,
            parsed["priority"], parsed["assignee_id"], parsed["due_date"])
        activity.record(conn, workspace_id=wid, actor_id=actor["user_id"],
                        action="ISSUE_CREATED", target_type="issue",
                        target_id=issue["id"])
        return issues.to_public(issue)


@router.get("/{wid}/issues/{iid}")
def get_issue(
    wid: str,
    iid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Issue detail, including issues of archived projects (AC-3.4 reads).
    Unknown, cross-workspace, or deleted ids -> `404`."""
    with db.get_connection(_db_path(request)) as conn:
        issue = issues.find_issue(conn, wid, iid)
    if issue is None:
        raise errors.not_found_error()
    return issues.to_public(issue)


@router.patch("/{wid}/issues/{iid}")
def patch_issue(
    wid: str,
    iid: str,
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    actor: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Any member can update an issue in an active project.

    An issue whose project is archived -> `409 CONFLICT` (AC-3.4); a new
    non-member assignee -> `422`. A status-only change emits
    `ISSUE_STATUS_CHANGED`; any other change emits `ISSUE_UPDATED`."""
    changes = validation.parse_issue_patch(body)
    with db.write_transaction(_db_path(request)) as conn:
        workspaces.require_membership(conn, wid, actor["user_id"])
        issue = _require_issue_writable(conn, wid, iid)
        if "assignee_id" in changes:
            _validate_assignee(conn, wid, changes["assignee_id"])

        new_title = changes.get("title", issue["title"])
        new_description = (
            issue["description"] if "description" not in changes
            else changes["description"])
        new_type = changes.get("type", issue["type"])
        new_status = changes.get("status", issue["status"])
        new_priority = changes.get("priority", issue["priority"])
        new_assignee = (
            issue["assignee_id"] if "assignee_id" not in changes
            else changes["assignee_id"])
        new_due_date = (
            issue["due_date"] if "due_date" not in changes
            else changes["due_date"])

        updated = issues.update_issue(
            conn, wid, iid, title=new_title, description=new_description,
            issue_type=new_type, status=new_status, priority=new_priority,
            assignee_id=new_assignee, due_date=new_due_date)

        action = _issue_patch_action(changes, issue)
        if action is not None:
            activity.record(conn, workspace_id=wid,
                            actor_id=actor["user_id"], action=action,
                            target_type="issue", target_id=iid)
        return issues.to_public(updated)


@router.delete("/{wid}/issues/{iid}", status_code=204,
               response_class=Response)
def delete_issue(
    wid: str,
    iid: str,
    request: Request,
    actor: sqlite3.Row = Depends(deps.require_workspace_admin),
) -> Response:
    """ADMIN-only soft delete (204, `ISSUE_DELETED`).

    `MEMBER` -> `403`; an issue in an archived project -> `409 CONFLICT`
    (AC-3.4). Full deletion rules (deleted-issue 404 semantics, filters,
    dashboard interaction) ship in Slice 4."""
    with db.write_transaction(_db_path(request)) as conn:
        workspaces.require_admin(conn, wid, actor["user_id"])
        _require_issue_writable(conn, wid, iid)
        conn.execute(
            "UPDATE issues SET deleted = 1, updated_at = ? WHERE id = ?"
            " AND workspace_id = ? AND deleted = 0",
            (db.utc_now(), iid, wid),
        )
        activity.record(conn, workspace_id=wid, actor_id=actor["user_id"],
                        action="ISSUE_DELETED", target_type="issue",
                        target_id=iid)
    return Response(status_code=204)


# =========================================================================
# Comments - minimal subset (AC-3.4 conflict test)
# =========================================================================


@router.get("/{wid}/issues/{iid}/comments")
def list_issue_comments(
    wid: str,
    iid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Paginated comments of a non-deleted issue, including issues in
    archived projects (reads stay 200, AC-3.4).

    For an absent issue id the enumerator still returns the empty paginated
    envelope (Slice 2 stub contract preserved for this minimal subset;
    Slice 4 adds the deleted/unknown 404 rule with the full comments domain).
    """
    page, page_size = deps.parse_page_params(request)
    with db.get_connection(_db_path(request)) as conn:
        issue = issues.find_issue(conn, wid, iid)
        if issue is None:
            return validation.build_pagination_envelope([], page, page_size,
                                                        0)
        rows = issues.list_comments(conn, iid, page_size,
                                    (page - 1) * page_size)
        total = issues.count_comments(conn, iid)
    return validation.build_pagination_envelope(
        [issues.to_comment_public(r) for r in rows], page, page_size, total)


@router.post("/{wid}/issues/{iid}/comments", status_code=201)
def create_issue_comment(
    wid: str,
    iid: str,
    request: Request,
    body: dict[str, Any] = Depends(deps.parse_json_body),
    actor: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Any member can comment on an active project's issue.

    Deleted/unknown issue -> `404`; issue in an archived project ->
    `409 CONFLICT` (AC-3.4, AC-5.1 subset); `COMMENT_ADDED` is recorded
    atomically."""
    parsed = validation.parse_comment_create(body)
    with db.write_transaction(_db_path(request)) as conn:
        workspaces.require_membership(conn, wid, actor["user_id"])
        _require_issue_writable(conn, wid, iid)
        comment = issues.create_comment(conn, iid, actor["user_id"],
                                        parsed["body"])
        activity.record(conn, workspace_id=wid, actor_id=actor["user_id"],
                        action="COMMENT_ADDED", target_type="comment",
                        target_id=comment["id"])
        return issues.to_comment_public(comment)


# =========================================================================
# Activity feed (unchanged from Slice 2)
# =========================================================================


@router.get("/{wid}/activity")
def list_activity(
    wid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Newest-first paginated activity feed for workspace members (AC-5.4)."""
    page, page_size = deps.parse_page_params(request)
    with db.get_connection(_db_path(request)) as conn:
        rows = activity.list_for_workspace(conn, wid, page_size,
                                           (page - 1) * page_size)
        total = activity.count_for_workspace(conn, wid)
    return validation.build_pagination_envelope(
        [activity.to_public(r) for r in rows], page, page_size, total)


# =========================================================================
# Dashboard (AC-3.6: archived-project issues excluded)
# =========================================================================


@router.get("/{wid}/dashboard")
def get_dashboard(
    wid: str,
    request: Request,
    _member: sqlite3.Row = Depends(deps.require_workspace_member),
) -> dict[str, Any]:
    """Real aggregates over non-deleted issues of non-archived projects.

    AC-3.6: issues in archived projects are excluded from `status_totals`,
    `priority_totals`, `overdue_count` and `overdue_issue_ids`. The overdue
    boundary is today's UTC calendar date (NFR-010)."""
    with db.get_connection(_db_path(request)) as conn:
        return issues.dashboard_aggregates(conn, wid)
