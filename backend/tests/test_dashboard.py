"""Tests for Phase 8 real database-backed dashboard analytics and provider settings."""

import uuid
from pathlib import Path

import pytest
from app.api.deps import get_llm_provider
from app.core.config import get_settings
from app.models.provider_config import ProviderConfig
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy import select


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    return tmp_path


def _register_and_auth(client: TestClient, email: str) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Dash Tester", "password": "Password123!"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_dashboard_summary_reflects_real_user_data_and_isolation(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Dashboard returns zeroed defaults initially, accurate DB counts, and isolates users."""
    headers_a = _register_and_auth(client, "dash_a@example.com")
    headers_b = _register_and_auth(client, "dash_b@example.com")

    # Initial dashboard for User A has zero counts (never fabricated)
    initial = client.get("/api/v1/dashboard/summary", headers=headers_a)
    assert initial.status_code == 200
    init_data = initial.json()
    assert init_data["documents"]["total"] == 0
    assert init_data["total_knowledge_bases"] == 0
    assert init_data["total_conversations"] == 0
    assert init_data["total_chunks"] == 0
    assert init_data["recent_documents"] == []
    assert init_data["recent_conversations"] == []

    # Create KB, upload 1 valid TXT and 1 corrupted PDF, then run 1 RAG chat
    kb_id = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "Analytics KB"},
        headers=headers_a,
    ).json()["id"]

    upload_res = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents/upload",
        files=[
            ("files", ("notes.txt", b"FastAPI and pgvector analytics notes.", "text/plain")),
            ("files", ("broken.pdf", b"%PDF-1.4\ncorrupt-payload", "application/pdf")),
        ],
        headers=headers_a,
    )
    assert upload_res.status_code == 201

    chat_res = client.post(
        "/api/v1/chat",
        json={"knowledge_base_id": kb_id, "question": "What is in the notes?"},
        headers=headers_a,
    )
    assert chat_res.status_code == 200

    summary_a = client.get("/api/v1/dashboard/summary", headers=headers_a).json()
    assert summary_a["documents"]["total"] == 2
    assert summary_a["documents"]["indexed"] == 1
    assert summary_a["documents"]["failed"] == 1
    assert summary_a["total_knowledge_bases"] == 1
    assert summary_a["total_conversations"] == 1
    assert summary_a["total_chunks"] >= 1
    assert len(summary_a["recent_documents"]) == 2
    assert len(summary_a["recent_conversations"]) == 1
    assert summary_a["recent_conversations"][0]["message_count"] == 2
    assert "openai_api_key" not in summary_a["provider_config"]

    # User B's dashboard remains isolated at 0
    summary_b = client.get("/api/v1/dashboard/summary", headers=headers_b).json()
    assert summary_b["documents"]["total"] == 0
    assert summary_b["total_knowledge_bases"] == 0
    assert summary_b["total_conversations"] == 0


def test_provider_config_get_update_and_validation(client: TestClient) -> None:
    """Users can inspect and update provider/chunking settings with validation."""
    headers = _register_and_auth(client, "settings@example.com")

    get_res = client.get("/api/v1/settings/provider-config", headers=headers)
    assert get_res.status_code == 200
    assert get_res.json()["chunk_size_tokens"] == 800
    assert get_res.json()["llm_provider"] in {"openai", "gemini"}
    assert "gemini_configured" in get_res.json()

    # Invalid overlap >= chunk size must be rejected
    bad_patch = client.patch(
        "/api/v1/settings/provider-config",
        json={"chunk_size_tokens": 500, "chunk_overlap_tokens": 600},
        headers=headers,
    )
    assert bad_patch.status_code == 422

    # Valid update persists
    good_patch = client.patch(
        "/api/v1/settings/provider-config",
        json={
            "llm_provider": "gemini",
            "llm_model": "gemini-3.5-flash-lite",
            "chunk_size_tokens": 600,
            "chunk_overlap_tokens": 100,
            "top_k": 8,
        },
        headers=headers,
    )
    assert good_patch.status_code == 200
    updated = good_patch.json()
    assert updated["llm_provider"] == "gemini"
    assert updated["llm_model"] == "gemini-3.5-flash-lite"
    assert "gemini_configured" in updated
    assert updated["chunk_size_tokens"] == 600
    assert updated["chunk_overlap_tokens"] == 100
    assert updated["top_k"] == 8

    invalid_model = client.patch(
        "/api/v1/settings/provider-config",
        json={"llm_provider": "gemini", "llm_model": "gpt-4o-mini"},
        headers=headers,
    )
    assert invalid_model.status_code == 422

    switch_provider = client.patch(
        "/api/v1/settings/provider-config",
        json={"llm_provider": "openai"},
        headers=headers,
    )
    assert switch_provider.status_code == 200
    assert switch_provider.json()["llm_model"] == "gpt-4o-mini"


def test_chat_provider_uses_saved_user_provider_and_model(
    client: TestClient,
    db_session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chat provider construction follows the user's saved OpenAI/Gemini choice."""
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_model", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "google_api_key", "test-google-key")
    monkeypatch.setattr(settings, "openai_api_key", "test-openai-key")

    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": "provider-routing@example.com",
            "full_name": "Provider Routing",
            "password": "Password123!",
        },
    )
    assert registration.status_code == 201
    user = db_session.get(User, uuid.UUID(registration.json()["id"]))
    assert user is not None
    saved_config = db_session.scalar(
        select(ProviderConfig).where(ProviderConfig.user_id == user.id)
    )
    assert saved_config is not None
    saved_config.llm_provider = "openai"
    saved_config.llm_model = "local-model:latest"
    db_session.commit()

    gemini = get_llm_provider(current_user=user, db=db_session)
    assert gemini.provider_name == "gemini"
    assert gemini.model_name == "gemini-3.5-flash-lite"

    config = client.patch(
        "/api/v1/settings/provider-config",
        json={"llm_provider": "openai", "llm_model": "gpt-4o-mini"},
        headers=_register_and_auth(client, "provider-routing@example.com"),
    )
    assert config.status_code == 200

    openai = get_llm_provider(current_user=user, db=db_session)
    assert openai.provider_name == "openai"
    assert openai.model_name == "gpt-4o-mini"
