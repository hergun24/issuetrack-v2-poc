"""Own profile: GET /api/me, PATCH /api/me (AC-1.4)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_get_me_returns_own_public_profile(
    client: TestClient, auth_headers: dict
) -> None:
    response = client.get("/api/me", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"id", "email", "display_name"}
    assert body["email"] == "alice@example.com"


def test_patch_me_updates_display_name(
    client: TestClient, auth_headers: dict
) -> None:
    response = client.patch(
        "/api/me", headers=auth_headers, json={"display_name": "Alice New"})
    assert response.status_code == 200
    assert response.json()["display_name"] == "Alice New"

    # Persisted: a subsequent GET reflects the change.
    reread = client.get("/api/me", headers=auth_headers)
    assert reread.json()["display_name"] == "Alice New"


def test_patch_me_cannot_escalate_email_or_other_ids(
    client: TestClient, auth_headers: dict
) -> None:
    # AC-1.4: attempt to change email / id via mass assignment must be ignored.
    response = client.patch(
        "/api/me",
        headers=auth_headers,
        json={
            "display_name": "Alice",
            "email": "attacker@evil.example",
            "id": "00000000000000000000000000000000",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "alice@example.com"
    assert body["id"] != "00000000000000000000000000000000"

    # Login still works with the original email, proving it was not changed.
    original = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "Password123!"},
    )
    assert original.status_code == 200


def test_me_endpoints_require_authentication(client: TestClient) -> None:
    assert client.get("/api/me").status_code == 401
    assert client.patch("/api/me", json={"display_name": "X"}).status_code == 401


def test_patch_me_invalid_display_name_is_422(
    client: TestClient, auth_headers: dict
) -> None:
    empty = client.patch("/api/me", headers=auth_headers,
                         json={"display_name": "   "})
    assert empty.status_code == 422
    too_long = client.patch("/api/me", headers=auth_headers,
                            json={"display_name": "X" * 101})
    assert too_long.status_code == 422
    missing = client.patch("/api/me", headers=auth_headers, json={})
    assert missing.status_code == 422


def test_patch_me_does_not_modify_another_user(
    client: TestClient, auth_headers: dict
) -> None:
    # AC-1.4: passing another user's id/email must leave their record intact.
    other = client.post(
        "/api/auth/register",
        json={"email": "bob@example.com", "password": "Password123!",
              "display_name": "Bob"},
    )
    assert other.status_code == 201
    bob_id = other.json()["id"]

    response = client.patch(
        "/api/me",
        headers=auth_headers,
        json={"display_name": "Alice Hacked", "id": bob_id,
              "email": "bob@example.com"},
    )
    assert response.status_code == 200
    assert response.json()["display_name"] == "Alice Hacked"
    assert response.json()["id"] != bob_id

    # Bob's session still sees his own unchanged profile.
    bob_token = client.post(
        "/api/auth/login",
        json={"email": "bob@example.com", "password": "Password123!"},
    ).json()["token"]
    bob_profile = client.get(
        "/api/me", headers={"Authorization": f"Bearer {bob_token}"})
    assert bob_profile.status_code == 200
    assert bob_profile.json()["id"] == bob_id
    assert bob_profile.json()["display_name"] == "Bob"
    assert bob_profile.json()["email"] == "bob@example.com"


def test_patch_me_requires_display_name_field(
    client: TestClient, auth_headers: dict
) -> None:
    # Only display_name is accepted; unrelated-only payload is rejected.
    response = client.patch("/api/me", headers=auth_headers,
                            json={"email": "nope@example.com"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
