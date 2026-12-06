"""Pydantic schemas for grounded RAG chat requests and cited responses."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field


class RetrievalFiltersSchema(BaseModel):
    """Optional metadata filters scoped within the selected knowledge base."""

    document_ids: list[uuid.UUID] | None = None
    filename_contains: str | None = Field(default=None, max_length=255)
    page_number: int | None = Field(default=None, ge=1)


class ChatRequest(BaseModel):
    """Payload to ask a question against an authorized knowledge base."""

    knowledge_base_id: uuid.UUID
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)
    retrieval_mode: Literal["hybrid", "vector"] | None = None
    filters: RetrievalFiltersSchema | None = None


class CitationResponse(BaseModel):
    """Traceable citation linked to a stored chunk and source document."""

    source_id: str
    document_id: str
    filename: str
    page_number: int | None
    chunk_id: str
    chunk_index: int
    section_title: str | None
    excerpt: str
    similarity_score: float


class ChatResponse(BaseModel):
    """Grounded RAG answer with verified citations and conversation metadata."""

    conversation_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    citations: list[CitationResponse]
    model_name: str
    insufficient_evidence: bool
    retrieval_mode: str = "hybrid"
    rewritten_query: str | None = None
