"""User and session data access (parameterized SQL only, SEC-022)."""

from __future__ import annotations

import sqlite3
from typing import Any

from .. import db, security


def to_public(row: sqlite3.Row) -> dict[str, Any]:
    """Project a user row to the contract shape (never includes the hash)."""
    return {"id": row["id"], "email": row["email"],
            "display_name": row["display_name"]}


def find_by_email_lc(conn: sqlite3.Connection, email_lc: str
                     ) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM users WHERE email = ?", (email_lc,)
    ).fetchone()


def _read_row(conn: sqlite3.Connection, sql: str,
              params: tuple) -> sqlite3.Row:
    """Fetch one row; a missing row after INSERT/UPDATE is a server bug."""
    row = conn.execute(sql, params).fetchone()
    if row is None:
        raise LookupError("expected row missing after write")
    return row


def find_by_id(conn: sqlite3.Connection, user_id: str
               ) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()


def create_user(conn: sqlite3.Connection, email: str, password: str,
                display_name: str) -> sqlite3.Row:
    """Insert a user; raises sqlite3.IntegrityError on duplicate email."""
    now = db.utc_now()
    password_hash = security.hash_password(password)
    user_id = db.new_id()
    conn.execute(
        "INSERT INTO users (id, email, display_name, password_hash,"
        " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, email, display_name, password_hash, now, now),
    )
    return _read_row(conn,
                     "SELECT * FROM users WHERE id = ?", (user_id,))


def update_display_name(conn: sqlite3.Connection, user_id: str,
                        display_name: str) -> sqlite3.Row:
    now = db.utc_now()
    conn.execute(
        "UPDATE users SET display_name = ?, updated_at = ? WHERE id = ?",
        (display_name, now, user_id),
    )
    return _read_row(conn,
                     "SELECT * FROM users WHERE id = ?", (user_id,))


# --- Sessions -------------------------------------------------------------


def create_session(conn: sqlite3.Connection, user_id: str) -> str:
    """Mint an opaque token; persist only its SHA-256 digest (SEC-003)."""
    token = security.generate_token()
    conn.execute(
        "INSERT INTO sessions (id, user_id, token_hash, created_at)"
        " VALUES (?, ?, ?, ?)",
        (db.new_id(), user_id, security.hash_token(token), db.utc_now()),
    )
    return token


def find_session_by_token(conn: sqlite3.Connection, token: str
                          ) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM sessions WHERE token_hash = ?",
        (security.hash_token(token),),
    ).fetchone()


def delete_session_by_token(conn: sqlite3.Connection, token: str) -> int:
    """Delete exactly the session matching this token; return rows deleted."""
    cur = conn.execute(
        "DELETE FROM sessions WHERE token_hash = ?",
        (security.hash_token(token),),
    )
    return cur.rowcount
