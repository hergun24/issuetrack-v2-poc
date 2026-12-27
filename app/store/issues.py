"""Minimal issue and comment data access (Slice 3 subset of AC-4.x/5.x).

Only the operations needed to prove AC-3.4 (archived-project write protection),
AC-3.5 (writes resume after unarchive) and AC-3.6 (dashboard exclusion) are
implemented here; the full issue domain (filters, 16 transitions, deletion
rules, pagination depth, activity issue events) ships in Slice 4.

Every query is scoped to the workspace; a cross-workspace id resolves to None
which routers translate to `404 NOT_FOUND` (AC-2.6, SEC-012).
"""

from __future__ import annotations

import datetime
import sqlite3
from typing import Any

from .. import db

DEFAULT_TYPE = "BUG"
DEFAULT_STATUS = "OPEN"
DEFAULT_PRIORITY = "MEDIUM"


def to_public(row: sqlite3.Row) -> dict[str, Any]:
    """Issue shape per 06-API-CONTRACT-REFERENCE.md."""
    return {
        "id": row["id"],
        "workspace_id": row["workspace_id"],
        "project_id": row["project_id"],
        "title": row["title"],
        "description": row["description"],
        "type": row["type"],
        "status": row["status"],
        "priority": row["priority"],
        "assignee_id": row["assignee_id"],
        "due_date": row["due_date"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def to_comment_public(row: sqlite3.Row) -> dict[str, Any]:
    """Comment shape per 06-API-CONTRACT-REFERENCE.md."""
    return {
        "id": row["id"],
        "issue_id": row["issue_id"],
        "author_id": row["author_id"],
        "body": row["body"],
        "created_at": row["created_at"],
    }


def today_utc() -> str:
    """Current UTC calendar date as `YYYY-MM-DD` (AC-3.6, NFR-010)."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")


def find_issue(conn: sqlite3.Connection, workspace_id: str,
               issue_id: str) -> sqlite3.Row | None:
    """Workspace-scoped lookup of a non-deleted issue."""
    return conn.execute(
        "SELECT id, workspace_id, project_id, title, description, type,"
        " status, priority, assignee_id, due_date, created_at, updated_at"
        " FROM issues WHERE id = ? AND workspace_id = ? AND deleted = 0",
        (issue_id, workspace_id),
    ).fetchone()


def create_issue(conn: sqlite3.Connection, workspace_id: str, project_id: str,
                 title: str, description: str | None, issue_type: str,
                 status: str, priority: str, assignee_id: str | None,
                 due_date: str | None) -> sqlite3.Row:
    now = db.utc_now()
    issue_id = db.new_id()
    conn.execute(
        "INSERT INTO issues (id, workspace_id, project_id, title, description,"
        " type, status, priority, assignee_id, due_date, deleted, created_at,"
        " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)",
        (issue_id, workspace_id, project_id, title, description, issue_type,
         status, priority, assignee_id, due_date, now, now),
    )
    row = find_issue(conn, workspace_id, issue_id)
    if row is None:
        raise LookupError("expected issue row missing after write")
    return row


def update_issue(conn: sqlite3.Connection, workspace_id: str, issue_id: str,
                 *, title: str, description: str | None, issue_type: str,
                 status: str, priority: str, assignee_id: str | None,
                 due_date: str | None) -> sqlite3.Row:
    """Full fixed-column UPDATE; `workspace_id`/`project_id` are immutable."""
    conn.execute(
        "UPDATE issues SET title = ?, description = ?, type = ?, status = ?,"
        " priority = ?, assignee_id = ?, due_date = ?, updated_at = ?"
        " WHERE id = ? AND workspace_id = ? AND deleted = 0",
        (title, description, issue_type, status, priority, assignee_id,
         due_date, db.utc_now(), issue_id, workspace_id),
    )
    row = find_issue(conn, workspace_id, issue_id)
    if row is None:
        raise LookupError("expected issue row missing after update")
    return row


def list_for_workspace(conn: sqlite3.Connection, workspace_id: str
                       ) -> list[sqlite3.Row]:
    """All non-deleted issues of a workspace (active + archived projects)."""
    return conn.execute(
        "SELECT id, workspace_id, project_id, title, description, type,"
        " status, priority, assignee_id, due_date, created_at, updated_at"
        " FROM issues WHERE workspace_id = ? AND deleted = 0"
        " ORDER BY created_at ASC, rowid ASC",
        (workspace_id,),
    ).fetchall()


def create_comment(conn: sqlite3.Connection, issue_id: str, author_id: str,
                   body: str) -> sqlite3.Row:
    comment_id = db.new_id()
    conn.execute(
        "INSERT INTO comments (id, issue_id, author_id, body, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (comment_id, issue_id, author_id, body, db.utc_now()),
    )
    row = conn.execute(
        "SELECT * FROM comments WHERE id = ?", (comment_id,)
    ).fetchone()
    if row is None:
        raise LookupError("expected comment row missing after write")
    return row


def list_comments(conn: sqlite3.Connection, issue_id: str, limit: int,
                  offset: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM comments WHERE issue_id = ?"
        " ORDER BY created_at ASC, rowid ASC LIMIT ? OFFSET ?",
        (issue_id, limit, offset),
    ).fetchall()


def count_comments(conn: sqlite3.Connection, issue_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM comments WHERE issue_id = ?",
        (issue_id,),
    ).fetchone()
    return int(row["n"])


def dashboard_aggregates(conn: sqlite3.Connection, workspace_id: str,
                         today: str | None = None) -> dict[str, Any]:
    """Dashboard totals for non-deleted issues in non-archived projects.

    AC-3.6: issues in archived projects are excluded from `status_totals`,
    `priority_totals`, `overdue_count` and `overdue_issue_ids`.
    Overdue iff due_date < today (UTC) and status not in RESOLVED/CLOSED.
    """
    reference_day = today or today_utc()
    rows = conn.execute(
        "SELECT i.id AS id, i.status AS status, i.priority AS priority,"
        " i.due_date AS due_date"
        " FROM issues i JOIN projects p ON p.id = i.project_id"
        " WHERE i.workspace_id = ? AND i.deleted = 0 AND p.archived = 0"
        " AND p.workspace_id = ?",
        (workspace_id, workspace_id),
    ).fetchall()

    status_totals = {"OPEN": 0, "IN_PROGRESS": 0, "RESOLVED": 0, "CLOSED": 0}
    priority_totals = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    overdue_ids: list[str] = []
    for row in rows:
        status_totals[row["status"]] = status_totals.get(row["status"], 0) + 1
        priority_totals[row["priority"]] = \
            priority_totals.get(row["priority"], 0) + 1
        due_date = row["due_date"]
        if (due_date is not None and due_date < reference_day
                and row["status"] not in ("RESOLVED", "CLOSED")):
            overdue_ids.append(row["id"])
    return {
        "status_totals": status_totals,
        "priority_totals": priority_totals,
        "overdue_count": len(overdue_ids),
        "overdue_issue_ids": overdue_ids,
    }
