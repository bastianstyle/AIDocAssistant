"""Pydantic schemas for real database-backed dashboard analytics and settings."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DocumentStatusCounts(BaseModel):
    """Real per-status document counts for the authenticated user."""

    total: int
    uploaded: int
    processing: int
    indexed: int
    failed: int


class RecentDocumentSummary(BaseModel):
    """Recent document activity item."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    status: str
    knowledge_base_id: uuid.UUID
    page_count: int | None
    chunk_count: int
    updated_at: datetime


class RecentConversationSummary(BaseModel):
    """Recent conversation activity item."""

    id: uuid.UUID
    title: str
    knowledge_base_id: uuid.UUID | None
    message_count: int
    updated_at: datetime


class ProviderConfigResponse(BaseModel):
    """User's model and RAG pipeline configuration (secrets never included)."""

    llm_provider: Literal["openai", "gemini"]
    llm_model: str
    embedding_provider: str
    embedding_model: str
    chunk_size_tokens: int
    chunk_overlap_tokens: int
    top_k: int
    openai_configured: bool
    gemini_configured: bool


class ProviderConfigUpdate(BaseModel):
    """Validated payload to update user model and RAG settings."""

    llm_provider: Literal["openai", "gemini"] | None = None
    llm_model: str | None = Field(default=None, min_length=1, max_length=150)
    embedding_provider: Literal["sentence-transformers", "openai"] | None = None
    embedding_model: str | None = Field(default=None, min_length=1, max_length=150)
    chunk_size_tokens: int | None = Field(default=None, ge=100, le=4000)
    chunk_overlap_tokens: int | None = Field(default=None, ge=0, le=1000)
    top_k: int | None = Field(default=None, ge=1, le=20)

    @model_validator(mode="after")
    def validate_chunk_overlap(self) -> "ProviderConfigUpdate":
        if (
            self.chunk_size_tokens is not None
            and self.chunk_overlap_tokens is not None
            and self.chunk_overlap_tokens >= self.chunk_size_tokens
        ):
            raise ValueError("chunk_overlap_tokens must be less than chunk_size_tokens.")
        return self


class DashboardSummaryResponse(BaseModel):
    """Complete real database-backed summary for the Dashboard page."""

    documents: DocumentStatusCounts
    total_knowledge_bases: int
    total_conversations: int
    total_chunks: int
    recent_documents: list[RecentDocumentSummary]
    recent_conversations: list[RecentConversationSummary]
    provider_config: ProviderConfigResponse
