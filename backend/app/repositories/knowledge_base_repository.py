"""Database operations for user-owned KnowledgeBase records."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase


class KnowledgeBaseRepository:
    """Repository enforcing user ownership for knowledge bases."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(self, user_id: uuid.UUID) -> list[KnowledgeBase]:
        """List all knowledge bases belonging to a user."""
        stmt = (
            select(KnowledgeBase)
            .where(KnowledgeBase.user_id == user_id)
            .order_by(KnowledgeBase.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def list_for_user_with_counts(
        self,
        user_id: uuid.UUID,
    ) -> list[tuple[KnowledgeBase, int]]:
        """List user's knowledge bases alongside real document counts."""
        stmt = (
            select(KnowledgeBase, func.count(Document.id))
            .outerjoin(
                Document,
                (Document.knowledge_base_id == KnowledgeBase.id)
                & (Document.user_id == user_id),
            )
            .where(KnowledgeBase.user_id == user_id)
            .group_by(KnowledgeBase.id)
            .order_by(KnowledgeBase.created_at.desc())
        )
        return [(kb, int(count)) for kb, count in self.db.execute(stmt).all()]

    def get_by_id_for_user(
        self,
        knowledge_base_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> KnowledgeBase | None:
        """Fetch a knowledge base only if owned by the specified user."""
        stmt = select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id,
            KnowledgeBase.user_id == user_id,
        )
        return self.db.scalar(stmt)

    def get_by_name_for_user(
        self,
        name: str,
        user_id: uuid.UUID,
    ) -> KnowledgeBase | None:
        """Fetch a knowledge base by name scoped to the specified user."""
        stmt = select(KnowledgeBase).where(
            KnowledgeBase.name == name.strip(),
            KnowledgeBase.user_id == user_id,
        )
        return self.db.scalar(stmt)

    def create(
        self,
        *,
        user_id: uuid.UUID,
        name: str,
        description: str | None = None,
    ) -> KnowledgeBase:
        """Create a knowledge base owned by the specified user."""
        kb = KnowledgeBase(
            user_id=user_id,
            name=name.strip(),
            description=description.strip() if description else None,
        )
        self.db.add(kb)
        self.db.commit()
        self.db.refresh(kb)
        return kb

    def update(
        self,
        kb: KnowledgeBase,
        *,
        name: str | None = None,
        description: str | None = None,
        update_description: bool = False,
    ) -> KnowledgeBase:
        """Update knowledge base name and/or description."""
        if name is not None:
            kb.name = name.strip()
        if update_description:
            kb.description = description.strip() if description else None
        self.db.add(kb)
        self.db.commit()
        self.db.refresh(kb)
        return kb

    def delete(self, kb: KnowledgeBase) -> None:
        """Delete a knowledge base record (cascading owned documents and chunks)."""
        self.db.delete(kb)
        self.db.commit()
