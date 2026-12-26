"""Health probe: GET /api/health (AC-6.1 / NFR-005)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_returns_200_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_public(client: TestClient) -> None:
    # No Authorization header needed; must never require auth.
    response = client.get("/api/health")
    assert response.status_code == 200


def test_health_returns_json_content_type(client: TestClient) -> None:
    response = client.get("/api/health")
    assert "application/json" in response.headers["content-type"]
