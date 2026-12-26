"""Logout: POST /api/auth/logout (AC-1.3)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/auth/login",
                           json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["token"]


def test_logout_returns_204_and_invalidates_only_current_token(
    client: TestClient, registered_user: dict
) -> None:
    email = registered_user["email"]
    password = registered_user["password"]
    token_a = _login(client, email, password)
    token_b = _login(client, email, password)

    logout = client.post("/api/auth/logout",
                         headers={"Authorization": f"Bearer {token_a}"})
    assert logout.status_code == 204
    assert logout.content == b""

    # token_a is dead immediately.
    after_a = client.get("/api/me",
                         headers={"Authorization": f"Bearer {token_a}"})
    assert after_a.status_code == 401
    assert after_a.json()["error"]["code"] == "UNAUTHENTICATED"

    # token_b (a sibling session) survives logout of token_a.
    after_b = client.get("/api/me",
                         headers={"Authorization": f"Bearer {token_b}"})
    assert after_b.status_code == 200


def test_logout_requires_authentication(client: TestClient) -> None:
    response = client.post("/api/auth/logout")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_logout_with_unknown_token_is_401(client: TestClient) -> None:
    response = client.post("/api/auth/logout",
                           headers={"Authorization": "Bearer bogus-token"})
    assert response.status_code == 401
