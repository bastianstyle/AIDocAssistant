"""Tests for Phase 4 RAG pipeline: chunking, embeddings, retrieval, and grounded Q&A."""

import uuid
from pathlib import Path

import fitz
import pytest
from app.api.deps import get_embedding_service
from app.core.config import get_settings
from app.main import app
from app.services.chunking_service import ChunkingService, ChunkInputSegment
from app.services.embedding_service import (
    EmbeddingDimensionError,
    EmbeddingProvider,
    EmbeddingService,
)
from app.services.rag_service import RAG_SYSTEM_PROMPT
from fastapi.testclient import TestClient

from tests.conftest import DeterministicTestEmbeddingProvider, FakeGroundedLLMProvider


class WrongDimensionEmbeddingProvider(EmbeddingProvider):
    """Provider stub returning mismatched vector dimensions."""

    def __init__(self, expected_dimension: int) -> None:
        self.provider_name = "wrong-dim"
        self.model_name = "bad-dim"
        self.dimension = expected_dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [[0.1] * (self.dimension + 1) for _ in texts]


def _build_pdf(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    return doc.tobytes()


def _create_user_and_kb(
    client: TestClient,
    *,
    email: str,
    kb_name: str,
) -> tuple[dict[str, str], str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "RAG Tester", "password": "Password123!"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    kb = client.post(
        "/api/v1/knowledge-bases",
        json={"name": kb_name},
        headers=headers,
    )
    assert kb.status_code == 201
    return headers, kb.json()["id"]


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    return tmp_path


def test_chunking_respects_size_overlap_and_metadata() -> None:
    """Chunking splits long segments with overlap and preserves page metadata."""
    chunker = ChunkingService(chunk_size_tokens=20, chunk_overlap_tokens=5)
    long_text = " ".join(f"token{i}" for i in range(45))

    chunks = chunker.chunk_segments(
        document_id=uuid.uuid4(),
        knowledge_base_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        filename="handbook.pdf",
        segments=[
            ChunkInputSegment(page_number=1, section_title=None, content=long_text),
            ChunkInputSegment(page_number=2, section_title=None, content="   "),
            ChunkInputSegment(
                page_number=3,
                section_title="Summary",
                content="Short closing page.",
            ),
        ],
    )

    assert len(chunks) >= 3
    assert all(c.token_count <= 20 for c in chunks)
    assert all(c.content.strip() for c in chunks)
    assert chunks[0].page_number == 1
    assert chunks[-1].page_number == 3
    assert chunks[-1].section_title == "Summary"


def test_embedding_batching_and_dimension_validation() -> None:
    """EmbeddingService processes batches and rejects mismatched dimensions."""
    service = EmbeddingService(
        DeterministicTestEmbeddingProvider(dimension=1024),
        batch_size=2,
    )
    vectors = service.embed_documents(["alpha", "beta", "gamma", "delta", "epsilon"])
    assert len(vectors) == 5
    assert all(len(v) == 1024 for v in vectors)

    bad_service = EmbeddingService(WrongDimensionEmbeddingProvider(), batch_size=2)
    with pytest.raises(EmbeddingDimensionError):
        bad_service.embed_documents(["alpha"])


def test_embedding_failure_marks_document_failed(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Dimension mismatch during upload marks document failed without corrupting chunks."""
    headers, kb_id = _create_user_and_kb(
        client, email="baddim@example.com", kb_name="Bad Dim KB"
    )
    bad_service = EmbeddingService(WrongDimensionEmbeddingProvider(), batch_size=2)
    app.dependency_overrides[get_embedding_service] = lambda: bad_service

    res = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[("files", ("doc.txt", b"Sample text to embed.", "text/plain"))],
        headers=headers,
    )
    assert res.status_code == 201
    doc = res.json()[0]
    assert doc["status"] == "failed"
    assert doc["chunk_count"] == 0
    assert "dimension mismatch" in doc["error_message"].lower()


def test_end_to_end_rag_chat_and_citations(
    client: TestClient,
    fake_llm: FakeGroundedLLMProvider,
    isolated_storage: Path,
) -> None:
    """Uploading a PDF, asking a question, and verifying grounded citations works E2E."""
    headers, kb_id = _create_user_and_kb(
        client, email="raguser@example.com", kb_name="Policy KB"
    )

    pdf_bytes = _build_pdf(
        [
            "Employees receive 18 days of annual paid vacation leave per calendar year.",
            "Remote work equipment reimbursement covers up to 500 dollars per year.",
        ]
    )
    upload = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[("files", ("hr_policy.pdf", pdf_bytes, "application/pdf"))],
        headers=headers,
    )
    assert upload.status_code == 201
    doc = upload.json()[0]
    assert doc["status"] == "indexed"
    assert doc["chunk_count"] == 2

    chunks = client.get(f"/api/v1/documents/{doc['id']}/chunks", headers=headers).json()
    assert len(chunks) == 2

    chat_res = client.post(
        "/api/v1/chat",
        json={
            "knowledge_base_id": kb_id,
            "question": "How many days of paid vacation leave do employees receive?",
        },
        headers=headers,
    )
    assert chat_res.status_code == 200, chat_res.text
    payload = chat_res.json()
    assert payload["insufficient_evidence"] is False
    assert len(payload["citations"]) >= 1

    top_citation = payload["citations"][0]
    assert top_citation["document_id"] == doc["id"]
    assert top_citation["filename"] == "hr_policy.pdf"
    assert top_citation["page_number"] == 1
    assert "18 days" in top_citation["excerpt"]

    # System prompt must be separated from user messages & untrusted context
    assert fake_llm.last_system_prompt == RAG_SYSTEM_PROMPT
    assert "<source id=\"S1\"" in fake_llm.last_messages[-1].content

    # Conversation & cited assistant message are persisted
    messages = client.get(
        f"/api/v1/conversations/{payload['conversation_id']}/messages",
        headers=headers,
    ).json()
    assert len(messages) == 2
    assert messages[1]["citations_json"][0]["document_id"] == doc["id"]


def test_rag_enforces_kb_and_user_isolation_and_insufficient_evidence(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Retrieval stays isolated per KB and user, and handles empty KBs honestly."""
    headers_a, kb_a = _create_user_and_kb(
        client, email="iso_a@example.com", kb_name="KB A"
    )
    kb_b = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "KB B"},
        headers=headers_a,
    ).json()["id"]

    headers_other, kb_other = _create_user_and_kb(
        client, email="iso_b@example.com", kb_name="Other User KB"
    )

    # Upload secret data into KB B and Other User's KB, leaving KB A empty
    client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_b},
        files=[("files", ("kb_b.txt", b"Project Orion launch date is May 5.", "text/plain"))],
        headers=headers_a,
    )
    client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_other},
        files=[("files", ("other.txt", b"Secret revenue is 99 million.", "text/plain"))],
        headers=headers_other,
    )

    # Querying empty KB A must NOT leak KB B or Other User chunks
    empty_res = client.post(
        "/api/v1/chat",
        json={
            "knowledge_base_id": kb_a,
            "question": "Apa isi dokumen Project Orion?",
        },
        headers=headers_a,
    )
    assert empty_res.status_code == 200
    data = empty_res.json()
    assert data["insufficient_evidence"] is True
    assert data["citations"] == []
    assert "belum memberikan informasi" in data["answer"].lower()

    # User A cannot query Other User's KB at all
    forbidden = client.post(
        "/api/v1/chat",
        json={"knowledge_base_id": kb_other, "question": "What is the revenue?"},
        headers=headers_a,
    )
    assert forbidden.status_code == 404
