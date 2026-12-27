"""Project data access (AC-3.1 .. AC-3.5, parameterized SQL only, SEC-022).

- A project is permanently bound to its workspace: every query is scoped by
  `workspace_id` and no update path accepts a new `workspace_id` (AC-3.2,
  TECH-2).
- Archived projects remain readable; write protection is enforced by routers
  via the `archived` flag returned here (AC-3.4).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .. import db


def to_public(row: sqlite3.Row) -> dict[str, Any]:
    """Project shape per 06-API-CONTRACT-REFERENCE.md (`archived` bool)."""
    return {
        "id": row["id"],
        "workspace_id": row["workspace_id"],
        "name": row["name"],
        "description": row["description"],
        "archived": bool(row["archived"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_project(conn: sqlite3.Connection, workspace_id: str, name: str,
                   description: str | None) -> sqlite3.Row:
    """Insert an unarchived project bound to `workspace_id` (AC-3.2)."""
    now = db.utc_now()
    project_id = db.new_id()
    conn.execute(
        "INSERT INTO projects (id, workspace_id, name, description, archived,"
        " created_at, updated_at) VALUES (?, ?, ?, ?, 0, ?, ?)",
        (project_id, workspace_id, name, description, now, now),
    )
    row = conn.execute(
        "SELECT * FROM projects WHERE id = ? AND workspace_id = ?",
        (project_id, workspace_id),
    ).fetchone()
    if row is None:
        raise LookupError("expected project row missing after write")
    return row


def list_for_workspace(conn: sqlite3.Connection, workspace_id: str
                       ) -> list[sqlite3.Row]:
    """All projects of a workspace, archived included (AC-3.1)."""
    return conn.execute(
        "SELECT * FROM projects WHERE workspace_id = ?"
        " ORDER BY created_at ASC, rowid ASC",
        (workspace_id,),
    ).fetchall()


def find_project(conn: sqlite3.Connection, workspace_id: str,
                 project_id: str) -> sqlite3.Row | None:
    """Workspace-scoped lookup; a project of another workspace is None."""
    return conn.execute(
        "SELECT * FROM projects WHERE id = ? AND workspace_id = ?",
        (project_id, workspace_id),
    ).fetchone()


def update_project(conn: sqlite3.Connection, workspace_id: str,
                   project_id: str, *, name: str, description: str | None,
                   archived: bool) -> sqlite3.Row:
    """Full fixed-column UPDATE; `workspace_id` is never part of the SET."""
    conn.execute(
        "UPDATE projects SET name = ?, description = ?, archived = ?,"
        " updated_at = ? WHERE id = ? AND workspace_id = ?",
        (name, description, 1 if archived else 0, db.utc_now(), project_id,
         workspace_id),
    )
    row = find_project(conn, workspace_id, project_id)
    if row is None:
        raise LookupError("expected project row missing after update")
    return row
