"""Comprehensive unit, integration, and error-handling tests for Phase 11 coverage."""

import uuid
import zipfile
from datetime import timedelta
from io import BytesIO
from pathlib import Path

import fitz
import httpx
import pytest
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.services.chunking_service import ChunkingService
from app.services.embedding_service import (
    EmbeddingProviderError,
    EmbeddingService,
    OpenAIEmbeddingProvider,
)
from app.services.llm_service import (
    ChatMessageInput,
    LLMProviderError,
    OpenAILLMProvider,
    build_llm_provider,
)
from app.services.retrieval_service import RetrievalService
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.conftest import DeterministicTestEmbeddingProvider


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    return tmp_path


def test_expired_jwt_and_inactive_user_rejected(
    client: TestClient,
    db_session: Session,
) -> None:
    """Expired JWT tokens and deactivated users are rejected."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "exp@example.com",
            "full_name": "Expired Tester",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["id"]

    expired_token, _ = create_access_token(
        subject=user_id,
        expires_delta=timedelta(seconds=-10),
    )
    res_exp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert res_exp.status_code == 401

    # Deactivate user -> valid token is rejected and login returns 403
    user = db_session.get(User, uuid.UUID(user_id))
    assert user is not None
    user.is_active = False
    db_session.commit()

    valid_token, _ = create_access_token(subject=user_id)
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {valid_token}"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "exp@example.com", "password": "Password123!"},
        ).status_code
        == 403
    )


def test_corrupted_docx_and_image_only_pdf_fail_cleanly(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """DOCX missing word/document.xml and blank-page PDF mark failed cleanly."""
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "edgeparse@example.com",
            "full_name": "Edge Parse",
            "password": "Password123!",
        },
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "edgeparse@example.com", "password": "Password123!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    kb_id = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "Edge Docs"},
        headers=headers,
    ).json()["id"]

    # Valid ZIP header (PK\x03\x04) but missing word/document.xml
    zip_buf = BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("random.txt", "not a docx")
    bad_docx = zip_buf.getvalue()

    # Valid PDF with 1 empty/scanned page (0 extractable chars)
    blank_pdf_doc = fitz.open()
    blank_pdf_doc.new_page()
    blank_pdf = blank_pdf_doc.tobytes()

    res = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[
            (
                "files",
                (
                    "broken.docx",
                    bad_docx,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
            ),
            ("files", ("scanned.pdf", blank_pdf, "application/pdf")),
        ],
        headers=headers,
    )
    assert res.status_code == 201
    by_name = {item["filename"]: item for item in res.json()}
    assert by_name["broken.docx"]["status"] == "failed"
    assert "word/document.xml" in by_name["broken.docx"]["error_message"]
    assert by_name["scanned.pdf"]["status"] == "failed"
    assert "no extractable text" in by_name["scanned.pdf"]["error_message"].lower()


def test_chunking_validation_and_retrieval_dedup_threshold(
    db_session: Session,
) -> None:
    """Chunking rejects invalid config and retrieval deduplicates + enforces thresholds."""
    with pytest.raises(ValueError):
        ChunkingService(chunk_size_tokens=0, chunk_overlap_tokens=0)
    with pytest.raises(ValueError):
        ChunkingService(chunk_size_tokens=100, chunk_overlap_tokens=100)

    user = User(
        id=uuid.uuid4(),
        email="dedup@example.com",
        full_name="Dedup",
        hashed_password="hash",
    )
    db_session.add(user)
    db_session.flush()
    kb = KnowledgeBase(id=uuid.uuid4(), user_id=user.id, name="Dedup KB")
    db_session.add(kb)
    db_session.flush()

    doc = Document(
        id=uuid.uuid4(),
        user_id=user.id,
        knowledge_base_id=kb.id,
        filename="dup.txt",
        storage_path="storage/dup.txt",
        mime_type="text/plain",
        file_size_bytes=100,
        status=DocumentStatus.INDEXED.value,
        chunk_count=2,
    )
    db_session.add(doc)
    db_session.flush()

    emb_service = EmbeddingService(DeterministicTestEmbeddingProvider(), batch_size=8)
    text = "PostgreSQL pgvector enables fast cosine similarity retrieval."
    vec = emb_service.embed_documents([text])[0]

    # Insert duplicate chunks inside the same document
    for idx in range(2):
        db_session.add(
            DocumentChunk(
                document_id=doc.id,
                user_id=user.id,
                knowledge_base_id=kb.id,
                chunk_index=idx,
                content=text,
                token_count=8,
                embedding_model=emb_service.model_identifier,
                embedding=vec,
            )
        )
    db_session.commit()

    retriever = RetrievalService(db_session, emb_service)
    deduped = retriever.retrieve(
        user_id=user.id,
        knowledge_base_id=kb.id,
        query="pgvector cosine similarity",
        top_k=5,
        retrieval_mode="vector",
    )
    assert len(deduped) == 1

    # High similarity threshold filters out unrelated queries
    filtered_out = retriever.retrieve(
        user_id=user.id,
        knowledge_base_id=kb.id,
        query="completely unrelated quantum astrophysics",
        top_k=5,
        similarity_threshold=0.95,
        retrieval_mode="vector",
    )
    assert filtered_out == []

    # Repository verify replace_chunks count mismatch raises ValueError
    with pytest.raises(ValueError):
        DocumentRepository(db_session).replace_chunks(
            document_id=doc.id,
            user_id=user.id,
            chunks=[],
            embeddings=[vec],
            embedding_model="test",
        )


def test_provider_http_error_handling_and_api_validation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Provider HTTP errors raise clean exceptions and invalid API params return 422/404."""
    with pytest.raises(EmbeddingProviderError):
        OpenAIEmbeddingProvider(api_key="", model_name="text-embedding-3-small", dimension=1536)
    with pytest.raises(LLMProviderError):
        OpenAILLMProvider(api_key="", model_name="gpt-4o-mini")

    def fail_post(*args: object, **kwargs: object) -> object:
        raise httpx.ConnectError("Connection refused")

    with monkeypatch.context() as m:
        m.setattr(httpx.Client, "post", fail_post)

        openai_emb = OpenAIEmbeddingProvider(
            api_key="test-key",
            model_name="text-embedding-3-small",
            dimension=1536,
        )
        with pytest.raises(EmbeddingProviderError):
            openai_emb.embed_texts(["hello"])

        openai_llm = OpenAILLMProvider(
            api_key="test-key",
            model_name="gpt-4o-mini",
        )
        with pytest.raises(LLMProviderError):
            openai_llm.generate(
                system_prompt="sys",
                messages=[ChatMessageInput(role="user", content="hi")],
            )

    # API validation & 404 checks
    client.post(
        "/api/v1/auth/register",
        json={"email": "val@example.com", "full_name": "Val", "password": "Password123!"},
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"email": "val@example.com", "password": "Password123!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Invalid UUID format -> 422
    assert client.get("/api/v1/documents/not-a-uuid", headers=headers).status_code == 422
    assert client.get("/api/v1/knowledge-bases/not-a-uuid", headers=headers).status_code == 422

    # Non-existent UUIDs -> 404
    missing = str(uuid.uuid4())
    assert client.delete(f"/api/v1/documents/{missing}", headers=headers).status_code == 404
    assert client.delete(f"/api/v1/conversations/{missing}", headers=headers).status_code == 404
    assert client.delete(f"/api/v1/knowledge-bases/{missing}", headers=headers).status_code == 404


def test_openai_compatible_provider_uses_configured_base_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OpenAI-compatible APIs can use a non-OpenAI base URL for chat and streaming."""
    provider = OpenAILLMProvider(
        api_key="test-key",
        model_name="gemini-2.5-flash",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    request_urls: list[str] = []
    request_payloads: list[dict[str, object]] = []

    def fake_post(
        _client: httpx.Client,
        url: str,
        **kwargs: object,
    ) -> httpx.Response:
        request_urls.append(url)
        payload = kwargs["json"]
        assert isinstance(payload, dict)
        request_payloads.append(payload)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "answer"}}]},
            request=httpx.Request("POST", url),
        )

    class FakeStreamResponse:
        def raise_for_status(self) -> None:
            return None

        def iter_lines(self) -> list[str]:
            return ['data: {"choices":[{"delta":{"content":"answer"}}]}', "data: [DONE]"]

    class FakeStreamContext:
        def __enter__(self) -> FakeStreamResponse:
            return FakeStreamResponse()

        def __exit__(self, *_args: object) -> None:
            return None

    def fake_stream(
        _client: httpx.Client,
        method: str,
        url: str,
        **kwargs: object,
    ) -> FakeStreamContext:
        assert method == "POST"
        request_urls.append(url)
        payload = kwargs["json"]
        assert isinstance(payload, dict)
        request_payloads.append(payload)
        return FakeStreamContext()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setattr(httpx.Client, "stream", fake_stream)

    messages = [ChatMessageInput(role="user", content="hello")]
    assert provider.generate(system_prompt="system", messages=messages).content == "answer"
    assert list(provider.stream_generate(system_prompt="system", messages=messages)) == [
        "answer"
    ]
    assert request_urls == [
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    ]
    assert all("temperature" not in payload for payload in request_payloads)


def test_openai_provider_keeps_temperature_parameter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regular OpenAI-compatible APIs continue receiving the requested temperature."""
    provider = OpenAILLMProvider(api_key="test-key", model_name="gpt-4o-mini")
    request_payloads: list[dict[str, object]] = []

    def fake_post(
        _client: httpx.Client,
        url: str,
        **kwargs: object,
    ) -> httpx.Response:
        payload = kwargs["json"]
        assert isinstance(payload, dict)
        request_payloads.append(payload)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "answer"}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    provider.generate(
        system_prompt="system",
        messages=[ChatMessageInput(role="user", content="hello")],
        temperature=0.25,
    )

    assert request_payloads[0]["temperature"] == 0.25


def test_llm_provider_prefers_google_api_key_for_gemini(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gemini credentials use GOOGLE_API_KEY while retaining OpenAI API compatibility."""
    settings = Settings(
        llm_provider="openai",
        google_api_key="google-test-key",
        openai_api_key="openai-test-key",
        gemini_model="gemini-3.5-flash-lite",
    )
    provider = build_llm_provider(settings, provider_name="gemini")
    auth_headers: list[str] = []

    def fake_post(
        _client: httpx.Client,
        url: str,
        *,
        headers: dict[str, str],
        **_kwargs: object,
    ) -> httpx.Response:
        auth_headers.append(headers["Authorization"])
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "answer"}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    provider.generate(
        system_prompt="system",
        messages=[ChatMessageInput(role="user", content="hello")],
    )

    assert auth_headers == ["Bearer google-test-key"]


def test_llm_provider_uses_separate_openai_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OpenAI selection uses its own key and canonical endpoint."""
    settings = Settings(
        openai_api_key="openai-test-key",
        google_api_key="google-test-key",
        openai_base_url="https://api.openai.com/v1",
        openai_model="gpt-4o-mini",
    )
    provider = build_llm_provider(settings, provider_name="openai")
    requests: list[tuple[str, str]] = []

    def fake_post(
        _client: httpx.Client,
        url: str,
        *,
        headers: dict[str, str],
        **_kwargs: object,
    ) -> httpx.Response:
        requests.append((url, headers["Authorization"]))
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "answer"}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    provider.generate(
        system_prompt="system",
        messages=[ChatMessageInput(role="user", content="hello")],
    )

    assert provider.provider_name == "openai"
    assert requests == [
        ("https://api.openai.com/v1/chat/completions", "Bearer openai-test-key")
    ]


def test_llm_provider_reports_http_status_without_exposing_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HTTP provider failures give a safe status and never include the API key."""
    provider = OpenAILLMProvider(
        api_key="private-test-key",
        model_name="gemini-2.5-flash",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
    )

    class UnauthorizedStream:
        def __enter__(self) -> httpx.Response:
            request = httpx.Request(
                "POST",
                "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            )
            return httpx.Response(401, request=request)

        def __exit__(self, *_args: object) -> None:
            return None

    def fake_stream(
        _client: httpx.Client,
        _method: str,
        _url: str,
        **_kwargs: object,
    ) -> UnauthorizedStream:
        return UnauthorizedStream()

    monkeypatch.setattr(httpx.Client, "stream", fake_stream)
    with pytest.raises(LLMProviderError) as error:
        list(
            provider.stream_generate(
                system_prompt="system",
                messages=[ChatMessageInput(role="user", content="hello")],
            )
        )

    assert "HTTP 401" in str(error.value)
    assert "private-test-key" not in str(error.value)
