"""Semantic and hybrid retrieval service enforcing user and knowledge-base isolation."""

import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.repositories.document_repository import DocumentRepository, RetrievalFilters
from app.services.embedding_service import EmbeddingService


@dataclass(frozen=True)
class RetrievedChunk:
    """Retrieved document chunk with verified source metadata and relevance score."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    filename: str
    chunk_index: int
    page_number: int | None
    section_title: str | None
    content: str
    similarity_score: float


class RetrievalService:
    """Retrieves relevant chunks scoped strictly to user and knowledge base."""

    def __init__(
        self,
        db: Session,
        embedding_service: EmbeddingService,
    ) -> None:
        self.db = db
        self.doc_repo = DocumentRepository(db)
        self.embedding_service = embedding_service
        self.settings = get_settings()

    def retrieve(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        query: str,
        top_k: int | None = None,
        similarity_threshold: float | None = None,
        filters: RetrievalFilters | None = None,
        retrieval_mode: str | None = None,
        use_reranking: bool | None = None,
    ) -> list[RetrievedChunk]:
        """Retrieve top-k deduplicated chunks using vector or hybrid+rerank pipeline."""
        effective_top_k = top_k or self.settings.retrieval_top_k
        effective_threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else self.settings.retrieval_similarity_threshold
        )
        effective_mode = (
            retrieval_mode
            or ("hybrid" if self.settings.enable_hybrid_search else "vector")
        ).lower()
        effective_rerank = (
            use_reranking
            if use_reranking is not None
            else self.settings.enable_reranking
        )

        candidate_limit = max(effective_top_k * 3, 10)
        query_embedding = self.embedding_service.embed_query(query)
        vector_hits = self.doc_repo.search_similar_chunks(
            user_id=user_id,
            knowledge_base_id=knowledge_base_id,
            query_embedding=query_embedding,
            top_k=candidate_limit,
            similarity_threshold=effective_threshold,
            filters=filters,
        )

        if effective_mode == "hybrid":
            keyword_hits = self.doc_repo.search_keyword_chunks(
                user_id=user_id,
                knowledge_base_id=knowledge_base_id,
                query=query,
                top_k=candidate_limit,
                filters=filters,
            )
            candidates = self._fuse_rrf(
                vector_hits=vector_hits,
                keyword_hits=keyword_hits,
                rrf_k=self.settings.rrf_k,
            )
        else:
            candidates = [
                RetrievedChunk(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    knowledge_base_id=chunk.knowledge_base_id,
                    filename=filename,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    content=chunk.content,
                    similarity_score=round(score, 4),
                )
                for chunk, filename, score in vector_hits
            ]

        if effective_rerank and candidates:
            from app.services.reranker import rerank_retrieved_chunks

            candidates = rerank_retrieved_chunks(query=query, chunks=candidates)

        return self._deduplicate_chunks(candidates, limit=effective_top_k)

    def _fuse_rrf(
        self,
        *,
        vector_hits: list[tuple[object, str, float]],
        keyword_hits: list[tuple[object, str, float]],
        rrf_k: int,
    ) -> list[RetrievedChunk]:
        """Fuse vector and keyword rankings via Reciprocal Rank Fusion (RRF)."""
        rrf_scores: dict[uuid.UUID, float] = {}
        chunk_records: dict[uuid.UUID, tuple[object, str]] = {}

        for rank, (chunk, filename, _score) in enumerate(vector_hits, start=1):
            cid = chunk.id  # type: ignore[attr-defined]
            chunk_records[cid] = (chunk, filename)
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))

        for rank, (chunk, filename, _score) in enumerate(keyword_hits, start=1):
            cid = chunk.id  # type: ignore[attr-defined]
            chunk_records[cid] = (chunk, filename)
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (rrf_k + rank))

        if not rrf_scores:
            return []

        # Normalize RRF score to [0, 1] relative to max possible two-list top rank
        max_possible = 2.0 / (rrf_k + 1)
        ordered = sorted(rrf_scores.items(), key=lambda item: item[1], reverse=True)
        fused: list[RetrievedChunk] = []
        for cid, raw_rrf in ordered:
            chunk, filename = chunk_records[cid]
            normalized_score = min(1.0, raw_rrf / max_possible)
            fused.append(
                RetrievedChunk(
                    chunk_id=chunk.id,  # type: ignore[attr-defined]
                    document_id=chunk.document_id,  # type: ignore[attr-defined]
                    knowledge_base_id=chunk.knowledge_base_id,  # type: ignore[attr-defined]
                    filename=filename,
                    chunk_index=chunk.chunk_index,  # type: ignore[attr-defined]
                    page_number=chunk.page_number,  # type: ignore[attr-defined]
                    section_title=chunk.section_title,  # type: ignore[attr-defined]
                    content=chunk.content,  # type: ignore[attr-defined]
                    similarity_score=round(normalized_score, 4),
                )
            )
        return fused

    def _deduplicate_chunks(
        self,
        candidates: list[RetrievedChunk],
        *,
        limit: int,
    ) -> list[RetrievedChunk]:
        """Deduplicate identical/near-identical chunk contents while keeping rank order."""
        seen_contents: set[str] = set()
        results: list[RetrievedChunk] = []
        for chunk in candidates:
            fingerprint = " ".join(chunk.content.split()).lower()
            if fingerprint in seen_contents:
                continue
            seen_contents.add(fingerprint)
            results.append(chunk)
            if len(results) >= limit:
                break
        return results
