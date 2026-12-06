"""Health check endpoints for application and database readiness."""

from datetime import UTC, datetime

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.core.database import check_database_health
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Application liveness check",
)
def get_health() -> HealthResponse:
    """Return service health metadata without external dependency checks."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/database",
    response_model=DatabaseHealthResponse,
    summary="Database and pgvector readiness check",
)
def get_database_health(response: Response) -> DatabaseHealthResponse:
    """Verify PostgreSQL connectivity and pgvector extension status."""
    result = check_database_health()
    if result.connected and result.pgvector_enabled:
        overall_status = "ok"
        db_status = "connected"
        response.status_code = status.HTTP_200_OK
    elif result.connected:
        overall_status = "degraded"
        db_status = "connected"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        overall_status = "unhealthy"
        db_status = "disconnected"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return DatabaseHealthResponse(
        status=overall_status,
        database=db_status,
        pgvector_enabled=result.pgvector_enabled,
        latency_ms=result.latency_ms,
        detail=result.detail,
        timestamp=datetime.now(UTC),
    )
