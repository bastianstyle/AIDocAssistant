"""Protected dashboard analytics and provider settings endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.dashboard import (
    DashboardSummaryResponse,
    ProviderConfigResponse,
    ProviderConfigUpdate,
)
from app.services.dashboard_service import DashboardService

dashboard_router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
settings_router = APIRouter(prefix="/settings", tags=["Settings"])


@dashboard_router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Get real database-backed dashboard metrics and recent activity",
)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return real usage counts, processing status, recent activity, and config."""
    return DashboardService(db).get_dashboard_summary(current_user.id)


@settings_router.get(
    "/provider-config",
    response_model=ProviderConfigResponse,
    summary="Get user's active model and RAG configuration",
)
def get_provider_config(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProviderConfigResponse:
    """Return user's active LLM/embedding/chunking preferences without secrets."""
    service = DashboardService(db)
    cfg = service.get_or_create_provider_config(current_user.id)
    return service.to_provider_response(cfg)


@settings_router.patch(
    "/provider-config",
    response_model=ProviderConfigResponse,
    summary="Update user's model and RAG configuration",
)
def update_provider_config(
    payload: ProviderConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProviderConfigResponse:
    """Update user's LLM, embedding, chunking, or Top-K settings."""
    return DashboardService(db).update_provider_config(
        user_id=current_user.id,
        payload=payload,
    )
