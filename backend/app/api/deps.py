"""FastAPI dependencies for database sessions, auth, and AI providers."""

import uuid
from functools import lru_cache

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.services.dashboard_service import DashboardService
from app.services.embedding_service import (
    EmbeddingProviderError,
    EmbeddingService,
    build_embedding_service,
)
from app.services.llm_service import LLMProvider, LLMProviderError, build_llm_provider

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated user from a Bearer JWT."""
    auth_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise auth_error

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except (InvalidTokenError, ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = UserRepository(db).get_by_id(user_id)
    if user is None or not user.is_active:
        raise auth_error
    return user


@lru_cache
def _cached_embedding_service() -> EmbeddingService:
    return build_embedding_service(get_settings())


def get_embedding_service() -> EmbeddingService:
    """Return configured EmbeddingService instance."""
    try:
        return _cached_embedding_service()
    except EmbeddingProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def get_llm_provider(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LLMProvider:
    """Return the authenticated user's OpenAI or Gemini provider."""
    try:
        settings = get_settings()
        config = DashboardService(db).get_or_create_provider_config(current_user.id)
        return build_llm_provider(
            settings,
            provider_name=config.llm_provider,
            model_name=config.llm_model,
        )
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
