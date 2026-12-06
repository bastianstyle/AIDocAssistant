"""Tests for Alembic migrations, authentication, and cross-user isolation."""

import uuid
from io import StringIO
from pathlib import Path

from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from app.models.conversation import ChatMessage, Conversation, MessageRole
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _register_and_login(
    client: TestClient,
    *,
    email: str,
    full_name: str,
    password: str = "StrongPass123!",
) -> tuple[str, dict[str, str]]:
    """Helper to register a user and return (user_id, auth_headers)."""
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert reg.status_code == 201, reg.text
    user_id = reg.json()["id"]

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return user_id, {"Authorization": f"Bearer {token}"}


def test_alembic_migrations_upgrade_and_downgrade(tmp_path: Path) -> None:
    """Alembic upgrade creates all expected tables and downgrade removes them."""
    db_file = tmp_path / "migration_test.db"
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")

    command.upgrade(alembic_cfg, "head")

    engine = create_engine(f"sqlite:///{db_file}")
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    expected_tables = {
        "users",
        "knowledge_bases",
        "documents",
        "document_pages",
        "document_chunks",
        "conversations",
        "chat_messages",
        "provider_configs",
        "alembic_version",
    }
    assert expected_tables.issubset(tables)

    command.downgrade(alembic_cfg, "base")

    engine = create_engine(f"sqlite:///{db_file}")
    remaining_tables = set(inspect(engine).get_table_names())
    engine.dispose()
    assert remaining_tables == {"alembic_version"}


def test_alembic_postgresql_offline_sql_includes_pgvector() -> None:
    """Offline PostgreSQL migration SQL includes pgvector extension and VECTOR column."""
    sql_buffer = StringIO()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.output_buffer = sql_buffer
    alembic_cfg.set_main_option(
        "sqlalchemy.url",
        "postgresql+psycopg://postgres:postgres@localhost:5432/ai_document_assistant",
    )

    command.upgrade(alembic_cfg, "head", sql=True)
    generated_sql = sql_buffer.getvalue()

    expected_dim = get_settings().embedding_dimension
    assert "CREATE EXTENSION IF NOT EXISTS vector" in generated_sql
    assert "CREATE TABLE document_chunks" in generated_sql
    assert f"VECTOR({expected_dim})" in generated_sql


def test_register_login_and_me(client: TestClient, db_session: Session) -> None:
    """Users can register with hashed passwords, log in, and query /auth/me."""
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "Alice@Example.com",
            "full_name": "Alice Engineer",
            "password": "SecurePassword123!",
        },
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["email"] == "alice@example.com"
    assert "hashed_password" not in reg_data

    # Stored password must be Argon2-hashed, never plaintext
    db_user = db_session.query(User).filter(User.email == "alice@example.com").one()
    assert db_user.hashed_password.startswith("$argon2")
    assert db_user.hashed_password != "SecurePassword123!"

    # Duplicate email returns 409
    dup_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "full_name": "Alice Two",
            "password": "SecurePassword123!",
        },
    )
    assert dup_res.status_code == 409

    # Wrong password returns 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login returns bearer token
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "SecurePassword123!"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.com"


def test_protected_endpoints_reject_unauthenticated_requests(
    client: TestClient,
) -> None:
    """Protected routes reject missing or invalid bearer tokens with 401."""
    protected_paths = [
        "/api/v1/auth/me",
        "/api/v1/knowledge-bases",
        "/api/v1/documents",
        "/api/v1/conversations",
    ]
    for path in protected_paths:
        no_auth = client.get(path)
        assert no_auth.status_code == 401

        bad_auth = client.get(
            path,
            headers={"Authorization": "Bearer not-a-valid-jwt"},
        )
        assert bad_auth.status_code == 401


def test_cross_user_data_isolation(
    client: TestClient,
    db_session: Session,
) -> None:
    """User B cannot read User A's knowledge bases, documents, chunks, or conversations."""
    user_a_id, headers_a = _register_and_login(
        client, email="usera@example.com", full_name="User A"
    )
    _, headers_b = _register_and_login(
        client, email="userb@example.com", full_name="User B"
    )

    # User A creates a Knowledge Base via API
    kb_res = client.post(
        "/api/v1/knowledge-bases",
        json={"name": "Private Policies", "description": "Confidential"},
        headers=headers_a,
    )
    assert kb_res.status_code == 201
    kb_id = kb_res.json()["id"]

    # Seed Document, DocumentChunk, Conversation, ChatMessage owned by User A
    owner_uuid = uuid.UUID(user_a_id)
    kb_uuid = uuid.UUID(kb_id)

    doc = Document(
        user_id=owner_uuid,
        knowledge_base_id=kb_uuid,
        filename="secret.pdf",
        storage_path="storage/secret.pdf",
        mime_type="application/pdf",
        file_size_bytes=1024,
        status=DocumentStatus.INDEXED.value,
        page_count=1,
        chunk_count=1,
    )
    db_session.add(doc)
    db_session.flush()

    chunk = DocumentChunk(
        document_id=doc.id,
        user_id=owner_uuid,
        knowledge_base_id=kb_uuid,
        chunk_index=0,
        page_number=1,
        content="Confidential policy text for User A only.",
        token_count=8,
    )
    conv = Conversation(
        user_id=owner_uuid,
        knowledge_base_id=kb_uuid,
        title="Private Question",
    )
    db_session.add_all([chunk, conv])
    db_session.flush()

    msg = ChatMessage(
        conversation_id=conv.id,
        user_id=owner_uuid,
        role=MessageRole.USER.value,
        content="What does the confidential policy say?",
    )
    db_session.add(msg)
    db_session.commit()

    # User A can access all own resources
    assert client.get(f"/api/v1/knowledge-bases/{kb_id}", headers=headers_a).status_code == 200
    assert len(client.get("/api/v1/knowledge-bases", headers=headers_a).json()) == 1
    assert client.get(f"/api/v1/documents/{doc.id}", headers=headers_a).status_code == 200
    assert len(client.get(f"/api/v1/documents/{doc.id}/chunks", headers=headers_a).json()) == 1
    assert client.get(f"/api/v1/conversations/{conv.id}", headers=headers_a).status_code == 200
    messages_a = client.get(
        f"/api/v1/conversations/{conv.id}/messages", headers=headers_a
    )
    assert len(messages_a.json()) == 1

    # User B sees empty lists and 404 on every direct resource ID
    assert client.get("/api/v1/knowledge-bases", headers=headers_b).json() == []
    assert client.get(f"/api/v1/knowledge-bases/{kb_id}", headers=headers_b).status_code == 404

    assert client.get("/api/v1/documents", headers=headers_b).json() == []
    assert client.get(f"/api/v1/documents/{doc.id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/documents/{doc.id}/chunks", headers=headers_b).status_code == 404

    assert client.get("/api/v1/conversations", headers=headers_b).json() == []
    assert client.get(f"/api/v1/conversations/{conv.id}", headers=headers_b).status_code == 404
    messages_b = client.get(
        f"/api/v1/conversations/{conv.id}/messages", headers=headers_b
    )
    assert messages_b.status_code == 404
