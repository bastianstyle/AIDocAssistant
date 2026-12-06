"""Configurable token-aware text chunking service preserving document metadata."""

import uuid
from dataclasses import dataclass

import tiktoken

from app.services.document_parser import normalize_extracted_text


@dataclass(frozen=True)
class ChunkInputSegment:
    """Source extracted segment passed into the chunker."""

    page_number: int | None
    section_title: str | None
    content: str


@dataclass(frozen=True)
class TextChunk:
    """Normalized chunk ready for embedding and vector storage."""

    document_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    user_id: uuid.UUID
    filename: str
    chunk_index: int
    page_number: int | None
    section_title: str | None
    content: str
    token_count: int


class ChunkingService:
    """Splits extracted document segments into overlapping token-bounded chunks."""

    def __init__(
        self,
        *,
        chunk_size_tokens: int = 800,
        chunk_overlap_tokens: int = 150,
        encoding_name: str = "cl100k_base",
    ) -> None:
        if chunk_size_tokens <= 0:
            raise ValueError("chunk_size_tokens must be greater than 0.")
        if chunk_overlap_tokens < 0 or chunk_overlap_tokens >= chunk_size_tokens:
            raise ValueError(
                "chunk_overlap_tokens must be >= 0 and < chunk_size_tokens."
            )
        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens
        self._encoding = tiktoken.get_encoding(encoding_name)

    def count_tokens(self, text: str) -> int:
        """Count tokens using the configured tiktoken encoding."""
        return len(self._encoding.encode(text))

    def chunk_segments(
        self,
        *,
        document_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        user_id: uuid.UUID,
        filename: str,
        segments: list[ChunkInputSegment],
    ) -> list[TextChunk]:
        """Split extracted segments into non-empty chunks preserving page metadata."""
        chunks: list[TextChunk] = []
        chunk_index = 0
        step = self.chunk_size_tokens - self.chunk_overlap_tokens

        for segment in segments:
            normalized = normalize_extracted_text(segment.content)
            if not normalized:
                continue

            tokens = self._encoding.encode(normalized)
            if not tokens:
                continue

            if len(tokens) <= self.chunk_size_tokens:
                chunks.append(
                    TextChunk(
                        document_id=document_id,
                        knowledge_base_id=knowledge_base_id,
                        user_id=user_id,
                        filename=filename,
                        chunk_index=chunk_index,
                        page_number=segment.page_number,
                        section_title=segment.section_title,
                        content=normalized,
                        token_count=len(tokens),
                    )
                )
                chunk_index += 1
                continue

            start = 0
            while start < len(tokens):
                end = min(start + self.chunk_size_tokens, len(tokens))
                window_tokens = tokens[start:end]
                chunk_text = self._encoding.decode(window_tokens).strip()
                if chunk_text:
                    chunks.append(
                        TextChunk(
                            document_id=document_id,
                            knowledge_base_id=knowledge_base_id,
                            user_id=user_id,
                            filename=filename,
                            chunk_index=chunk_index,
                            page_number=segment.page_number,
                            section_title=segment.section_title,
                            content=chunk_text,
                            token_count=len(window_tokens),
                        )
                    )
                    chunk_index += 1

                if end >= len(tokens):
                    break
                start += step

        return chunks
