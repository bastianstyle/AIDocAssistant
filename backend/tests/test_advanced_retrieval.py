"""Tests for Phase 7 advanced retrieval: hybrid search, reranking, rewriting, and filters."""

from pathlib import Path

import fitz
import pytest
from app.core.config import get_settings
from app.services.query_rewriter import rewrite_conversational_query
from app.services.reranker import rerank_retrieved_chunks
from app.services.retrieval_service import RetrievedChunk
from fastapi.testclient import TestClient


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    return tmp_path


def _setup_user_and_kb(client: TestClient, email: str) -> tuple[dict[str, str], str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Adv Tester", "password": "Password123!"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    kb_id = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "Advanced KB"},
        headers=headers,
    ).json()["id"]
    return headers, kb_id


def _make_pdf(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    return doc.tobytes()


def test_conversational_query_rewriter() -> None:
    """Follow-up queries with pronouns expand with prior user context."""
    rewritten, changed = rewrite_conversational_query(
        question="How much does it reimburse?",
        prior_user_questions=["What is the remote work equipment policy?"],
    )
    assert changed is True
    assert "remote work equipment policy" in rewritten.lower()

    standalone, changed_standalone = rewrite_conversational_query(
        question="What are the security requirements for password rotation in production?",
        prior_user_questions=["What is the remote work equipment policy?"],
    )
    assert changed_standalone is False
    assert "remote work" not in standalone.lower()


def test_reranker_prioritizes_exact_phrase_and_coverage() -> None:
    """Reranker promotes chunks with exact phrase and higher term coverage."""
    import uuid

    doc_id = uuid.uuid4()
    kb_id = uuid.uuid4()
    c1 = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=doc_id,
        knowledge_base_id=kb_id,
        filename="general.txt",
        chunk_index=0,
        page_number=1,
        section_title=None,
        content="General rate overview and limits for standard accounts.",
        similarity_score=0.65,
    )
    c2 = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=doc_id,
        knowledge_base_id=kb_id,
        filename="errors.txt",
        chunk_index=1,
        page_number=2,
        section_title="Rate Limit Errors",
        content="Error code ERR-429 occurs when rate limit quota is exceeded.",
        similarity_score=0.62,
    )

    ranked = rerank_retrieved_chunks(
        query="Error code ERR-429 rate limit",
        chunks=[c1, c2],
    )
    assert ranked[0].chunk_id == c2.chunk_id


def test_hybrid_search_metadata_filters_and_conversational_followup(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Hybrid search, metadata filters, and conversational retrieval work end-to-end."""
    headers, kb_id = _setup_user_and_kb(client, "phase7@example.com")

    pdf_a = _make_pdf(
        [
            "Remote work equipment reimbursement covers up to 750 dollars annually.",
            "Travel expense claims must be submitted within 14 business days.",
        ]
    )
    res_upload = client.post(
        "/api/v1/knowledge-bases/" + kb_id + "/documents/upload",
        files=[
            ("files", ("benefits.pdf", pdf_a, "application/pdf")),
            (
                "files",
                (
                    "runbook.md",
                    b"# Incident Codes\n\nCode ERR-9012 indicates pgvector index rebuild timeout.",
                    "text/markdown",
                ),
            ),
        ],
        headers=headers,
    )
    assert res_upload.status_code == 201

    # Hybrid retrieval finds exact error code ERR-9012 cleanly
    err_chat = client.post(
        "/api/v1/chat",
        json={
            "knowledge_base_id": kb_id,
            "question": "ERR-9012",
            "retrieval_mode": "hybrid",
        },
        headers=headers,
    )
    assert err_chat.status_code == 200
    err_data = err_chat.json()
    assert err_data["retrieval_mode"] == "hybrid"
    assert err_data["citations"][0]["filename"] == "runbook.md"

    # Metadata filter restricts retrieval to page 2 of benefits.pdf
    filtered = client.post(
        "/api/v1/chat",
        json={
            "knowledge_base_id": kb_id,
            "question": "expense claims",
            "filters": {"filename_contains": "benefits", "page_number": 2},
        },
        headers=headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["citations"][0]["page_number"] == 2
    assert "14 business days" in filtered.json()["citations"][0]["excerpt"]

    # Multi-turn conversational follow-up rewrites query with prior context
    turn1 = client.post(
        "/api/v1/chat",
        json={
            "knowledge_base_id": kb_id,
            "question": "Tell me about remote work equipment reimbursement.",
        },
        headers=headers,
    ).json()
    turn2 = client.post(
        "/api/v1/chat",
        json={
            "knowledge_base_id": kb_id,
            "conversation_id": turn1["conversation_id"],
            "question": "How much is it?",
        },
        headers=headers,
    ).json()
    assert turn2["rewritten_query"] is not None
    assert "remote work equipment" in turn2["rewritten_query"].lower()
    assert turn2["citations"][0]["filename"] == "benefits.pdf"
