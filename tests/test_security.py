"""Security behaviour tests: hashing, token handling, session hygiene."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from app import security


def test_password_hash_is_scrypt_encoded_with_unique_salt() -> None:
    h1 = security.hash_password("Password123!")
    h2 = security.hash_password("Password123!")
    assert h1.startswith("scrypt$")
    assert h2.startswith("scrypt$")
    # Unique salt per hash -> distinct digests for the same password.
    assert h1 != h2
    assert security.verify_password("Password123!", h1)
    assert not security.verify_password("wrong", h1)


def test_verify_password_rejects_corrupt_encoded_hash() -> None:
    assert security.verify_password("x", "not-a-scrypt-hash") is False
    assert security.verify_password("x", "scrypt$1$2$3$zz$yy") is False
    assert security.verify_password("x", "") is False
    assert security.verify_password("x", None) is False  # type: ignore[arg-type]


def test_tokens_are_256_bit_urlsafe_and_hashed_in_db(
    client: TestClient, registered_user: dict, db_path: str
) -> None:
    login = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"],
              "password": registered_user["password"]},
    )
    token = login.json()["token"]
    assert len(token) >= 40  # 32 random bytes -> 43 urlsafe chars

    # The database stores only the SHA-256 digest, never the raw token.
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute("SELECT token_hash FROM sessions").fetchall()
    finally:
        conn.close()
    assert rows
    assert all(row[0] != token for row in rows)
    assert all(len(row[0]) == 64 for row in rows)  # sha256 hex digest


def test_password_hash_is_never_returned_by_any_endpoint(
    client: TestClient, registered_user: dict
) -> None:
    register_body = client.post(
        "/api/auth/register",
        json={"email": "leak@example.com", "password": "Password123!",
              "display_name": "Leak"},
    ).text
    assert "password_hash" not in register_body

    login_body = client.post(
        "/api/auth/login",
        json={"email": "leak@example.com", "password": "Password123!"},
    ).text
    assert "password_hash" not in login_body

    login = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"],
              "password": registered_user["password"]},
    )
    me_body = client.get(
        "/api/me",
        headers={"Authorization": f"Bearer {login.json()['token']}"},
    ).text
    assert "password_hash" not in me_body


def test_login_rate_limit_returns_429_after_burst(
    client: TestClient, registered_user: dict
) -> None:
    email = registered_user["email"]
    seen_429 = False
    for _ in range(12):
        response = client.post("/api/auth/login",
                               json={"email": email, "password": "nope-wrong"})
        if response.status_code == 429:
            seen_429 = True
            assert response.json()["error"]["code"] == "RATE_LIMITED"
            break
    assert seen_429, "expected a 429 within the configured burst window"


def test_rate_limit_resets_after_window(
    client: TestClient, registered_user: dict
) -> None:
    from app import config, deps

    email = registered_user["email"]
    for _ in range(config.LOGIN_RATE_LIMIT_MAX):
        client.post("/api/auth/login",
                    json={"email": email, "password": "nope-wrong"})
    exhausted = client.post("/api/auth/login",
                            json={"email": email, "password": "nope-wrong"})
    assert exhausted.status_code == 429
    deps.login_limiter.reset()
    recovered = client.post(
        "/api/auth/login",
        json={"email": email, "password": registered_user["password"]},
    )
    assert recovered.status_code == 200
