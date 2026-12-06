"""Pydantic schemas for service and database health endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response schema for application liveness check."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


class DatabaseHealthResponse(BaseModel):
    """Response schema for PostgreSQL and pgvector readiness check."""

    status: Literal["ok", "degraded", "unhealthy"]
    database: Literal["connected", "disconnected"]
    pgvector_enabled: bool
    latency_ms: float | None
    detail: str
    timestamp: datetime
