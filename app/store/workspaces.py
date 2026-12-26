"""Workspace and membership data access (parameterized SQL only, SEC-022).

Authorization-sensitive helpers:
- `find_member` / `find_workspace` return None for unknown or non-member
  callers, which routers translate into `404 NOT_FOUND` (AC-2.2/2.6, SEC-010,
  SEC-011: no existence leak).
- `update_member_role` / `remove_member` enforce the last-ADMIN invariant
  (AC-2.5, SEC-015) with a conditional UPDATE inside the caller's
  `BEGIN IMMEDIATE` transaction, so concurrent demotions/removals serialize
  and a workspace can never reach zero ADMINs.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .. import db, errors

ROLES = ("ADMIN", "MEMBER")


class LastAdminError(Exception):
    """Raised when an operation would leave a workspace with zero ADMINs."""


def to_workspace_public(row: sqlite3.Row, role: str | None = None
                        ) -> dict[str, Any]:
    payload: dict[str, Any] = {"id": row["id"], "name": row["name"]}
    if role is not None:
        payload["role"] = role
    return payload


def to_member_public(row: sqlite3.Row, include_email: bool) -> dict[str, Any]:
    """Role-safe member projection (AC-2.7).

    `email` is included only for ADMIN callers; for MEMBER callers the key is
    omitted entirely (not set to null).
    """
    payload: dict[str, Any] = {
        "user_id": row["user_id"],
        "display_name": row["display_name"],
        "role": row["role"],
    }
    if include_email:
        payload["email"] = row["email"]
    return payload


# --- Workspaces ------------------------------------------------------------


def create_workspace(conn: sqlite3.Connection, name: str, creator_id: str
                     ) -> sqlite3.Row:
    """Insert the workspace and the creator's ADMIN membership atomically.

    The activity event is written by the router in the same transaction
    (SEC-032).
    """
    now = db.utc_now()
    workspace_id = db.new_id()
    conn.execute(
        "INSERT INTO workspaces (id, name, created_by, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (workspace_id, name, creator_id, now, now),
    )
    conn.execute(
        "INSERT INTO workspace_members (id, workspace_id, user_id, role,"
        " created_at, updated_at) VALUES (?, ?, ?, 'ADMIN', ?, ?)",
        (db.new_id(), workspace_id, creator_id, now, now),
    )
    row = conn.execute(
        "SELECT * FROM workspaces WHERE id = ?", (workspace_id,)
    ).fetchone()
    if row is None:
        raise LookupError("expected workspace row missing after write")
    return row


def find_workspace(conn: sqlite3.Connection, workspace_id: str
                   ) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM workspaces WHERE id = ?", (workspace_id,)
    ).fetchone()


def list_for_user(conn: sqlite3.Connection, user_id: str
                  ) -> list[dict[str, Any]]:
    """Workspaces where `user_id` holds a membership, with that role (AC-2.2)."""
    rows = conn.execute(
        "SELECT w.id AS id, w.name AS name, m.role AS role"
        " FROM workspaces w"
        " JOIN workspace_members m ON m.workspace_id = w.id"
        " WHERE m.user_id = ?"
        " ORDER BY w.created_at ASC, w.id ASC",
        (user_id,),
    ).fetchall()
    return [{"id": r["id"], "name": r["name"], "role": r["role"]}
            for r in rows]


# --- Membership ------------------------------------------------------------


def find_member(conn: sqlite3.Connection, workspace_id: str, user_id: str
                ) -> sqlite3.Row | None:
    """Membership row for a user in a workspace, or None (non-member)."""
    return conn.execute(
        "SELECT m.*, u.email, u.display_name FROM workspace_members m"
        " JOIN users u ON u.id = m.user_id"
        " WHERE m.workspace_id = ? AND m.user_id = ?",
        (workspace_id, user_id),
    ).fetchone()


def require_membership(conn: sqlite3.Connection, workspace_id: str,
                       user_id: str) -> sqlite3.Row:
    """Return the membership row or raise 404 (non-members get no leak)."""
    member = find_member(conn, workspace_id, user_id)
    if member is None:
        raise errors.not_found_error()
    return member


def require_admin(conn: sqlite3.Connection, workspace_id: str, user_id: str
                  ) -> sqlite3.Row:
    """Return the membership row or raise 404 (non-member) / 403 (MEMBER)."""
    member = require_membership(conn, workspace_id, user_id)
    if member["role"] != "ADMIN":
        raise errors.forbidden_error()
    return member


def list_members(conn: sqlite3.Connection, workspace_id: str
                 ) -> list[sqlite3.Row]:
    """All membership rows joined to user profile fields, stable order."""
    return conn.execute(
        "SELECT m.*, u.email, u.display_name FROM workspace_members m"
        " JOIN users u ON u.id = m.user_id"
        " WHERE m.workspace_id = ?"
        " ORDER BY m.created_at ASC, m.user_id ASC",
        (workspace_id,),
    ).fetchall()


def count_admins(conn: sqlite3.Connection, workspace_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM workspace_members"
        " WHERE workspace_id = ? AND role = 'ADMIN'",
        (workspace_id,),
    ).fetchone()
    return int(row["n"])


def add_member(conn: sqlite3.Connection, workspace_id: str, user_id: str,
               role: str) -> sqlite3.Row:
    """Insert a membership row; UNIQUE(workspace_id, user_id) guards dupes."""
    now = db.utc_now()
    conn.execute(
        "INSERT INTO workspace_members (id, workspace_id, user_id, role,"
        " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (db.new_id(), workspace_id, user_id, role, now, now),
    )
    member = find_member(conn, workspace_id, user_id)
    if member is None:
        raise LookupError("expected membership row missing after write")
    return member


def update_member_role(conn: sqlite3.Connection, workspace_id: str,
                       user_id: str, new_role: str) -> sqlite3.Row:
    """Conditionally flip a role, refusing to create a zero-ADMIN workspace.

    The WHERE clause re-checks the last-ADMIN condition inside the same
    transaction as the caller's BEGIN IMMEDIATE lock, so two concurrent
    demotions/removals cannot both succeed (AC-2.5, SEC-015).
    """
    if new_role not in ROLES:
        raise errors.validation_error(
            "Request validation failed",
            [{"field": "role", "reason": "must be ADMIN or MEMBER"}],
        )
    current = find_member(conn, workspace_id, user_id)
    if current is None:
        raise errors.not_found_error()
    if current["role"] == new_role:
        return current  # idempotent: same role is a valid 200 no-op
    if new_role == "MEMBER":
        cur = conn.execute(
            "UPDATE workspace_members SET role = 'MEMBER', updated_at = ?"
            " WHERE workspace_id = ? AND user_id = ? AND role = 'ADMIN'"
            " AND (SELECT COUNT(*) FROM workspace_members"
            "      WHERE workspace_id = ? AND role = 'ADMIN') > 1",
            (db.utc_now(), workspace_id, user_id, workspace_id),
        )
        if cur.rowcount != 1:
            raise LastAdminError(workspace_id)
    else:
        cur = conn.execute(
            "UPDATE workspace_members SET role = 'ADMIN', updated_at = ?"
            " WHERE workspace_id = ? AND user_id = ? AND role = 'MEMBER'",
            (db.utc_now(), workspace_id, user_id),
        )
        if cur.rowcount != 1:
            raise LookupError("membership row missing during role update")
    member = find_member(conn, workspace_id, user_id)
    if member is None:
        raise LookupError("membership row missing after role update")
    return member


def remove_member(conn: sqlite3.Connection, workspace_id: str, user_id: str
                  ) -> None:
    """Conditionally delete a membership, refusing to strand zero ADMINs."""
    current = find_member(conn, workspace_id, user_id)
    if current is None:
        raise errors.not_found_error()
    cur = conn.execute(
        "DELETE FROM workspace_members WHERE workspace_id = ? AND user_id = ?"
        " AND (role = 'MEMBER' OR"
        "      (SELECT COUNT(*) FROM workspace_members"
        "       WHERE workspace_id = ? AND role = 'ADMIN') > 1)",
        (workspace_id, user_id, workspace_id),
    )
    if cur.rowcount != 1:
        raise LastAdminError(workspace_id)


def member_exists(conn: sqlite3.Connection, workspace_id: str, user_id: str
                  ) -> bool:
    return find_member(conn, workspace_id, user_id) is not None
