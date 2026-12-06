"""Authentication service handling registration and login."""

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)


class AuthService:
    """Service orchestrating user registration and JWT login."""

    def __init__(self, db: Session) -> None:
        self.user_repo = UserRepository(db)

    def register(self, payload: RegisterRequest) -> User:
        """Register a new active user if email is not already taken."""
        existing = self.user_repo.get_by_email(payload.email)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        hashed = hash_password(payload.password)
        return self.user_repo.create(
            email=payload.email,
            full_name=payload.full_name,
            hashed_password=hashed,
        )

    def login(self, payload: LoginRequest) -> TokenResponse:
        """Authenticate credentials and issue a signed JWT bearer token."""
        user = self.user_repo.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive.",
            )

        token, expires_in = create_access_token(subject=str(user.id))
        return TokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in_seconds=expires_in,
            user=UserResponse.model_validate(user),
        )
