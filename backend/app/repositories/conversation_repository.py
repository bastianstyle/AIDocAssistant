"""Database operations for user-owned Conversation and ChatMessage records."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.conversation import ChatMessage, Conversation


class ConversationRepository:
    """Repository enforcing user ownership on conversations and messages."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(self, user_id: uuid.UUID) -> list[Conversation]:
        """List conversations belonging to a user."""
        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_by_id_for_user(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Conversation | None:
        """Fetch a conversation only if owned by the specified user."""
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
        return self.db.scalar(stmt)

    def create(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID | None,
        title: str,
    ) -> Conversation:
        """Create a new conversation owned by the specified user."""
        conv = Conversation(
            user_id=user_id,
            knowledge_base_id=knowledge_base_id,
            title=title.strip()[:255] or "New Conversation",
        )
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def add_message(
        self,
        *,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str,
        content: str,
        citations_json: list[dict[str, Any]] | None = None,
        model_name: str | None = None,
    ) -> ChatMessage:
        """Append a message to an owned conversation."""
        msg = ChatMessage(
            conversation_id=conversation_id,
            user_id=user_id,
            role=role,
            content=content,
            citations_json=citations_json,
            model_name=model_name,
        )
        self.db.add(msg)
        self.db.commit()
        self.db.refresh(msg)
        return msg

    def list_messages_for_user(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[ChatMessage]:
        """List messages for a conversation only if owned by the specified user."""
        stmt = (
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conversation_id,
                ChatMessage.user_id == user_id,
            )
            .order_by(ChatMessage.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def delete_for_user(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> bool:
        """Delete an owned conversation and its messages."""
        conv = self.get_by_id_for_user(conversation_id, user_id)
        if conv is None:
            return False
        self.db.delete(conv)
        self.db.commit()
        return True
