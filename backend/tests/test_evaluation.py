"""Tests for Phase 9 RAG evaluation metrics and reproducible evaluator."""

import uuid

from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.services.embedding_service import EmbeddingService
from app.services.evaluation_service import (
    EvaluationCase,
    ExpectedSource,
    RAGEvaluator,
    compute_answer_relevancy,
    compute_citation_correctness,
    compute_context_precision,
    compute_context_recall,
    compute_faithfulness,
)
from app.services.rag_service import CitationRecord
from app.services.retrieval_service import RetrievedChunk
from sqlalchemy.orm import Session

from tests.conftest import DeterministicTestEmbeddingProvider, FakeGroundedLLMProvider


def test_metric_functions_compute_expected_scores() -> None:
    """Precision, recall, faithfulness, relevancy, and citation checks behave accurately."""
    chunk_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    kb_id = uuid.uuid4()

    retrieved = [
        RetrievedChunk(
            chunk_id=chunk_id,
            document_id=doc_id,
            knowledge_base_id=kb_id,
            filename="policy.md",
            chunk_index=0,
            page_number=None,
            section_title="Leave",
            content="Employees receive 18 days of annual vacation leave.",
            similarity_score=0.9,
        ),
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            knowledge_base_id=kb_id,
            filename="unrelated.md",
            chunk_index=0,
            page_number=None,
            section_title="Other",
            content="Office coffee machine maintenance schedule.",
            similarity_score=0.2,
        ),
    ]
    expected_sources = [ExpectedSource(filename="policy.md", key_terms=["18 days", "vacation"])]

    precision = compute_context_precision(
        retrieved=retrieved,
        expected_sources=expected_sources,
        expect_insufficient_evidence=False,
    )
    recall = compute_context_recall(
        retrieved=retrieved,
        expected_sources=expected_sources,
        expect_insufficient_evidence=False,
    )
    assert precision == 0.5
    assert recall == 1.0

    citations = [
        CitationRecord(
            source_id="S1",
            document_id=str(doc_id),
            filename="policy.md",
            page_number=None,
            chunk_id=str(chunk_id),
            chunk_index=0,
            section_title="Leave",
            excerpt="Employees receive 18 days...",
            similarity_score=0.9,
        )
    ]
    cit_score = compute_citation_correctness(
        citations=citations,
        valid_chunk_ids={str(chunk_id)},
        expected_sources=expected_sources,
        expect_insufficient_evidence=False,
        insufficient_evidence=False,
    )
    assert cit_score == 1.0

    faith = compute_faithfulness(
        answer="Employees receive 18 days vacation leave [S1].",
        retrieved=retrieved,
        expect_insufficient_evidence=False,
        insufficient_evidence=False,
    )
    assert faith == 1.0

    rel = compute_answer_relevancy(
        answer="Employees receive 18 days vacation leave.",
        expected_answer="Employees receive 18 days of annual vacation leave.",
        expect_insufficient_evidence=False,
        insufficient_evidence=False,
    )
    assert rel >= 0.8


def test_rag_evaluator_runs_baseline_and_hybrid_variants(
    db_session: Session,
) -> None:
    """RAGEvaluator executes end-to-end cases and returns aggregated latencies and metrics."""
    user = User(
        id=uuid.uuid4(),
        email="evaltest@example.com",
        full_name="Eval",
        hashed_password="hash",
    )
    db_session.add(user)
    db_session.flush()

    kb = KnowledgeBase(id=uuid.uuid4(), user_id=user.id, name="Eval KB")
    db_session.add(kb)
    db_session.flush()

    doc = Document(
        id=uuid.uuid4(),
        user_id=user.id,
        knowledge_base_id=kb.id,
        filename="runbook.md",
        storage_path="storage/runbook.md",
        mime_type="text/markdown",
        file_size_bytes=120,
        status=DocumentStatus.INDEXED.value,
        chunk_count=1,
    )
    db_session.add(doc)
    db_session.flush()

    emb_service = EmbeddingService(DeterministicTestEmbeddingProvider(), batch_size=8)
    content = "Error ERR-4092 occurs during pgvector index rebuilds."
    vec = emb_service.embed_documents([content])[0]
    db_session.add(
        DocumentChunk(
            document_id=doc.id,
            user_id=user.id,
            knowledge_base_id=kb.id,
            chunk_index=0,
            content=content,
            token_count=10,
            embedding_model=emb_service.model_identifier,
            embedding=vec,
        )
    )
    db_session.commit()

    evaluator = RAGEvaluator(
        db_session,
        embedding_service=emb_service,
        llm_provider=FakeGroundedLLMProvider(),
    )
    cases = [
        EvaluationCase(
            id="t1",
            language="en",
            question="What is ERR-4092?",
            expected_answer="Error ERR-4092 occurs during pgvector index rebuilds.",
            expected_sources=[
                ExpectedSource(filename="runbook.md", key_terms=["ERR-4092", "pgvector"])
            ],
        )
    ]

    summary = evaluator.evaluate_variant(
        variant_name="Test Hybrid",
        user_id=user.id,
        knowledge_base_id=kb.id,
        cases=cases,
        top_k=3,
        retrieval_mode="hybrid",
        use_reranking=True,
    )
    assert summary.total_cases == 1
    assert summary.avg_context_recall == 1.0
    assert summary.avg_citation_correctness == 1.0
    assert summary.avg_retrieval_latency_ms >= 0.0
    assert summary.avg_end_to_end_latency_ms >= 0.0
