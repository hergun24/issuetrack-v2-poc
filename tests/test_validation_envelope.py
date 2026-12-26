"""Cross-cutting envelope + validation tests (AC-7.1/7.2 subset, Slice 1)."""

from __future__ import annotations

from fastapi.testclient import TestClient


# --- 404 / 405 with the standard envelope ---------------------------------


def test_unknown_endpoint_returns_404_envelope(client: TestClient) -> None:
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    err = response.json()["error"]
    assert err["code"] == "NOT_FOUND"
    assert isinstance(err["message"], str) and err["message"]


def test_unsupported_verb_returns_405_envelope(client: TestClient) -> None:
    response = client.put("/api/health")
    assert response.status_code == 405
    err = response.json()["error"]
    assert err["code"] == "METHOD_NOT_ALLOWED"


# --- 401 semantics on protected endpoints ---------------------------------


def test_missing_bearer_token_is_401_unauthenticated(client: TestClient) -> None:
    response = client.get("/api/me")
    assert response.status_code == 401
    err = response.json()["error"]
    assert err["code"] == "UNAUTHENTICATED"


def test_malformed_authorization_header_is_401(client: TestClient) -> None:
    for header_value in ("Basic dXNlcjpwYXNz", "Bearer", "Bearer   ",
                         "bearer"):
        response = client.get("/api/me",
                              headers={"Authorization": header_value})
        assert response.status_code == 401, header_value
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_logged_out_token_is_401(client: TestClient,
                                 registered_user: dict) -> None:
    login = client.post(
        "/api/auth/login",
        json={"email": registered_user["email"],
              "password": registered_user["password"]},
    )
    token = login.json()["token"]
    assert client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {token}"}).status_code == 204
    after = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert after.status_code == 401
    assert after.json()["error"]["code"] == "UNAUTHENTICATED"


# --- 422 semantic validation (field limits, formats) ----------------------


def test_register_validation_matrix(client: TestClient) -> None:
    base = {"email": "matrix@example.com", "password": "Password123!",
            "display_name": "Matrix"}
    cases = [
        {"email": ""},
        {"email": "a"},
        {"email": "a@b@b"},
        {"email": "a b@c.com"},
        {"email": "x" * 255 + "@example.com"},
        {"password": ""},
        {"password": "1234567"},
        {"password": "p" * 129},
        {"display_name": ""},
        {"display_name": " "},
        {"display_name": "x" * 101},
    ]
    for override in cases:
        payload = {**base, **override}
        response = client.post("/api/auth/register", json=payload)
        assert response.status_code == 422, (override, response.text)
        err = response.json()["error"]
        assert err["code"] == "VALIDATION_ERROR", override
        assert "message" in err


def test_register_boundary_values_succeed(client: TestClient) -> None:
    # Minimum lengths: email 3, password 8, display_name 1 (after trim).
    ok_min = client.post(
        "/api/auth/register",
        json={"email": "a@b", "password": "12345678",
              "display_name": "A"},
    )
    assert ok_min.status_code == 201

    # Maximum lengths: email 254, password 128, display_name 100.
    ok_max = client.post(
        "/api/auth/register",
        json={"email": "x" * 246 + "@e.co",
              "password": "p" * 128,
              "display_name": "N" * 100},
    )
    assert ok_max.status_code == 201

    # One char over the email cap (255 > 254) must be rejected.
    over = client.post(
        "/api/auth/register",
        json={"email": "x" * 250 + "@e.co", "password": "Password123!",
              "display_name": "Over"},
    )
    assert over.status_code == 422


def test_password_whitespace_is_never_trimmed(client: TestClient) -> None:
    # "12345678 " (9 chars incl. trailing space) is stored verbatim.
    created = client.post(
        "/api/auth/register",
        json={"email": "ws@example.com", "password": "12345678 ",
              "display_name": "WS"},
    )
    assert created.status_code == 201
    with_space = client.post("/api/auth/login",
                             json={"email": "ws@example.com",
                                   "password": "12345678 "})
    assert with_space.status_code == 200
    trimmed = client.post("/api/auth/login",
                          json={"email": "ws@example.com",
                                "password": "12345678"})
    assert trimmed.status_code == 401


def test_non_object_json_body_is_422(client: TestClient) -> None:
    for payload in ([1, 2], '"text"', 7, True, None):
        response = client.post("/api/auth/register", json=payload)
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_oversized_body_is_rejected(client: TestClient) -> None:
    # > 1 MiB of JSON body must be refused with VALIDATION_ERROR (NFR-006).
    padding = "x" * (1024 * 1024 + 1024)
    response = client.post(
        "/api/auth/register",
        json={"email": "big@example.com", "password": "Password123!",
              "display_name": padding},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_duplicate_email_response_is_stable_envelope(client: TestClient) -> None:
    first = client.post(
        "/api/auth/register",
        json={"email": "dup@example.com", "password": "Password123!",
              "display_name": "Dup"},
    )
    assert first.status_code == 201

    for email in ("dup@example.com", "DUP@example.com", "dup@EXAMPLE.com"):
        response = client.post(
            "/api/auth/register",
            json={"email": email, "password": "Password123!",
                  "display_name": "Dup"},
        )
        assert response.status_code == 422, email
        err = response.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"
        assert "message" in err


def test_missing_required_fields_are_422(client: TestClient) -> None:
    for payload in (
        {},
        {"email": "only@example.com"},
        {"email": "only@example.com", "password": "Password123!"},
        {"password": "Password123!", "display_name": "NoEmail"},
        {"email": "x@example.com", "display_name": "NoPassword"},
    ):
        response = client.post("/api/auth/register", json=payload)
        assert response.status_code == 422, payload
        err = response.json()["error"]
        assert err["code"] == "VALIDATION_ERROR"

    login_only = client.post("/api/auth/login", json={"email": "a@b"})
    assert login_only.status_code == 422
    assert login_only.json()["error"]["code"] == "VALIDATION_ERROR"


def test_malformed_json_on_login_is_400(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        content=b'{"email": "a@b", ',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unhandled_exception_masks_details(tmp_path) -> None:
    # AC-7.2 / SEC-024: a 500 must be the generic envelope, with zero
    # traceback, SQL, or secret material in the payload.
    from fastapi.testclient import TestClient as TC

    from app.main import create_app

    app = create_app(str(tmp_path / "masking.db"))

    @app.get("/api/boom")
    def _boom() -> None:
        raise RuntimeError("secret SQL: SELECT password_hash FROM users")

    client = TC(app, raise_server_exceptions=False)
    response = client.get("/api/boom")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "Traceback" not in response.text
    assert "password_hash" not in response.text
    assert "SELECT" not in response.text
