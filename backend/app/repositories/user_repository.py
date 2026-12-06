"""Database operations for User records."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.provider_config import ProviderConfig
from app.models.user import User


class UserRepository:
    """Repository for managing User persistence."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Fetch a user by primary key."""
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        """Fetch a user by normalized email address."""
        stmt = select(User).where(User.email == email.strip().lower())
        return self.db.scalar(stmt)

    def create(
        self,
        *,
        email: str,
        full_name: str,
        hashed_password: str,
    ) -> User:
        """Create a user along with their default provider configuration."""
        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            hashed_password=hashed_password,
            is_active=True,
        )
        self.db.add(user)
        self.db.flush()

        default_config = ProviderConfig(user_id=user.id)
        self.db.add(default_config)
        self.db.commit()
        self.db.refresh(user)
        return user
