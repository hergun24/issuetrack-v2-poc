"""Issue and comment data access (AC-4.x, AC-5.1, AC-6.x).

Every query is scoped to the workspace; a cross-workspace id resolves to None
which routers translate to `404 NOT_FOUND` (AC-2.6, SEC-012).

- `list_filtered` / `count_filtered` implement the AC-4.7 filters
  (`status`, `priority`, `assignee_id`, `overdue`) with the exact overdue
  predicate shared with `dashboard_aggregates` (AC-6.4).
- `unassign_member_issues` backs AC-2.8 (member removal auto-unassign).
- `update_issue` advances `updated_at` strictly (AC-4.3).
"""

from __future__ import annotations

import datetime
import sqlite3
from typing import Any

from .. import db

DEFAULT_TYPE = "BUG"
DEFAULT_STATUS = "OPEN"
DEFAULT_PRIORITY = "MEDIUM"

# Static filter SQL shared by `list_filtered` and `count_filtered` (AC-4.7).
# Every optional filter is expressed as `? IS NULL OR <predicate>` so the SQL
# text is a fixed constant (no string-built SQL, SEC-022 / bandit B608).
# The overdue predicate is the exact dashboard rule (AC-6.4): due_date
# non-null and strictly earlier than the UTC reference day, status not
# RESOLVED/CLOSED, issue not deleted, project not archived.
_FILTER_WHERE = (
    " FROM issues i JOIN projects p ON p.id = i.project_id"
    " WHERE i.workspace_id = ? AND i.deleted = 0 AND p.workspace_id = ?"
    " AND (? IS NULL OR i.status = ?)"
    " AND (? IS NULL OR i.priority = ?)"
    " AND (? IS NULL OR i.assignee_id = ?)"
    " AND (? IS NULL OR ("
    "   CASE WHEN ? = 1 THEN"
    "     (i.due_date IS NOT NULL AND i.due_date < ?"
    "      AND i.status NOT IN ('RESOLVED', 'CLOSED') AND p.archived = 0)"
    "   ELSE"
    "     NOT (i.due_date IS NOT NULL AND i.due_date < ?"
    "      AND i.status NOT IN ('RESOLVED', 'CLOSED') AND p.archived = 0)"
    "   END))"
)

_LIST_SQL = (
    "SELECT i.id, i.workspace_id, i.project_id, i.title, i.description,"
    " i.type, i.status, i.priority, i.assignee_id, i.due_date, i.created_at,"
    " i.updated_at" + _FILTER_WHERE +
    " ORDER BY i.created_at ASC, i.rowid ASC LIMIT ? OFFSET ?"
)

_COUNT_SQL = "SELECT COUNT(*) AS n" + _FILTER_WHERE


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


def _advance_timestamp(previous: str | None) -> str:
    """Return a UTC timestamp strictly later than `previous` (AC-4.3).

    `db.utc_now()` has second precision, so two writes in the same second
    would otherwise share a timestamp; bumping by one second keeps
    `updated_at` monotonic without sleeping.
    """
    now = db.utc_now()
    if previous and now <= previous:
        try:
            prev = datetime.datetime.strptime(
                previous, "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=datetime.timezone.utc)
        except ValueError:
            return now
        return (prev + datetime.timedelta(seconds=1)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    return now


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
    """Full fixed-column UPDATE; `workspace_id`/`project_id` are immutable.

    `updated_at` strictly advances past the previous value (AC-4.3).
    """
    current = find_issue(conn, workspace_id, issue_id)
    if current is None:
        raise LookupError("expected issue row missing before update")
    conn.execute(
        "UPDATE issues SET title = ?, description = ?, type = ?, status = ?,"
        " priority = ?, assignee_id = ?, due_date = ?, updated_at = ?"
        " WHERE id = ? AND workspace_id = ? AND deleted = 0",
        (title, description, issue_type, status, priority, assignee_id,
         due_date, _advance_timestamp(current["updated_at"]), issue_id,
         workspace_id),
    )
    row = find_issue(conn, workspace_id, issue_id)
    if row is None:
        raise LookupError("expected issue row missing after update")
    return row


def soft_delete_issue(conn: sqlite3.Connection, workspace_id: str,
                      issue_id: str) -> int:
    """Soft-delete a non-deleted issue; returns rows affected (AC-4.5)."""
    cur = conn.execute(
        "UPDATE issues SET deleted = 1, updated_at = ?"
        " WHERE id = ? AND workspace_id = ? AND deleted = 0",
        (db.utc_now(), issue_id, workspace_id),
    )
    return cur.rowcount


def unassign_member_issues(conn: sqlite3.Connection, workspace_id: str,
                           user_id: str) -> list[str]:
    """Clear `assignee_id` on every issue of `workspace_id` assigned to
    `user_id` (AC-2.8); returns the unassigned issue ids in stable order.

    Other workspaces are untouched because the UPDATE is scoped by
    `workspace_id`.
    """
    rows = conn.execute(
        "SELECT id FROM issues WHERE workspace_id = ? AND assignee_id = ?"
        " AND deleted = 0 ORDER BY created_at ASC, rowid ASC",
        (workspace_id, user_id),
    ).fetchall()
    issue_ids = [r["id"] for r in rows]
    if issue_ids:
        conn.execute(
            "UPDATE issues SET assignee_id = NULL, updated_at = ?"
            " WHERE workspace_id = ? AND assignee_id = ? AND deleted = 0",
            (db.utc_now(), workspace_id, user_id),
        )
    return issue_ids


def _filter_params(workspace_id: str, *, status: str | None,
                   priority: str | None, assignee_id: str | None,
                   overdue: bool | None, today: str | None) -> list[Any]:
    """Bind values for `_FILTER_WHERE` in positional order."""
    reference_day = today or today_utc()
    overdue_flag = None if overdue is None else (1 if overdue else 0)
    return [
        workspace_id, workspace_id,
        status, status,
        priority, priority,
        assignee_id, assignee_id,
        overdue_flag, overdue_flag, reference_day, reference_day,
    ]


def list_filtered(conn: sqlite3.Connection, workspace_id: str, *,
                  status: str | None = None, priority: str | None = None,
                  assignee_id: str | None = None,
                  overdue: bool | None = None, today: str | None = None,
                  limit: int | None = None,
                  offset: int = 0) -> list[sqlite3.Row]:
    """Non-deleted issues of a workspace matching the AC-4.7 filters.

    Includes issues of archived projects unless `overdue` is supplied (the
    overdue predicate excludes archived projects, matching the dashboard).
    """
    params = _filter_params(
        workspace_id, status=status, priority=priority,
        assignee_id=assignee_id, overdue=overdue, today=today)
    if limit is None:
        return conn.execute(_LIST_SQL, params + [-1, 0]).fetchall()
    return conn.execute(_LIST_SQL, params + [limit, offset]).fetchall()


def count_filtered(conn: sqlite3.Connection, workspace_id: str, *,
                   status: str | None = None, priority: str | None = None,
                   assignee_id: str | None = None,
                   overdue: bool | None = None,
                   today: str | None = None) -> int:
    """Total matching rows for the same filter set as `list_filtered`."""
    params = _filter_params(
        workspace_id, status=status, priority=priority,
        assignee_id=assignee_id, overdue=overdue, today=today)
    row = conn.execute(_COUNT_SQL, params).fetchone()
    return int(row["n"])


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
        " AND p.workspace_id = ?"
        " ORDER BY i.created_at ASC, i.rowid ASC",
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
