"""Activity event data access (SEC-030, SEC-032, AC-5.2/5.4/5.5).

Events are append-only: this module exposes only INSERT and SELECT operations,
and there is no HTTP route that mutates or deletes them (SEC-031).

The 16 canonical action strings from 06-API-CONTRACT-REFERENCE.md are enforced
here as a closed vocabulary so an out-of-contract action can never be
persisted.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .. import db

CANONICAL_ACTIONS = frozenset({
    "WORKSPACE_CREATED",
    "MEMBER_ADDED",
    "MEMBER_REMOVED",
    "MEMBER_ROLE_CHANGED",
    "MEMBER_ISSUES_UNASSIGNED",
    "PROJECT_CREATED",
    "PROJECT_UPDATED",
    "PROJECT_ARCHIVED",
    "PROJECT_UNARCHIVED",
    "ISSUE_CREATED",
    "ISSUE_UPDATED",
    "ISSUE_STATUS_CHANGED",
    "ISSUE_ASSIGNED",
    "ISSUE_UNASSIGNED",
    "ISSUE_DELETED",
    "COMMENT_ADDED",
})

TARGET_TYPES = frozenset({"workspace", "user", "project", "issue", "comment"})


def record(conn: sqlite3.Connection, *, workspace_id: str, actor_id: str,
           action: str, target_type: str,
           target_id: str | None = None) -> sqlite3.Row:
    """Append an activity event inside the caller's transaction.

    Callers MUST be inside the same transaction as the business mutation so
    state change and audit row commit atomically (SEC-032).
    """
    if action not in CANONICAL_ACTIONS:
        raise ValueError(f"non-canonical activity action: {action!r}")
    if target_type not in TARGET_TYPES:
        raise ValueError(f"invalid activity target_type: {target_type!r}")
    event_id = db.new_id()
    conn.execute(
        "INSERT INTO activity_events (id, workspace_id, actor_id, action,"
        " target_type, target_id, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (event_id, workspace_id, actor_id, action, target_type, target_id,
         db.utc_now()),
    )
    row = conn.execute(
        "SELECT * FROM activity_events WHERE id = ?", (event_id,)
    ).fetchone()
    if row is None:
        raise LookupError("expected activity row missing after write")
    return row


def to_public(row: sqlite3.Row) -> dict[str, Any]:
    """Project an activity row to the contract shape."""
    return {
        "id": row["id"],
        "workspace_id": row["workspace_id"],
        "actor_id": row["actor_id"],
        "action": row["action"],
        "target_type": row["target_type"],
        "target_id": row["target_id"],
        "created_at": row["created_at"],
    }


def count_for_workspace(conn: sqlite3.Connection, workspace_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM activity_events WHERE workspace_id = ?",
        (workspace_id,),
    ).fetchone()
    return int(row["n"])


def list_for_workspace(conn: sqlite3.Connection, workspace_id: str,
                       limit: int, offset: int) -> list[sqlite3.Row]:
    """Newest-first page of a workspace's activity feed."""
    return conn.execute(
        "SELECT * FROM activity_events WHERE workspace_id = ?"
        " ORDER BY created_at DESC, rowid DESC LIMIT ? OFFSET ?",
        (workspace_id, limit, offset),
    ).fetchall()
