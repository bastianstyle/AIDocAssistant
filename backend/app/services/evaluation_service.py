"""RAG evaluation service measuring retrieval, grounding, citations, and latency."""

import re
import time
import uuid
from dataclasses import asdict, dataclass

from sqlalchemy.orm import Session

from app.repositories.document_repository import DocumentRepository
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMProvider
from app.services.rag_service import CitationRecord, RAGService
from app.services.retrieval_service import RetrievalService, RetrievedChunk

_TOKEN_RE = re.compile(r"[a-z0-9_-]+", re.IGNORECASE)
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "with",
    "dan",
    "di",
    "ke",
    "dari",
    "yang",
    "untuk",
    "pada",
    "adalah",
    "dengan",
    "atau",
    "per",
}


def _content_tokens(text: str) -> set[str]:
    cleaned = re.sub(r"\[S\d+\]", " ", text)
    return {
        tok.lower()
        for tok in _TOKEN_RE.findall(cleaned)
        if len(tok) > 1 and tok.lower() not in _STOPWORDS
    }


@dataclass(frozen=True)
class ExpectedSource:
    """Supporting source reference expected for an evaluation query."""

    filename: str
    key_terms: list[str]


@dataclass(frozen=True)
class EvaluationCase:
    """Single reproducible RAG evaluation case."""

    id: str
    language: str
    question: str
    expected_answer: str
    expected_sources: list[ExpectedSource]
    expect_insufficient_evidence: bool = False


@dataclass(frozen=True)
class CaseEvaluationResult:
    """Measured metrics for one evaluation case."""

    case_id: str
    language: str
    context_precision: float
    context_recall: float
    faithfulness: float
    answer_relevancy: float
    citation_correctness: float
    retrieval_latency_ms: float
    end_to_end_latency_ms: float
    insufficient_evidence: bool
    retrieved_filenames: list[str]
    cited_filenames: list[str]


@dataclass(frozen=True)
class VariantEvaluationSummary:
    """Aggregated evaluation report for a RAG configuration variant."""

    variant_name: str
    retrieval_mode: str
    use_reranking: bool
    similarity_threshold: float
    total_cases: int
    avg_context_precision: float
    avg_context_recall: float
    avg_faithfulness: float
    avg_answer_relevancy: float
    avg_citation_correctness: float
    avg_retrieval_latency_ms: float
    avg_end_to_end_latency_ms: float
    cases: list[CaseEvaluationResult]

    def to_dict(self) -> dict[str, object]:
        """Serialize summary to JSON-compatible dictionary."""
        return asdict(self)


def compute_context_precision(
    *,
    retrieved: list[RetrievedChunk],
    expected_sources: list[ExpectedSource],
    expect_insufficient_evidence: bool,
) -> float:
    """Measure fraction of retrieved chunks matching expected sources/evidence."""
    if expect_insufficient_evidence:
        return 1.0 if len(retrieved) == 0 else 0.0
    if not retrieved:
        return 0.0

    expected_by_file = {s.filename: s.key_terms for s in expected_sources}
    relevant = 0
    for chunk in retrieved:
        if chunk.filename not in expected_by_file:
            continue
        terms = expected_by_file[chunk.filename]
        lowered = chunk.content.lower()
        if not terms or any(term.lower() in lowered for term in terms):
            relevant += 1
    return round(relevant / len(retrieved), 4)


def compute_context_recall(
    *,
    retrieved: list[RetrievedChunk],
    expected_sources: list[ExpectedSource],
    expect_insufficient_evidence: bool,
) -> float:
    """Measure coverage of expected key evidence terms across retrieved chunks."""
    if expect_insufficient_evidence:
        return 1.0 if len(retrieved) == 0 else 0.0
    if not expected_sources:
        return 1.0

    combined_text = "\n".join(c.content.lower() for c in retrieved)
    retrieved_files = {c.filename for c in retrieved}
    total_items = 0
    covered_items = 0
    for src in expected_sources:
        if src.key_terms:
            for term in src.key_terms:
                total_items += 1
                if src.filename in retrieved_files and term.lower() in combined_text:
                    covered_items += 1
        else:
            total_items += 1
            if src.filename in retrieved_files:
                covered_items += 1
    return round(covered_items / total_items, 4) if total_items else 1.0


def compute_citation_correctness(
    *,
    citations: list[CitationRecord],
    valid_chunk_ids: set[str],
    expected_sources: list[ExpectedSource],
    expect_insufficient_evidence: bool,
    insufficient_evidence: bool,
) -> float:
    """Verify citations map to real stored chunks and match expected sources."""
    if expect_insufficient_evidence:
        return 1.0 if (insufficient_evidence and len(citations) == 0) else 0.0
    if insufficient_evidence or not citations:
        return 0.0

    expected_files = {s.filename for s in expected_sources}
    correct = sum(
        1
        for c in citations
        if c.chunk_id in valid_chunk_ids and c.filename in expected_files
    )
    return round(correct / len(citations), 4)


def compute_faithfulness(
    *,
    answer: str,
    retrieved: list[RetrievedChunk],
    expect_insufficient_evidence: bool,
    insufficient_evidence: bool,
) -> float:
    """Measure proportion of answer content tokens grounded in retrieved context."""
    if expect_insufficient_evidence:
        return 1.0 if insufficient_evidence else 0.0
    if insufficient_evidence or not retrieved:
        return 0.0

    answer_tokens = _content_tokens(answer)
    if not answer_tokens:
        return 0.0
    context_tokens = _content_tokens(
        " ".join(f"{c.filename} {c.content}" for c in retrieved)
    )
    grounded = len(answer_tokens & context_tokens)
    return round(grounded / len(answer_tokens), 4)


def compute_answer_relevancy(
    *,
    answer: str,
    expected_answer: str,
    expect_insufficient_evidence: bool,
    insufficient_evidence: bool,
) -> float:
    """Measure key-fact coverage between generated answer and reference answer."""
    if expect_insufficient_evidence:
        return 1.0 if insufficient_evidence else 0.0
    if insufficient_evidence:
        return 0.0

    expected_tokens = _content_tokens(expected_answer)
    if not expected_tokens:
        return 1.0
    answer_tokens = _content_tokens(answer)
    covered = len(expected_tokens & answer_tokens)
    return round(covered / len(expected_tokens), 4)


class RAGEvaluator:
    """Runs reproducible RAG evaluations across retrieval/ranking variants."""

    def __init__(
        self,
        db: Session,
        *,
        embedding_service: EmbeddingService,
        llm_provider: LLMProvider,
    ) -> None:
        self.db = db
        self.doc_repo = DocumentRepository(db)
        self.retrieval_service = RetrievalService(db, embedding_service)
        self.rag_service = RAGService(
            db,
            embedding_service=embedding_service,
            llm_provider=llm_provider,
        )

    def evaluate_variant(
        self,
        *,
        variant_name: str,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        cases: list[EvaluationCase],
        top_k: int = 3,
        retrieval_mode: str = "hybrid",
        use_reranking: bool = True,
        similarity_threshold: float = 0.0,
    ) -> VariantEvaluationSummary:
        """Evaluate all cases for a given retrieval configuration and aggregate metrics."""
        # Configure retrieval threshold on both evaluator's retriever and RAG's retriever
        self.retrieval_service.settings.retrieval_similarity_threshold = similarity_threshold
        self.rag_service.retrieval_service.settings.retrieval_similarity_threshold = (
            similarity_threshold
        )
        self.rag_service.retrieval_service.settings.enable_reranking = use_reranking

        results: list[CaseEvaluationResult] = []
        for case in cases:
            t_ret_start = time.perf_counter()
            retrieved = self.retrieval_service.retrieve(
                user_id=user_id,
                knowledge_base_id=knowledge_base_id,
                query=case.question,
                top_k=top_k,
                similarity_threshold=similarity_threshold,
                retrieval_mode=retrieval_mode,
                use_reranking=use_reranking,
            )
            retrieval_ms = round((time.perf_counter() - t_ret_start) * 1000, 2)

            t_e2e_start = time.perf_counter()
            rag_result = self.rag_service.answer_question(
                user_id=user_id,
                knowledge_base_id=knowledge_base_id,
                question=case.question,
                top_k=top_k,
                retrieval_mode=retrieval_mode,
            )
            e2e_ms = round((time.perf_counter() - t_e2e_start) * 1000, 2)

            valid_chunk_ids = {str(chunk.chunk_id) for chunk in retrieved}

            results.append(
                CaseEvaluationResult(
                    case_id=case.id,
                    language=case.language,
                    context_precision=compute_context_precision(
                        retrieved=retrieved,
                        expected_sources=case.expected_sources,
                        expect_insufficient_evidence=case.expect_insufficient_evidence,
                    ),
                    context_recall=compute_context_recall(
                        retrieved=retrieved,
                        expected_sources=case.expected_sources,
                        expect_insufficient_evidence=case.expect_insufficient_evidence,
                    ),
                    faithfulness=compute_faithfulness(
                        answer=rag_result.answer,
                        retrieved=retrieved,
                        expect_insufficient_evidence=case.expect_insufficient_evidence,
                        insufficient_evidence=rag_result.insufficient_evidence,
                    ),
                    answer_relevancy=compute_answer_relevancy(
                        answer=rag_result.answer,
                        expected_answer=case.expected_answer,
                        expect_insufficient_evidence=case.expect_insufficient_evidence,
                        insufficient_evidence=rag_result.insufficient_evidence,
                    ),
                    citation_correctness=compute_citation_correctness(
                        citations=rag_result.citations,
                        valid_chunk_ids=valid_chunk_ids,
                        expected_sources=case.expected_sources,
                        expect_insufficient_evidence=case.expect_insufficient_evidence,
                        insufficient_evidence=rag_result.insufficient_evidence,
                    ),
                    retrieval_latency_ms=retrieval_ms,
                    end_to_end_latency_ms=e2e_ms,
                    insufficient_evidence=rag_result.insufficient_evidence,
                    retrieved_filenames=[c.filename for c in retrieved],
                    cited_filenames=[c.filename for c in rag_result.citations],
                )
            )

        n = len(results) or 1
        return VariantEvaluationSummary(
            variant_name=variant_name,
            retrieval_mode=retrieval_mode,
            use_reranking=use_reranking,
            similarity_threshold=similarity_threshold,
            total_cases=len(results),
            avg_context_precision=round(
                sum(r.context_precision for r in results) / n, 4
            ),
            avg_context_recall=round(sum(r.context_recall for r in results) / n, 4),
            avg_faithfulness=round(sum(r.faithfulness for r in results) / n, 4),
            avg_answer_relevancy=round(
                sum(r.answer_relevancy for r in results) / n, 4
            ),
            avg_citation_correctness=round(
                sum(r.citation_correctness for r in results) / n, 4
            ),
            avg_retrieval_latency_ms=round(
                sum(r.retrieval_latency_ms for r in results) / n, 2
            ),
            avg_end_to_end_latency_ms=round(
                sum(r.end_to_end_latency_ms for r in results) / n, 2
            ),
            cases=results,
        )
