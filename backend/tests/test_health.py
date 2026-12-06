"""Tests for application and database health endpoints."""

from unittest.mock import patch

from app.core.database import DatabaseHealthResult
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_root_endpoint() -> None:
    """Root endpoint returns service entry metadata."""
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["service"] == "AI Document Assistant"
    assert payload["health"] == "/api/v1/health"


def test_health_endpoint() -> None:
    """Application health endpoint returns ok status."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "AI Document Assistant"
    assert "timestamp" in payload


def test_database_health_connected_with_pgvector() -> None:
    """Database health returns 200 when PostgreSQL and pgvector are ready."""
    mocked_result = DatabaseHealthResult(
        connected=True,
        pgvector_enabled=True,
        latency_ms=1.25,
        detail="PostgreSQL reachable and pgvector extension enabled.",
    )
    with patch("app.api.v1.health.check_database_health", return_value=mocked_result):
        response = client.get("/api/v1/health/database")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
    assert payload["pgvector_enabled"] is True


def test_database_health_degraded_without_pgvector() -> None:
    """Database health returns 503 when PostgreSQL is reachable without pgvector."""
    mocked_result = DatabaseHealthResult(
        connected=True,
        pgvector_enabled=False,
        latency_ms=1.8,
        detail="PostgreSQL reachable, but pgvector extension is not enabled.",
    )
    with patch("app.api.v1.health.check_database_health", return_value=mocked_result):
        response = client.get("/api/v1/health/database")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["database"] == "connected"
    assert payload["pgvector_enabled"] is False


def test_database_health_unhealthy_when_unreachable() -> None:
    """Database health returns 503 when database is unreachable."""
    mocked_result = DatabaseHealthResult(
        connected=False,
        pgvector_enabled=False,
        latency_ms=None,
        detail="Database unreachable (OperationalError).",
    )
    with patch("app.api.v1.health.check_database_health", return_value=mocked_result):
        response = client.get("/api/v1/health/database")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "unhealthy"
    assert payload["database"] == "disconnected"
