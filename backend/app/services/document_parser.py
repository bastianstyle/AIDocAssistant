"""Document validation and text extraction parsers (PDF, DOCX, TXT, Markdown)."""

import re
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath, PureWindowsPath

import fitz  # PyMuPDF
from docx import Document as DocxDocument
from docx.opc.exceptions import PackageNotFoundError

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".md": {"text/markdown", "text/plain", "text/x-markdown", "application/octet-stream"},
}

CANONICAL_MIME_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


class DocumentValidationError(ValueError):
    """Raised when an uploaded file fails extension, size, or signature validation."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


class DocumentParseError(Exception):
    """Base error raised when a validated document cannot be parsed."""


class EncryptedDocumentError(DocumentParseError):
    """Raised when a document is password-protected or encrypted."""


class CorruptedDocumentError(DocumentParseError):
    """Raised when a document file is malformed or unreadable."""


class EmptyDocumentError(DocumentParseError):
    """Raised when no extractable text is found in a document."""


@dataclass(frozen=True)
class ValidatedUpload:
    """Sanitized upload metadata and raw bytes."""

    filename: str
    extension: str
    mime_type: str
    file_size_bytes: int
    content: bytes


@dataclass(frozen=True)
class ParsedSegment:
    """Extracted text segment with optional page metadata."""

    page_index: int
    page_number: int | None
    section_title: str | None
    content: str


def sanitize_filename(raw_filename: str | None) -> str:
    """Extract safe basename without path traversal or control characters."""
    if not raw_filename:
        raise DocumentValidationError("Filename is required.")
    # Handle both Windows and POSIX path separators regardless of host OS
    name = PureWindowsPath(raw_filename).name
    name = PurePosixPath(name).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if not name or name in {".", ".."}:
        raise DocumentValidationError("Invalid filename.")
    return name[:255]


def normalize_extracted_text(text: str) -> str:
    """Normalize whitespace and strip null/control bytes while preserving paragraphs."""
    cleaned = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    # Collapse runs of spaces/tabs inside lines while keeping line breaks
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.split("\n")]
    collapsed = "\n".join(lines)
    collapsed = re.sub(r"\n{3,}", "\n\n", collapsed)
    return collapsed.strip()


def validate_upload_file(
    *,
    raw_filename: str | None,
    content_type: str | None,
    data: bytes,
    max_size_bytes: int,
) -> ValidatedUpload:
    """Validate extension, file size, MIME type, and file header/content."""
    filename = sanitize_filename(raw_filename)
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS.keys()))
        raise DocumentValidationError(
            f"Unsupported file extension '{extension or '(none)'}'. Allowed: {allowed}.",
            status_code=415,
        )

    if len(data) == 0:
        raise DocumentValidationError(
            f"File '{filename}' is empty (0 bytes).",
            status_code=400,
        )

    if len(data) > max_size_bytes:
        max_mb = round(max_size_bytes / (1024 * 1024), 2)
        raise DocumentValidationError(
            f"File '{filename}' exceeds the maximum allowed size of {max_mb} MB.",
            status_code=413,
        )

    if content_type:
        normalized_mime = content_type.split(";")[0].strip().lower()
        allowed_mimes = ALLOWED_EXTENSIONS[extension]
        if normalized_mime and normalized_mime not in allowed_mimes:
            raise DocumentValidationError(
                f"MIME type '{normalized_mime}' is not valid for '{extension}' files.",
                status_code=415,
            )

    _validate_magic_signature(filename, extension, data)

    return ValidatedUpload(
        filename=filename,
        extension=extension,
        mime_type=CANONICAL_MIME_TYPES[extension],
        file_size_bytes=len(data),
        content=data,
    )


def _validate_magic_signature(filename: str, extension: str, data: bytes) -> None:
    """Verify file header matches declared extension."""
    if extension == ".pdf":
        if b"%PDF-" not in data[:1024]:
            raise DocumentValidationError(
                f"File '{filename}' does not have a valid PDF signature.",
                status_code=400,
            )
    elif extension == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            raise DocumentValidationError(
                f"File '{filename}' does not have a valid DOCX archive signature.",
                status_code=400,
            )
    elif extension in {".txt", ".md"}:
        if b"\x00" in data[:8192]:
            raise DocumentValidationError(
                f"File '{filename}' appears to contain binary data, not plain text.",
                status_code=400,
            )
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            try:
                data.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise DocumentValidationError(
                    f"File '{filename}' is not valid readable text.",
                    status_code=400,
                ) from exc


def parse_document_bytes(
    *,
    extension: str,
    data: bytes,
) -> tuple[list[ParsedSegment], int | None]:
    """Extract normalized text segments and optional page count from file bytes."""
    ext = extension.lower()
    if ext == ".pdf":
        return _parse_pdf(data)
    if ext == ".docx":
        return _parse_docx(data)
    if ext == ".md":
        return _parse_text(data, is_markdown=True)
    if ext == ".txt":
        return _parse_text(data, is_markdown=False)
    raise DocumentParseError(f"Unsupported extension for parsing: {ext}")


def _parse_pdf(data: bytes) -> tuple[list[ParsedSegment], int]:
    """Extract per-page text from PDF bytes using PyMuPDF."""
    try:
        pdf_doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise CorruptedDocumentError(
            "Unable to open PDF file. The file may be corrupted."
        ) from exc

    try:
        if pdf_doc.needs_pass or pdf_doc.is_encrypted:
            raise EncryptedDocumentError(
                "PDF file is encrypted or password-protected and cannot be indexed."
            )

        total_pages = pdf_doc.page_count
        segments: list[ParsedSegment] = []
        for idx in range(total_pages):
            page = pdf_doc.load_page(idx)
            raw_text = page.get_text("text")
            normalized = normalize_extracted_text(raw_text)
            if normalized:
                segments.append(
                    ParsedSegment(
                        page_index=idx,
                        page_number=idx + 1,
                        section_title=None,
                        content=normalized,
                    )
                )

        if not segments:
            raise EmptyDocumentError(
                "No extractable text was found in this PDF "
                "(it may be empty or contain only scanned images)."
            )
        return segments, total_pages
    finally:
        pdf_doc.close()


def _parse_docx(data: bytes) -> tuple[list[ParsedSegment], None]:
    """Extract text from DOCX bytes using python-docx without fabricating page numbers."""
    try:
        with zipfile.ZipFile(BytesIO(data)) as zf:
            if "word/document.xml" not in zf.namelist():
                raise CorruptedDocumentError(
                    "Invalid DOCX structure: missing word/document.xml."
                )
        doc = DocxDocument(BytesIO(data))
    except CorruptedDocumentError:
        raise
    except (zipfile.BadZipFile, PackageNotFoundError, Exception) as exc:
        raise CorruptedDocumentError(
            "Unable to parse DOCX file. The file may be corrupted or encrypted."
        ) from exc

    parts: list[str] = []
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)

    for table in doc.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    normalized = normalize_extracted_text("\n\n".join(parts))
    if not normalized:
        raise EmptyDocumentError("DOCX file contains no extractable text.")

    return [
        ParsedSegment(
            page_index=0,
            page_number=None,
            section_title=None,
            content=normalized,
        )
    ], None


def _parse_text(data: bytes, *, is_markdown: bool) -> tuple[list[ParsedSegment], None]:
    """Extract normalized text from TXT or Markdown bytes."""
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = data.decode("latin-1")

    normalized = normalize_extracted_text(decoded)
    if not normalized:
        kind = "Markdown" if is_markdown else "text"
        raise EmptyDocumentError(f"Uploaded {kind} file contains no readable text.")

    section_title: str | None = None
    if is_markdown:
        for line in normalized.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
                if heading:
                    section_title = heading[:255]
                break

    return [
        ParsedSegment(
            page_index=0,
            page_number=None,
            section_title=section_title,
            content=normalized,
        )
    ], None
