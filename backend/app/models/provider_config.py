"""Provider and RAG pipeline configuration ORM model."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import GUID, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class ProviderConfig(TimestampMixin, Base):
    """Per-user configurable embedding, chunking, and LLM settings."""

    __tablename__ = "provider_configs"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    llm_provider: Mapped[str] = mapped_column(
        String(50),
        default="gemini",
        nullable=False,
    )
    llm_model: Mapped[str] = mapped_column(
        String(150),
        default="gemini-3.5-flash-lite",
        nullable=False,
    )
    embedding_provider: Mapped[str] = mapped_column(
        String(50),
        default="sentence-transformers",
        nullable=False,
    )
    embedding_model: Mapped[str] = mapped_column(
        String(150),
        default="BAAI/bge-m3",
        nullable=False,
    )
    chunk_size_tokens: Mapped[int] = mapped_column(
        Integer,
        default=800,
        nullable=False,
    )
    chunk_overlap_tokens: Mapped[int] = mapped_column(
        Integer,
        default=150,
        nullable=False,
    )
    top_k: Mapped[int] = mapped_column(Integer, default=5, nullable=False)

    user: Mapped["User"] = relationship(back_populates="provider_config")
