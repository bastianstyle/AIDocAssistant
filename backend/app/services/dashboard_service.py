"""Dashboard analytics and user provider configuration service."""

import logging
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.conversation import ChatMessage, Conversation
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.provider_config import ProviderConfig
from app.schemas.dashboard import (
    DashboardSummaryResponse,
    DocumentStatusCounts,
    ProviderConfigResponse,
    ProviderConfigUpdate,
    RecentConversationSummary,
    RecentDocumentSummary,
)

logger = logging.getLogger(__name__)


class DashboardService:
    """Computes real database-backed metrics and manages user provider config."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def get_or_create_provider_config(self, user_id: uuid.UUID) -> ProviderConfig:
        """Fetch user's ProviderConfig or initialize defaults if absent."""
        stmt = select(ProviderConfig).where(ProviderConfig.user_id == user_id)
        cfg = self.db.scalar(stmt)
        if cfg is None:
            provider = self._default_llm_provider()
            cfg = ProviderConfig(
                user_id=user_id,
                llm_provider=provider,
                llm_model=self._default_llm_model(provider),
                embedding_provider=self.settings.embedding_provider,
                embedding_model=self.settings.embedding_model,
                chunk_size_tokens=self.settings.chunk_size_tokens,
                chunk_overlap_tokens=self.settings.chunk_overlap_tokens,
                top_k=self.settings.retrieval_top_k,
            )
            self.db.add(cfg)
            self.db.commit()
            self.db.refresh(cfg)
        elif not self._model_matches_provider(cfg.llm_provider, cfg.llm_model):
            provider = self._default_llm_provider()
            logger.warning(
                "Resetting unsupported saved LLM configuration for user %s",
                user_id,
            )
            cfg.llm_provider = provider
            cfg.llm_model = self._default_llm_model(provider)
            self.db.commit()
            self.db.refresh(cfg)
        return cfg

    def _default_llm_provider(self) -> str:
        if self.settings.gemini_key_configured and not self.settings.openai_key_configured:
            return "gemini"
        if self.settings.openai_key_configured and not self.settings.gemini_key_configured:
            return "openai"
        return (
            self.settings.llm_provider
            if self.settings.llm_provider in {"openai", "gemini"}
            else "gemini"
        )

    def _default_llm_model(self, provider: str) -> str:
        return (
            self.settings.gemini_model
            if provider == "gemini"
            else self.settings.openai_model
        )

    @staticmethod
    def _model_matches_provider(provider: str, model: str) -> bool:
        normalized = model.strip().lower()
        if provider == "gemini":
            return normalized.startswith("gemini-")
        if provider == "openai":
            return normalized.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-"))
        return False

    def to_provider_response(self, cfg: ProviderConfig) -> ProviderConfigResponse:
        """Convert ProviderConfig ORM to safe response without secret keys."""
        return ProviderConfigResponse(
            llm_provider=cfg.llm_provider,
            llm_model=cfg.llm_model,
            embedding_provider=cfg.embedding_provider,
            embedding_model=cfg.embedding_model,
            chunk_size_tokens=cfg.chunk_size_tokens,
            chunk_overlap_tokens=cfg.chunk_overlap_tokens,
            top_k=cfg.top_k,
            openai_configured=self.settings.openai_key_configured,
            gemini_configured=self.settings.gemini_key_configured,
        )

    def update_provider_config(
        self,
        *,
        user_id: uuid.UUID,
        payload: ProviderConfigUpdate,
    ) -> ProviderConfigResponse:
        """Update and validate user's provider and RAG pipeline configuration."""
        cfg = self.get_or_create_provider_config(user_id)

        next_chunk_size = (
            payload.chunk_size_tokens
            if payload.chunk_size_tokens is not None
            else cfg.chunk_size_tokens
        )
        next_overlap = (
            payload.chunk_overlap_tokens
            if payload.chunk_overlap_tokens is not None
            else cfg.chunk_overlap_tokens
        )
        next_llm_provider = payload.llm_provider or cfg.llm_provider
        next_llm_model = (
            payload.llm_model.strip()
            if payload.llm_model is not None
            else cfg.llm_model
        )
        if (
            payload.llm_provider is not None
            and payload.llm_model is None
            and not self._model_matches_provider(next_llm_provider, next_llm_model)
        ):
            next_llm_model = self._default_llm_model(next_llm_provider)
        if next_overlap >= next_chunk_size:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="chunk_overlap_tokens must be less than chunk_size_tokens.",
            )
        if not self._model_matches_provider(next_llm_provider, next_llm_model):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"LLM model does not match provider '{next_llm_provider}'.",
            )

        cfg.llm_provider = next_llm_provider
        cfg.llm_model = next_llm_model
        if payload.embedding_provider is not None:
            cfg.embedding_provider = payload.embedding_provider
        if payload.embedding_model is not None:
            cfg.embedding_model = payload.embedding_model.strip()
        cfg.chunk_size_tokens = next_chunk_size
        cfg.chunk_overlap_tokens = next_overlap
        if payload.top_k is not None:
            cfg.top_k = payload.top_k

        self.db.add(cfg)
        self.db.commit()
        self.db.refresh(cfg)
        return self.to_provider_response(cfg)

    def get_dashboard_summary(self, user_id: uuid.UUID) -> DashboardSummaryResponse:
        """Aggregate real database counts and recent activity for the user."""
        status_rows = self.db.execute(
            select(Document.status, func.count(Document.id))
            .where(Document.user_id == user_id)
            .group_by(Document.status)
        ).all()
        counts_map: dict[str, int] = {str(s): int(c) for s, c in status_rows}
        doc_counts = DocumentStatusCounts(
            total=sum(counts_map.values()),
            uploaded=counts_map.get(DocumentStatus.UPLOADED.value, 0),
            processing=counts_map.get(DocumentStatus.PROCESSING.value, 0),
            indexed=counts_map.get(DocumentStatus.INDEXED.value, 0),
            failed=counts_map.get(DocumentStatus.FAILED.value, 0),
        )

        total_kbs = int(
            self.db.scalar(
                select(func.count(KnowledgeBase.id)).where(
                    KnowledgeBase.user_id == user_id
                )
            )
            or 0
        )
        total_conversations = int(
            self.db.scalar(
                select(func.count(Conversation.id)).where(
                    Conversation.user_id == user_id
                )
            )
            or 0
        )
        total_chunks = int(
            self.db.scalar(
                select(func.count(DocumentChunk.id)).where(
                    DocumentChunk.user_id == user_id
                )
            )
            or 0
        )

        recent_docs = list(
            self.db.scalars(
                select(Document)
                .where(Document.user_id == user_id)
                .order_by(Document.updated_at.desc())
                .limit(5)
            ).all()
        )

        recent_conv_rows = self.db.execute(
            select(Conversation, func.count(ChatMessage.id))
            .outerjoin(
                ChatMessage,
                (ChatMessage.conversation_id == Conversation.id)
                & (ChatMessage.user_id == user_id),
            )
            .where(Conversation.user_id == user_id)
            .group_by(Conversation.id)
            .order_by(Conversation.updated_at.desc())
            .limit(5)
        ).all()

        recent_convs = [
            RecentConversationSummary(
                id=conv.id,
                title=conv.title,
                knowledge_base_id=conv.knowledge_base_id,
                message_count=int(msg_count),
                updated_at=conv.updated_at,
            )
            for conv, msg_count in recent_conv_rows
        ]

        cfg = self.get_or_create_provider_config(user_id)

        return DashboardSummaryResponse(
            documents=doc_counts,
            total_knowledge_bases=total_kbs,
            total_conversations=total_conversations,
            total_chunks=total_chunks,
            recent_documents=[
                RecentDocumentSummary.model_validate(doc) for doc in recent_docs
            ],
            recent_conversations=recent_convs,
            provider_config=self.to_provider_response(cfg),
        )
