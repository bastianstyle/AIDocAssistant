"""Database operations for user-owned Document, DocumentPage, and DocumentChunk records."""

import math
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk, DocumentPage, DocumentStatus
from app.services.chunking_service import TextChunk


@dataclass(frozen=True)
class RetrievalFilters:
    """Optional metadata filters scoped within an authorized user & knowledge base."""

    document_ids: list[uuid.UUID] | None = None
    filename_contains: str | None = None
    page_number: int | None = None


_WORD_RE = re.compile(r"[a-z0-9_-]+", re.IGNORECASE)


def _tokenize_keywords(text: str) -> list[str]:
    return [tok.lower() for tok in _WORD_RE.findall(text) if len(tok) > 1]


def _keyword_score(query_tokens: list[str], text: str, filename: str) -> float:
    """Compute lightweight BM25-inspired lexical match score."""
    if not query_tokens:
        return 0.0
    doc_tokens = _tokenize_keywords(f"{filename} {text}")
    if not doc_tokens:
        return 0.0
    freq: dict[str, int] = {}
    for tok in doc_tokens:
        freq[tok] = freq.get(tok, 0) + 1
    doc_len = len(doc_tokens)
    score = 0.0
    for q in set(query_tokens):
        tf = freq.get(q, 0)
        if tf > 0:
            # Saturated TF normalized by document length
            score += (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * (doc_len / 120.0)))
        else:
            # Partial substring match for compound codes/identifiers
            for d_tok in freq:
                if q in d_tok or d_tok in q:
                    score += 0.4
                    break
    return score


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length float vectors."""
    if len(vec_a) != len(vec_b) or not vec_a:
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class DocumentRepository:
    """Repository enforcing user ownership on documents, pages, and chunks."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_user(
        self,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID | None = None,
    ) -> list[Document]:
        """List documents belonging to a user, optionally filtered by knowledge base."""
        stmt = select(Document).where(Document.user_id == user_id)
        if knowledge_base_id is not None:
            stmt = stmt.where(Document.knowledge_base_id == knowledge_base_id)
        stmt = stmt.order_by(Document.created_at.desc())
        return list(self.db.scalars(stmt).all())

    def get_by_id_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Document | None:
        """Fetch a document only if owned by the specified user."""
        stmt = select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
        return self.db.scalar(stmt)

    def create(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        filename: str,
        storage_path: str,
        mime_type: str,
        file_size_bytes: int,
        status: str,
    ) -> Document:
        """Persist a newly uploaded Document record."""
        doc = Document(
            id=document_id,
            user_id=user_id,
            knowledge_base_id=knowledge_base_id,
            filename=filename,
            storage_path=storage_path,
            mime_type=mime_type,
            file_size_bytes=file_size_bytes,
            status=status,
            chunk_count=0,
        )
        self.db.add(doc)
        self.db.commit()
        self.db.refresh(doc)
        return doc

    def update_state(
        self,
        document: Document,
        *,
        status: str,
        error_message: str | None = None,
        page_count: int | None = None,
        chunk_count: int | None = None,
    ) -> Document:
        """Update document processing status and metadata."""
        document.status = status
        document.error_message = error_message
        if page_count is not None or status == DocumentStatus.FAILED.value:
            document.page_count = page_count
        if chunk_count is not None:
            document.chunk_count = chunk_count
        self.db.add(document)
        self.db.commit()
        self.db.refresh(document)
        return document

    def replace_pages(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        pages: list[dict[str, object]],
    ) -> list[DocumentPage]:
        """Replace extracted page rows atomically for a document."""
        self.db.execute(
            delete(DocumentPage).where(
                DocumentPage.document_id == document_id,
                DocumentPage.user_id == user_id,
            )
        )
        records: list[DocumentPage] = []
        for item in pages:
            page = DocumentPage(
                document_id=document_id,
                user_id=user_id,
                page_index=int(item["page_index"]),  # type: ignore[arg-type]
                page_number=item["page_number"],  # type: ignore[arg-type]
                section_title=item["section_title"],  # type: ignore[arg-type]
                content=str(item["content"]),
                char_count=len(str(item["content"])),
            )
            self.db.add(page)
            records.append(page)
        self.db.commit()
        return records

    def replace_chunks(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        chunks: list[TextChunk],
        embeddings: list[list[float]],
        embedding_model: str,
    ) -> list[DocumentChunk]:
        """Replace vectorized chunk rows atomically for a document."""
        if len(chunks) != len(embeddings):
            raise ValueError("Chunks count must match embeddings count.")

        self.db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.user_id == user_id,
            )
        )
        records: list[DocumentChunk] = []
        for chunk, vector in zip(chunks, embeddings, strict=True):
            row = DocumentChunk(
                document_id=chunk.document_id,
                user_id=chunk.user_id,
                knowledge_base_id=chunk.knowledge_base_id,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                content=chunk.content,
                token_count=chunk.token_count,
                embedding_model=embedding_model,
                embedding=vector,
            )
            self.db.add(row)
            records.append(row)
        self.db.commit()
        return records

    def list_pages_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[DocumentPage]:
        """List extracted pages for a document only if owned by the specified user."""
        stmt = (
            select(DocumentPage)
            .where(
                DocumentPage.document_id == document_id,
                DocumentPage.user_id == user_id,
            )
            .order_by(DocumentPage.page_index.asc())
        )
        return list(self.db.scalars(stmt).all())

    def list_chunks_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[DocumentChunk]:
        """List chunks for a document only if owned by the specified user."""
        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.user_id == user_id,
            )
            .order_by(DocumentChunk.chunk_index.asc())
        )
        return list(self.db.scalars(stmt).all())

    def _apply_retrieval_filters(
        self,
        stmt: object,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        filters: RetrievalFilters | None,
    ) -> object:
        """Apply mandatory user/KB isolation plus optional metadata filters."""
        stmt = stmt.where(  # type: ignore[attr-defined]
            DocumentChunk.user_id == user_id,
            DocumentChunk.knowledge_base_id == knowledge_base_id,
            Document.user_id == user_id,
            Document.status == DocumentStatus.INDEXED.value,
        )
        if filters is None:
            return stmt
        if filters.document_ids:
            stmt = stmt.where(  # type: ignore[attr-defined]
                DocumentChunk.document_id.in_(filters.document_ids)
            )
        if filters.filename_contains:
            stmt = stmt.where(  # type: ignore[attr-defined]
                Document.filename.ilike(f"%{filters.filename_contains.strip()}%")
            )
        if filters.page_number is not None:
            stmt = stmt.where(  # type: ignore[attr-defined]
                DocumentChunk.page_number == filters.page_number
            )
        return stmt

    def search_similar_chunks(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        query_embedding: list[float],
        top_k: int,
        similarity_threshold: float = 0.0,
        filters: RetrievalFilters | None = None,
    ) -> list[tuple[DocumentChunk, str, float]]:
        """Retrieve top-k chunks by cosine similarity scoped to user and knowledge base."""
        dialect_name = self.db.get_bind().dialect.name

        if dialect_name == "postgresql":
            distance_expr = DocumentChunk.embedding.cosine_distance(query_embedding)
            similarity_expr = (1 - distance_expr).label("similarity")
            stmt = select(DocumentChunk, Document.filename, similarity_expr).join(
                Document, DocumentChunk.document_id == Document.id
            )
            stmt = self._apply_retrieval_filters(  # type: ignore[assignment]
                stmt,
                user_id=user_id,
                knowledge_base_id=knowledge_base_id,
                filters=filters,
            )
            stmt = (
                stmt.where(DocumentChunk.embedding.is_not(None))
                .order_by(distance_expr.asc())
                .limit(top_k)
            )
            rows = self.db.execute(stmt).all()
            return [
                (chunk, str(filename), float(score))
                for chunk, filename, score in rows
                if float(score) >= similarity_threshold
            ]

        # SQLite fallback used in automated tests without a live pgvector server
        stmt = select(DocumentChunk, Document.filename).join(
            Document, DocumentChunk.document_id == Document.id
        )
        stmt = self._apply_retrieval_filters(  # type: ignore[assignment]
            stmt,
            user_id=user_id,
            knowledge_base_id=knowledge_base_id,
            filters=filters,
        )
        stmt = stmt.where(DocumentChunk.embedding.is_not(None))
        candidates = self.db.execute(stmt).all()
        scored: list[tuple[DocumentChunk, str, float]] = []
        for chunk, filename in candidates:
            if chunk.embedding is None:
                continue
            score = _cosine_similarity(query_embedding, chunk.embedding)
            if score >= similarity_threshold:
                scored.append((chunk, str(filename), score))
        scored.sort(key=lambda item: item[2], reverse=True)
        return scored[:top_k]

    def search_keyword_chunks(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        query: str,
        top_k: int,
        filters: RetrievalFilters | None = None,
    ) -> list[tuple[DocumentChunk, str, float]]:
        """Retrieve top-k chunks by lexical/keyword relevance scoped to user and KB."""
        query_tokens = _tokenize_keywords(query)
        if not query_tokens:
            return []

        dialect_name = self.db.get_bind().dialect.name
        if dialect_name == "postgresql":
            ts_vector = func.to_tsvector("simple", DocumentChunk.content)
            ts_query = func.plainto_tsquery("simple", query)
            rank_expr = func.ts_rank_cd(ts_vector, ts_query).label("kw_rank")
            stmt = select(DocumentChunk, Document.filename, rank_expr).join(
                Document, DocumentChunk.document_id == Document.id
            )
            stmt = self._apply_retrieval_filters(  # type: ignore[assignment]
                stmt,
                user_id=user_id,
                knowledge_base_id=knowledge_base_id,
                filters=filters,
            )
            stmt = (
                stmt.where(ts_vector.op("@@")(ts_query))
                .order_by(rank_expr.desc())
                .limit(top_k)
            )
            rows = self.db.execute(stmt).all()
            return [(chunk, str(filename), float(score)) for chunk, filename, score in rows]

        # SQLite / portable lexical fallback
        stmt = select(DocumentChunk, Document.filename).join(
            Document, DocumentChunk.document_id == Document.id
        )
        stmt = self._apply_retrieval_filters(  # type: ignore[assignment]
            stmt,
            user_id=user_id,
            knowledge_base_id=knowledge_base_id,
            filters=filters,
        )
        candidates = self.db.execute(stmt).all()
        scored: list[tuple[DocumentChunk, str, float]] = []
        for chunk, filename in candidates:
            score = _keyword_score(query_tokens, chunk.content, str(filename))
            if score > 0.0:
                scored.append((chunk, str(filename), score))
        scored.sort(key=lambda item: item[2], reverse=True)
        return scored[:top_k]

    def delete_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Document | None:
        """Delete a document owned by the specified user and return it."""
        doc = self.get_by_id_for_user(document_id, user_id)
        if doc is None:
            return None
        self.db.delete(doc)
        self.db.commit()
        return doc

    def move_to_knowledge_base(
        self,
        *,
        document: Document,
        user_id: uuid.UUID,
        target_knowledge_base_id: uuid.UUID,
    ) -> Document:
        """Move an owned document and all its chunks into a target knowledge base."""
        document.knowledge_base_id = target_knowledge_base_id
        self.db.add(document)
        self.db.execute(
            update(DocumentChunk)
            .where(
                DocumentChunk.document_id == document.id,
                DocumentChunk.user_id == user_id,
            )
            .values(knowledge_base_id=target_knowledge_base_id)
        )
        self.db.commit()
        self.db.refresh(document)
        return document
