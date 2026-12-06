"""Pydantic schemas for user-isolated knowledge bases, documents, and conversations."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeBaseCreate(BaseModel):
    """Payload to create a knowledge base."""

    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)


class KnowledgeBaseUpdate(BaseModel):
    """Payload to rename or update a knowledge base."""

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)


class KnowledgeBaseAttachDocumentRequest(BaseModel):
    """Payload to assign an existing owned document to a knowledge base."""

    document_id: uuid.UUID


class KnowledgeBaseResponse(BaseModel):
    """Response representation of a knowledge base."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    description: str | None
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class DocumentResponse(BaseModel):
    """Response representation of an uploaded document."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    filename: str
    mime_type: str
    file_size_bytes: int
    status: str
    error_message: str | None
    page_count: int | None
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class KnowledgeBaseDetailResponse(BaseModel):
    """Detailed view of a knowledge base including its documents."""

    knowledge_base: KnowledgeBaseResponse
    documents: list[DocumentResponse]


class DocumentPageResponse(BaseModel):
    """Response representation of an extracted document page/segment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    page_index: int
    page_number: int | None
    section_title: str | None
    content: str
    char_count: int


class DocumentContentResponse(BaseModel):
    """Document metadata paired with extracted pages for inspection."""

    document: DocumentResponse
    pages: list[DocumentPageResponse]


class DocumentChunkResponse(BaseModel):
    """Response representation of a stored document chunk."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    chunk_index: int
    page_number: int | None
    section_title: str | None
    content: str
    token_count: int | None
    embedding_model: str | None
    created_at: datetime


class ChatMessageResponse(BaseModel):
    """Response representation of a chat message."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    citations_json: list[dict[str, Any]] | None
    model_name: str | None
    created_at: datetime


class ConversationResponse(BaseModel):
    """Response representation of a conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    knowledge_base_id: uuid.UUID | None
    title: str
    created_at: datetime
    updated_at: datetime
