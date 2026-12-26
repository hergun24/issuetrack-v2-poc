"""Login: POST /api/auth/login (AC-1.2)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_login_returns_token_and_user_shape(
    client: TestClient, registered_user: dict
) -> None:
    response = client.post(
        "/api/auth/login",
        json={
            "email": registered_user["email"],
            "password": registered_user["password"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"token", "user"}
    assert isinstance(body["token"], str) and len(body["token"]) >= 20
    assert set(body["user"].keys()) == {"id", "email", "display_name"}
    assert body["user"]["email"] == "alice@example.com"


def test_login_email_is_case_insensitive(
    client: TestClient, registered_user: dict
) -> None:
    response = client.post(
        "/api/auth/login",
        json={"email": "ALICE@EXAMPLE.COM",
              "password": registered_user["password"]},
    )
    assert response.status_code == 200


def test_login_wrong_password_and_unknown_email_are_indistinguishable(
    client: TestClient, registered_user: dict
) -> None:
    wrong_password = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"], "password": "WrongPass123!"},
    )
    unknown_email = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPass123!"},
    )
    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    # AC-1.2 / SEC-002: identical generic body for both failure modes.
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["error"]["code"] == "AUTHENTICATION_FAILED"
    assert "token" not in wrong_password.json()


def test_login_tokens_are_unique_per_session(
    client: TestClient, registered_user: dict
) -> None:
    first = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"],
              "password": registered_user["password"]},
    )
    second = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"],
              "password": registered_user["password"]},
    )
    assert first.status_code == second.status_code == 200
    assert first.json()["token"] != second.json()["token"]
