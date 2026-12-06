"""Tests for Phase 6 Knowledge Base CRUD, document membership, and retrieval isolation."""

from pathlib import Path

import pytest
from app.core.config import get_settings
from fastapi.testclient import TestClient


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    return tmp_path


def _register_and_auth(client: TestClient, email: str) -> dict[str, str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "KB Tester", "password": "Password123!"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_knowledge_base_crud_rename_view_and_delete(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Users can create, list with counts, view, rename, and delete knowledge bases."""
    headers = _register_and_auth(client, "kbcrud@example.com")

    kb1 = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "Alpha KB", "description": "Initial description"},
        headers=headers,
    )
    assert kb1.status_code == 201
    kb1_id = kb1.json()["id"]

    # Duplicate name is rejected
    dup = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "Alpha KB"},
        headers=headers,
    )
    assert dup.status_code == 409

    # Upload a document directly via KB upload endpoint
    upload = client.post(
        f"/api/v1/knowledge-bases/{kb1_id}/documents/upload",
        files=[("files", ("alpha.txt", b"Alpha policy rules.", "text/plain"))],
        headers=headers,
    )
    assert upload.status_code == 201

    # List includes accurate document_count
    listed = client.get("/api/v1/knowledge-bases", headers=headers).json()
    assert len(listed) == 1
    assert listed[0]["document_count"] == 1

    # View detail includes KB metadata and documents
    detail = client.get(f"/api/v1/knowledge-bases/{kb1_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["knowledge_base"]["name"] == "Alpha KB"
    assert len(detail.json()["documents"]) == 1

    # Rename and update description
    renamed = client.patch(
        f"/api/v1/knowledge-bases/{kb1_id}",
        json={"name": "Alpha Renamed", "description": "Updated description"},
        headers=headers,
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Alpha Renamed"
    assert renamed.json()["description"] == "Updated description"
    assert renamed.json()["document_count"] == 1

    # Delete KB removes DB record and stored document file
    assert len([p for p in isolated_storage.rglob("*") if p.is_file()]) == 1
    deleted = client.delete(f"/api/v1/knowledge-bases/{kb1_id}", headers=headers)
    assert deleted.status_code == 204
    assert len([p for p in isolated_storage.rglob("*") if p.is_file()]) == 0
    assert client.get(f"/api/v1/knowledge-bases/{kb1_id}", headers=headers).status_code == 404


def test_add_move_remove_documents_updates_retrieval_isolation(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Moving or removing documents from a KB immediately scopes RAG retrieval."""
    headers_a = _register_and_auth(client, "kbowner@example.com")
    headers_b = _register_and_auth(client, "kbother@example.com")

    kb1_id = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "KB One"},
        headers=headers_a,
    ).json()["id"]
    kb2_id = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "KB Two"},
        headers=headers_a,
    ).json()["id"]

    # Upload document into KB One
    doc_id = client.post(
        f"/api/v1/knowledge-bases/{kb1_id}/documents/upload",
        files=[("files", ("budget.txt", b"Annual cloud budget is 45000 USD.", "text/plain"))],
        headers=headers_a,
    ).json()[0]["id"]

    # User B cannot rename, view, delete, or attach into User A's KB
    assert client.patch(
        f"/api/v1/knowledge-bases/{kb1_id}",
        json={"name": "Hijack"},
        headers=headers_b,
    ).status_code == 404
    assert client.delete(
        f"/api/v1/knowledge-bases/{kb1_id}",
        headers=headers_b,
    ).status_code == 404
    assert client.post(
        f"/api/v1/knowledge-bases/{kb1_id}/documents",
        json={"document_id": doc_id},
        headers=headers_b,
    ).status_code == 404

    # Move document from KB One to KB Two
    moved = client.post(
        f"/api/v1/knowledge-bases/{kb2_id}/documents",
        json={"document_id": doc_id},
        headers=headers_a,
    )
    assert moved.status_code == 200
    assert moved.json()["knowledge_base_id"] == kb2_id

    # KB One now has no evidence; KB Two retrieves the moved document & chunks
    chat_kb1 = client.post(
        "/api/v1/chat",
        json={"knowledge_base_id": kb1_id, "question": "What is the annual cloud budget?"},
        headers=headers_a,
    ).json()
    assert chat_kb1["insufficient_evidence"] is True

    chat_kb2 = client.post(
        "/api/v1/chat",
        json={"knowledge_base_id": kb2_id, "question": "What is the annual cloud budget?"},
        headers=headers_a,
    ).json()
    assert chat_kb2["insufficient_evidence"] is False
    assert chat_kb2["citations"][0]["document_id"] == doc_id

    # Remove document from KB Two -> retrieval returns insufficient evidence again
    rem = client.delete(
        f"/api/v1/knowledge-bases/{kb2_id}/documents/{doc_id}",
        headers=headers_a,
    )
    assert rem.status_code == 204

    chat_after_remove = client.post(
        "/api/v1/chat",
        json={"knowledge_base_id": kb2_id, "question": "What is the annual cloud budget?"},
        headers=headers_a,
    ).json()
    assert chat_after_remove["insufficient_evidence"] is True
