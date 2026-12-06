"""Tests for SSE chat streaming, verified citations, and conversation deletion."""

import json
from pathlib import Path

import pytest
from app.core.config import get_settings
from fastapi.testclient import TestClient


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    return tmp_path


def _parse_sse_events(body: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    for raw_block in body.strip().split("\n\n"):
        event_name = ""
        data_json: dict[str, object] = {}
        for line in raw_block.splitlines():
            if line.startswith("event:"):
                event_name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_json = json.loads(line[len("data:") :].strip())
        if event_name:
            events.append((event_name, data_json))
    return events


def test_chat_stream_returns_verified_citations_and_conversation_deletes(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Streaming chat emits meta/delta/done with verified citations and supports delete."""
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "stream@example.com",
            "full_name": "Stream Tester",
            "password": "Password123!",
        },
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "stream@example.com", "password": "Password123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    kb_id = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "Stream KB"},
        headers=headers,
    ).json()["id"]

    upload = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[
            (
                "files",
                (
                    "architecture.md",
                    b"# RAG Pipeline\n\nFastAPI serves SSE streaming responses.",
                    "text/markdown",
                ),
            )
        ],
        headers=headers,
    )
    assert upload.status_code == 201
    doc_id = upload.json()[0]["id"]

    stream_res = client.post(
        "/api/v1/chat/stream",
        json={
            "knowledge_base_id": kb_id,
            "question": "What serves SSE streaming responses?",
        },
        headers=headers,
    )
    assert stream_res.status_code == 200
    assert "text/event-stream" in stream_res.headers["content-type"]

    events = _parse_sse_events(stream_res.text)
    event_names = [name for name, _ in events]
    assert "meta" in event_names
    assert "delta" in event_names
    assert event_names[-1] == "done"

    done_payload = events[-1][1]
    assert done_payload["insufficient_evidence"] is False
    citations = done_payload["citations"]
    assert isinstance(citations, list) and len(citations) == 1
    assert citations[0]["document_id"] == doc_id
    assert citations[0]["filename"] == "architecture.md"
    assert citations[0]["page_number"] is None

    conv_id = str(done_payload["conversation_id"])
    assert len(client.get("/api/v1/conversations", headers=headers).json()) == 1

    # Delete conversation
    del_res = client.delete(f"/api/v1/conversations/{conv_id}", headers=headers)
    assert del_res.status_code == 204
    assert client.get("/api/v1/conversations", headers=headers).json() == []
    assert (
        client.get(f"/api/v1/conversations/{conv_id}", headers=headers).status_code
        == 404
    )
