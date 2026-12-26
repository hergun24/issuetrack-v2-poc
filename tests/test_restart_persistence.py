"""Restart persistence on a shared SQLite file (NFR-009).

Records written by one app instance must be fully visible to a fresh
instance started later on the same DB file, including session validity
(bearer tokens survive a process restart).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import create_app


def test_data_survives_process_restart(tmp_path) -> None:
    db_file = str(tmp_path / "shared.db")

    first = TestClient(create_app(db_file))
    created = first.post(
        "/api/auth/register",
        json={"email": "Ada@Example.com", "password": "Password123!",
              "display_name": "Ada"},
    )
    assert created.status_code == 201
    login = first.post(
        "/api/auth/login",
        json={"email": "ada@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200
    token = login.json()["token"]

    # A brand-new app instance (fresh process equivalent: new app + new
    # connection pool) on the same file must see every committed record.
    second = TestClient(create_app(db_file))
    me = second.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json() == {"id": created.json()["id"],
                         "email": "ada@example.com",
                         "display_name": "Ada"}

    # The display name written before the restart is preserved too.
    patch = second.patch("/api/me",
                         headers={"Authorization": f"Bearer {token}"},
                         json={"display_name": "Ada Lovelace"})
    assert patch.status_code == 200
    third = TestClient(create_app(db_file))
    reread = third.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert reread.status_code == 200
    assert reread.json()["display_name"] == "Ada Lovelace"


def test_logout_survives_process_restart(tmp_path) -> None:
    db_file = str(tmp_path / "shared.db")

    first = TestClient(create_app(db_file))
    first.post("/api/auth/register",
               json={"email": "bo@example.com", "password": "Password123!",
                     "display_name": "Bo"})
    login = first.post("/api/auth/login",
                       json={"email": "bo@example.com",
                             "password": "Password123!"})
    token = login.json()["token"]

    first.post("/api/auth/logout",
               headers={"Authorization": f"Bearer {token}"})

    # A restarted instance must honour the deleted session row.
    second = TestClient(create_app(db_file))
    after = second.get("/api/me",
                       headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401
    assert after.json()["error"]["code"] == "UNAUTHENTICATED"
