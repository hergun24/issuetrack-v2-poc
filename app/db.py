"""SQLite access layer: schema migrations, WAL, foreign keys, helpers.

- Parameterized (`?`) queries only; no string-interpolated user input (SEC-022).
- WAL journal mode + foreign key enforcement per 04-TECHNICAL-CONSTRAINTS.md.
- Schema versioning via a `schema_migrations` table so boot-time migrations are
  idempotent and forward-only.
- Writes use BEGIN IMMEDIATE so business mutations commit atomically (SEC-032).
"""

from __future__ import annotations

import datetime
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from . import config

SCHEMA_VERSION = 3

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id            TEXT PRIMARY KEY CHECK (length(id) <= 64),
    email         TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id         TEXT PRIMARY KEY CHECK (length(id) <= 64),
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_token_hash ON sessions(token_hash);
CREATE INDEX IF NOT EXISTS idx_sessions_user_id    ON sessions(user_id);

CREATE TABLE IF NOT EXISTS workspaces (
    id          TEXT PRIMARY KEY CHECK (length(id) <= 64),
    name        TEXT NOT NULL,
    created_by  TEXT NOT NULL REFERENCES users(id),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_members (
    id            TEXT PRIMARY KEY CHECK (length(id) <= 64),
    workspace_id  TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id       TEXT NOT NULL REFERENCES users(id),
    role          TEXT NOT NULL CHECK (role IN ('ADMIN', 'MEMBER')),
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    UNIQUE (workspace_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_workspace_members_ws    ON workspace_members(workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_members_user  ON workspace_members(user_id);

CREATE TABLE IF NOT EXISTS activity_events (
    id            TEXT PRIMARY KEY CHECK (length(id) <= 64),
    workspace_id  TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    actor_id      TEXT NOT NULL REFERENCES users(id),
    action        TEXT NOT NULL,
    target_type   TEXT NOT NULL CHECK (target_type IN
                     ('workspace', 'user', 'project', 'issue', 'comment')),
    target_id     TEXT,
    created_at    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_activity_ws_time ON activity_events(workspace_id, created_at);

CREATE TABLE IF NOT EXISTS projects (
    id           TEXT PRIMARY KEY CHECK (length(id) <= 64),
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    description  TEXT,
    archived     INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1)),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_projects_ws ON projects(workspace_id);

CREATE TABLE IF NOT EXISTS issues (
    id           TEXT PRIMARY KEY CHECK (length(id) <= 64),
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    project_id   TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title        TEXT NOT NULL,
    description  TEXT,
    type         TEXT NOT NULL CHECK (type IN ('BUG', 'TASK')),
    status       TEXT NOT NULL CHECK (status IN
                     ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')),
    priority     TEXT NOT NULL CHECK (priority IN
                     ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    assignee_id  TEXT REFERENCES users(id),
    due_date     TEXT,
    deleted      INTEGER NOT NULL DEFAULT 0 CHECK (deleted IN (0, 1)),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_issues_ws        ON issues(workspace_id);
CREATE INDEX IF NOT EXISTS idx_issues_project   ON issues(project_id);
CREATE INDEX IF NOT EXISTS idx_issues_assignee  ON issues(assignee_id);

CREATE TABLE IF NOT EXISTS comments (
    id         TEXT PRIMARY KEY CHECK (length(id) <= 64),
    issue_id   TEXT NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    author_id  TEXT NOT NULL REFERENCES users(id),
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_comments_issue ON comments(issue_id);
"""


def connect(db_path: str | None = None) -> sqlite3.Connection:
    """Open a connection with WAL mode and foreign keys enforced."""
    path = db_path or config.DB_PATH
    conn = sqlite3.connect(path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


@contextmanager
def get_connection(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Context-managed connection; commits on success, rolls back on error."""
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def write_transaction(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Write transaction taking the database write lock up front.

    `BEGIN IMMEDIATE` serializes writers so check-then-act invariants (the
    last-ADMIN rule, SEC-015) and business state + its `ActivityEvent` row
    (SEC-032) commit atomically across concurrent connections.
    """
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _get_user_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("PRAGMA user_version").fetchone()
    return int(row[0])


def migrate(db_path: str | None = None) -> None:
    """Idempotent, forward-only schema initialization executed on boot."""
    config.ensure_parent_dir(db_path or config.DB_PATH)
    with get_connection(db_path) as conn:
        version = _get_user_version(conn)
        if version < SCHEMA_VERSION:
            conn.executescript(_SCHEMA_SQL)
            conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)


def new_id() -> str:
    """Opaque identifier (up to 64 chars) with no embedded user data."""
    return uuid.uuid4().hex


def utc_now() -> str:
    """ISO-8601 UTC timestamp with second precision and `Z` suffix."""
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
