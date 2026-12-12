"""Tests for health endpoints."""

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok() -> None:
    """GET /health returns 200 and status ok with X-Request-ID header."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "X-Request-ID" in response.headers


def test_health_ready_ok_when_db_reachable() -> None:
    """GET /health/ready reports ok when database check succeeds."""
    with patch("app.main.check_db_health", new=AsyncMock(return_value=True)):
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_ready_degraded_when_db_unreachable() -> None:
    """GET /health/ready reports degraded when database check fails."""
    with patch("app.main.check_db_health", new=AsyncMock(return_value=False)):
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "degraded", "database": "unreachable"}
