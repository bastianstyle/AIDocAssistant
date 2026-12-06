"""Lightweight deterministic reranker combining RRF/vector scores with lexical coverage."""

import re
from dataclasses import replace

from app.services.retrieval_service import RetrievedChunk

_TOKEN_RE = re.compile(r"[a-z0-9_-]+", re.IGNORECASE)


def _extract_terms(text: str) -> set[str]:
    return {tok.lower() for tok in _TOKEN_RE.findall(text) if len(tok) > 1}


def rerank_retrieved_chunks(
    *,
    query: str,
    chunks: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """Rerank candidate chunks using query-term coverage, exact phrase, and base score."""
    if len(chunks) <= 1:
        return chunks

    query_lower = " ".join(query.lower().split())
    query_terms = _extract_terms(query)
    if not query_terms:
        return chunks

    rescored: list[tuple[float, RetrievedChunk]] = []
    for chunk in chunks:
        content_lower = " ".join(chunk.content.lower().split())
        doc_terms = _extract_terms(
            f"{chunk.filename} {chunk.section_title or ''} {chunk.content}"
        )

        overlap = len(query_terms & doc_terms) / len(query_terms)
        phrase_bonus = 0.25 if len(query_lower) >= 6 and query_lower in content_lower else 0.0
        section_bonus = (
            0.1
            if chunk.section_title
            and (_extract_terms(chunk.section_title) & query_terms)
            else 0.0
        )

        # Blend normalized base similarity/RRF score with lexical evidence
        combined = (0.55 * chunk.similarity_score) + (0.45 * overlap) + phrase_bonus + section_bonus
        updated = replace(chunk, similarity_score=round(min(1.0, combined), 4))
        rescored.append((combined, updated))

    rescored.sort(key=lambda pair: pair[0], reverse=True)
    return [item[1] for item in rescored]
