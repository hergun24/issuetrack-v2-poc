"""Registration: POST /api/auth/register (AC-1.1)."""

from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient


def test_register_creates_user_with_lowercased_email(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/auth/register",
        json={
            "email": "Alice@Example.COM",
            "password": "Password123!",
            "display_name": "Alice",
        },
    )
    assert response.status_code == 201
    body = response.json()
    # Exact contract shape: {id, email, display_name}; never a password/hash.
    assert set(body.keys()) == {"id", "email", "display_name"}
    assert body["email"] == "alice@example.com"
    assert body["display_name"] == "Alice"
    assert isinstance(body["id"], str) and body["id"]
    assert "password" not in response.text.lower()
    assert "scrypt" not in response.text.lower()


def test_register_duplicate_email_is_case_insensitive_422(
    client: TestClient, db_path: str
) -> None:
    first = client.post(
        "/api/auth/register",
        json={
            "email": "bob@example.com",
            "password": "Password123!",
            "display_name": "Bob",
        },
    )
    assert first.status_code == 201

    duplicate = client.post(
        "/api/auth/register",
        json={
            "email": "BOB@EXAMPLE.COM",
            "password": "AnotherPassword1!",
            "display_name": "Bob Two",
        },
    )
    assert duplicate.status_code == 422
    err = duplicate.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert "message" in err
    # Only one user exists; the duplicate did not create a second record.
    conn = sqlite3.connect(db_path)
    try:
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()
    assert count == 1

    # The original credential still works, proving the row was untouched.
    login = client.post(
        "/api/auth/login",
        json={"email": "bob@example.com", "password": "Password123!"},
    )
    assert login.status_code == 200


def test_register_rejects_invalid_email_format(client: TestClient) -> None:
    response = client.post(
        "/api/auth/register",
        json={
            "email": "not-an-email",
            "password": "Password123!",
            "display_name": "Bad",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_register_rejects_out_of_range_fields(client: TestClient) -> None:
    # Password too short (< 8).
    short_pw = client.post(
        "/api/auth/register",
        json={"email": "c@example.com", "password": "short",
              "display_name": "C"},
    )
    assert short_pw.status_code == 422

    # Display name too long (> 100 after trim).
    long_name = client.post(
        "/api/auth/register",
        json={"email": "d@example.com", "password": "Password123!",
              "display_name": "D" * 101},
    )
    assert long_name.status_code == 422

    # Missing required field.
    missing = client.post(
        "/api/auth/register",
        json={"email": "e@example.com", "password": "Password123!"},
    )
    assert missing.status_code == 422


def test_register_malformed_json_returns_400_validation_error(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/auth/register",
        content="{this is not json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
