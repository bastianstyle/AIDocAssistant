"""Tests for document upload, validation, parsing, reindex, deletion, and isolation."""

from io import BytesIO
from pathlib import Path

import fitz
import pytest
from app.core.config import get_settings
from app.services.document_parser import DocumentValidationError, validate_upload_file
from docx import Document as DocxDocument
from fastapi.testclient import TestClient


def _build_pdf_bytes(pages: list[str], *, encrypt: bool = False) -> bytes:
    """Create a real in-memory PDF document using PyMuPDF."""
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    if encrypt:
        return doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw="secret123",
            owner_pw="owner123",
        )
    return doc.tobytes()


def _build_docx_bytes(paragraphs: list[str]) -> bytes:
    """Create a real in-memory DOCX document using python-docx."""
    doc = DocxDocument()
    for text in paragraphs:
        doc.add_paragraph(text)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _auth_headers_and_kb(
    client: TestClient,
    *,
    email: str,
    kb_name: str,
) -> tuple[dict[str, str], str]:
    """Register, login, and create a knowledge base for a test user."""
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Doc Tester", "password": "Password123!"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    kb = client.post(
        "/api/v1/knowledge-bases",
        json={"name": kb_name, "description": "Test KB"},
        headers=headers,
    )
    assert kb.status_code == 201
    return headers, kb.json()["id"]


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect STORAGE_DIR to a temporary directory for each test."""
    settings = get_settings()
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
    return tmp_path


def test_upload_and_parse_pdf_docx_txt_markdown(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Supported PDF, DOCX, TXT, and MD files upload, parse, and preserve metadata."""
    headers, kb_id = _auth_headers_and_kb(
        client, email="parser@example.com", kb_name="Docs KB"
    )

    pdf_bytes = _build_pdf_bytes(
        ["Page one introduces RAG architecture.", "Page two explains citations."]
    )
    docx_bytes = _build_docx_bytes(
        ["Quarterly policy update.", "All employees must review section 3."]
    )
    txt_bytes = b"Plain text notes about FastAPI and pgvector."
    md_bytes = b"# Architecture Guide\n\nMarkdown content with **grounding**."

    res = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[
            ("files", ("guide.pdf", pdf_bytes, "application/pdf")),
            (
                "files",
                (
                    "policy.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
            ),
            ("files", ("notes.txt", txt_bytes, "text/plain")),
            ("files", ("README.md", md_bytes, "text/markdown")),
        ],
        headers=headers,
    )
    assert res.status_code == 201, res.text
    docs = res.json()
    assert len(docs) == 4
    by_name = {d["filename"]: d for d in docs}

    # PDF has reliable page numbers
    pdf_doc = by_name["guide.pdf"]
    assert pdf_doc["status"] == "indexed"
    assert pdf_doc["page_count"] == 2
    pdf_content = client.get(
        f"/api/v1/documents/{pdf_doc['id']}/content",
        headers=headers,
    )
    assert pdf_content.status_code == 200
    pdf_pages = pdf_content.json()["pages"]
    assert [p["page_number"] for p in pdf_pages] == [1, 2]
    assert "RAG architecture" in pdf_pages[0]["content"]
    assert "citations" in pdf_pages[1]["content"]

    # DOCX must NOT fabricate page numbers
    docx_doc = by_name["policy.docx"]
    assert docx_doc["status"] == "indexed"
    assert docx_doc["page_count"] is None
    docx_content = client.get(
        f"/api/v1/documents/{docx_doc['id']}/content",
        headers=headers,
    ).json()
    assert docx_content["pages"][0]["page_number"] is None
    assert "Quarterly policy update." in docx_content["pages"][0]["content"]

    # Markdown extracts heading section_title
    md_doc = by_name["README.md"]
    assert md_doc["status"] == "indexed"
    md_content = client.get(
        f"/api/v1/documents/{md_doc['id']}/content",
        headers=headers,
    ).json()
    assert md_content["pages"][0]["section_title"] == "Architecture Guide"

    # TXT parses cleanly
    assert by_name["notes.txt"]["status"] == "indexed"

    # Stored files reside strictly inside isolated_storage
    stored_files = list(isolated_storage.rglob("*"))
    assert len([p for p in stored_files if p.is_file()]) == 4


def test_upload_validation_errors(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Unsupported, empty, fake-signature, and oversized files are rejected cleanly."""
    headers, kb_id = _auth_headers_and_kb(
        client, email="validator@example.com", kb_name="Validation KB"
    )

    # Unsupported extension
    bad_ext = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[("files", ("script.exe", b"MZ...", "application/octet-stream"))],
        headers=headers,
    )
    assert bad_ext.status_code == 415

    # Empty file
    empty = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[("files", ("empty.txt", b"", "text/plain"))],
        headers=headers,
    )
    assert empty.status_code == 400
    assert "empty" in empty.json()["detail"].lower()

    # Fake PDF signature
    fake_pdf = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[("files", ("fake.pdf", b"NOT_A_PDF_HEADER", "application/pdf"))],
        headers=headers,
    )
    assert fake_pdf.status_code == 400

    # Size limit unit validation
    with pytest.raises(DocumentValidationError) as exc_info:
        validate_upload_file(
            raw_filename="big.txt",
            content_type="text/plain",
            data=b"a" * 2048,
            max_size_bytes=1024,
        )
    assert exc_info.value.status_code == 413

    # Path traversal filename is stripped to basename
    traversal = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[("files", ("../../etc/notes.txt", b"Safe content", "text/plain"))],
        headers=headers,
    )
    assert traversal.status_code == 201
    assert traversal.json()[0]["filename"] == "notes.txt"


def test_encrypted_and_corrupted_files_fail_without_corrupting_state(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Encrypted and corrupted PDFs transition cleanly to failed state with clear errors."""
    headers, kb_id = _auth_headers_and_kb(
        client, email="failures@example.com", kb_name="Failure KB"
    )

    encrypted_pdf = _build_pdf_bytes(["Secret text"], encrypt=True)
    corrupted_pdf = b"%PDF-1.4\n%%corrupted-binary-payload-without-xref"

    res = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_id},
        files=[
            ("files", ("locked.pdf", encrypted_pdf, "application/pdf")),
            ("files", ("broken.pdf", corrupted_pdf, "application/pdf")),
        ],
        headers=headers,
    )
    assert res.status_code == 201
    docs = {d["filename"]: d for d in res.json()}

    assert docs["locked.pdf"]["status"] == "failed"
    assert "encrypted" in docs["locked.pdf"]["error_message"].lower()

    assert docs["broken.pdf"]["status"] == "failed"
    assert docs["broken.pdf"]["error_message"]

    # Content endpoint returns empty pages without crashing
    content = client.get(
        f"/api/v1/documents/{docs['locked.pdf']['id']}/content",
        headers=headers,
    )
    assert content.status_code == 200
    assert content.json()["pages"] == []


def test_reindex_delete_and_cross_user_isolation(
    client: TestClient,
    isolated_storage: Path,
) -> None:
    """Users can reindex and delete own documents, while other users get 404."""
    headers_a, kb_a = _auth_headers_and_kb(
        client, email="owner@example.com", kb_name="Owner KB"
    )
    headers_b, _ = _auth_headers_and_kb(
        client, email="other@example.com", kb_name="Other KB"
    )

    upload = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_a},
        files=[("files", ("manual.txt", b"Original manual text", "text/plain"))],
        headers=headers_a,
    )
    assert upload.status_code == 201
    doc_id = upload.json()[0]["id"]

    # User B cannot upload into User A's KB, inspect, reindex, or delete
    cross_upload = client.post(
        "/api/v1/documents/upload",
        data={"knowledge_base_id": kb_a},
        files=[("files", ("hack.txt", b"Unauthorized", "text/plain"))],
        headers=headers_b,
    )
    assert cross_upload.status_code == 404
    assert (
        client.get(f"/api/v1/documents/{doc_id}/content", headers=headers_b).status_code
        == 404
    )
    assert (
        client.post(f"/api/v1/documents/{doc_id}/reindex", headers=headers_b).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/documents/{doc_id}", headers=headers_b).status_code
        == 404
    )

    # Owner can reindex
    reindex = client.post(f"/api/v1/documents/{doc_id}/reindex", headers=headers_a)
    assert reindex.status_code == 200
    assert reindex.json()["status"] == "indexed"

    # Owner can delete and stored file is removed
    assert len([p for p in isolated_storage.rglob("*") if p.is_file()]) == 1
    delete_res = client.delete(f"/api/v1/documents/{doc_id}", headers=headers_a)
    assert delete_res.status_code == 204
    assert len([p for p in isolated_storage.rglob("*") if p.is_file()]) == 0
    assert (
        client.get(f"/api/v1/documents/{doc_id}", headers=headers_a).status_code == 404
    )
