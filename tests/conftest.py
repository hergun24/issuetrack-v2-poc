"""Pytest configuration: fresh isolated SQLite database per test."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app import deps  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    """The login limiter is process-global; reset it so tests stay isolated."""
    deps.login_limiter.reset()


@pytest.fixture()
def db_path(tmp_path: Path) -> str:
    """Unique temporary database file for each test (full isolation)."""
    return str(tmp_path / "issuetrack-test.db")


@pytest.fixture()
def client(db_path: str) -> TestClient:
    """TestClient bound to an isolated database."""
    return TestClient(create_app(db_path))


@pytest.fixture()
def registered_user(client: TestClient) -> dict:
    """A freshly registered user; returns the registration payload."""
    payload = {
        "email": "Alice@Example.com",
        "password": "Password123!",
        "display_name": "Alice",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return payload


def login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/api/auth/login",
                           json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["token"]


@pytest.fixture()
def auth_headers(client: TestClient, registered_user: dict) -> dict:
    """Bearer headers for one active session of the registered user."""
    token = login(client, registered_user["email"],
                  registered_user["password"])
    return {"Authorization": f"Bearer {token}"}
