"""Document management, secure storage, parsing, chunking, and vector indexing."""

import logging
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document import Document, DocumentPage, DocumentStatus
from app.repositories.document_repository import DocumentRepository
from app.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.services.chunking_service import ChunkingService, ChunkInputSegment
from app.services.document_parser import (
    DocumentParseError,
    DocumentValidationError,
    parse_document_bytes,
    validate_upload_file,
)
from app.services.embedding_service import EmbeddingError, EmbeddingService

logger = logging.getLogger(__name__)


class DocumentService:
    """Service coordinating secure file uploads, text extraction, chunking, and embedding."""

    def __init__(
        self,
        db: Session,
        embedding_service: EmbeddingService | None = None,
    ) -> None:
        self.db = db
        self.doc_repo = DocumentRepository(db)
        self.kb_repo = KnowledgeBaseRepository(db)
        self.settings = get_settings()
        self.embedding_service = embedding_service
        self.chunking_service = ChunkingService(
            chunk_size_tokens=self.settings.chunk_size_tokens,
            chunk_overlap_tokens=self.settings.chunk_overlap_tokens,
        )

    def _get_storage_root(self) -> Path:
        root = Path(self.settings.storage_dir).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    def _build_safe_storage_path(
        self,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
        extension: str,
    ) -> Path:
        root = self._get_storage_root()
        user_dir = (root / str(user_id)).resolve()
        if not user_dir.is_relative_to(root):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid storage directory path.",
            )
        user_dir.mkdir(parents=True, exist_ok=True)
        target = (user_dir / f"{document_id}{extension}").resolve()
        if not target.is_relative_to(user_dir):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsafe file storage path.",
            )
        return target

    def _resolve_existing_storage_path(self, stored_path: str) -> Path:
        root = self._get_storage_root()
        candidate = Path(stored_path)
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (root / candidate).resolve()
        )
        if not resolved.is_relative_to(root):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsafe stored file path reference.",
            )
        return resolved

    async def upload_documents(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        files: list[UploadFile],
    ) -> list[Document]:
        """Validate, store, parse, chunk, and index one or more uploaded documents."""
        if not files:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one file must be provided.",
            )

        kb = self.kb_repo.get_by_id_for_user(knowledge_base_id, user_id)
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found.",
            )

        max_size_bytes = self.settings.max_upload_size_mb * 1024 * 1024
        validated_items = []
        for upload in files:
            raw_bytes = await upload.read()
            try:
                validated = validate_upload_file(
                    raw_filename=upload.filename,
                    content_type=upload.content_type,
                    data=raw_bytes,
                    max_size_bytes=max_size_bytes,
                )
            except DocumentValidationError as exc:
                raise HTTPException(
                    status_code=exc.status_code,
                    detail=str(exc),
                ) from exc
            validated_items.append(validated)

        created_docs: list[Document] = []
        storage_root = self._get_storage_root()

        for item in validated_items:
            doc_id = uuid.uuid4()
            file_path = self._build_safe_storage_path(
                user_id=user_id,
                document_id=doc_id,
                extension=item.extension,
            )
            file_path.write_bytes(item.content)
            relative_storage = str(file_path.relative_to(storage_root))

            doc = self.doc_repo.create(
                document_id=doc_id,
                user_id=user_id,
                knowledge_base_id=knowledge_base_id,
                filename=item.filename,
                storage_path=relative_storage,
                mime_type=item.mime_type,
                file_size_bytes=item.file_size_bytes,
                status=DocumentStatus.UPLOADED.value,
            )
            processed_doc = self._parse_and_index(
                document=doc,
                extension=item.extension,
                raw_bytes=item.content,
            )
            created_docs.append(processed_doc)

        return created_docs

    def _parse_and_index(
        self,
        *,
        document: Document,
        extension: str,
        raw_bytes: bytes,
    ) -> Document:
        """Extract pages, chunk text, generate embeddings, and persist vectors."""
        document = self.doc_repo.update_state(
            document,
            status=DocumentStatus.PROCESSING.value,
            error_message=None,
        )
        try:
            segments, page_count = parse_document_bytes(
                extension=extension,
                data=raw_bytes,
            )
            page_dicts: list[dict[str, object]] = [
                {
                    "page_index": seg.page_index,
                    "page_number": seg.page_number,
                    "section_title": seg.section_title,
                    "content": seg.content,
                }
                for seg in segments
            ]
            self.doc_repo.replace_pages(
                document_id=document.id,
                user_id=document.user_id,
                pages=page_dicts,
            )

            chunk_inputs = [
                ChunkInputSegment(
                    page_number=seg.page_number,
                    section_title=seg.section_title,
                    content=seg.content,
                )
                for seg in segments
            ]
            chunks = self.chunking_service.chunk_segments(
                document_id=document.id,
                knowledge_base_id=document.knowledge_base_id,
                user_id=document.user_id,
                filename=document.filename,
                segments=chunk_inputs,
            )
            if not chunks:
                raise DocumentParseError(
                    "No non-empty text chunks could be created from this document."
                )

            if self.embedding_service is not None:
                expected_dim = self.settings.embedding_dimension
                if self.embedding_service.dimension != expected_dim:
                    raise EmbeddingError(
                        f"Configured vector column dimension ({expected_dim}) does not match "
                        f"embedding provider dimension ({self.embedding_service.dimension})."
                    )
                embeddings = self.embedding_service.embed_documents(
                    [c.content for c in chunks]
                )
                self.doc_repo.replace_chunks(
                    document_id=document.id,
                    user_id=document.user_id,
                    chunks=chunks,
                    embeddings=embeddings,
                    embedding_model=self.embedding_service.model_identifier,
                )

            return self.doc_repo.update_state(
                document,
                status=DocumentStatus.INDEXED.value,
                error_message=None,
                page_count=page_count,
                chunk_count=len(chunks),
            )
        except (DocumentParseError, EmbeddingError) as exc:
            logger.warning(
                "Document %s ingestion failed: %s",
                document.id,
                str(exc),
            )
            self.doc_repo.replace_pages(
                document_id=document.id,
                user_id=document.user_id,
                pages=[],
            )
            self.doc_repo.replace_chunks(
                document_id=document.id,
                user_id=document.user_id,
                chunks=[],
                embeddings=[],
                embedding_model="",
            )
            return self.doc_repo.update_state(
                document,
                status=DocumentStatus.FAILED.value,
                error_message=str(exc),
                page_count=None,
                chunk_count=0,
            )

    def get_document_content(
        self,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> tuple[Document, list[DocumentPage]]:
        """Return owned document and its extracted pages."""
        doc = self.doc_repo.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        pages = self.doc_repo.list_pages_for_user(document_id, user_id)
        return doc, pages

    def reindex_document(
        self,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> Document:
        """Re-read stored file bytes and re-run extraction, chunking, and embedding."""
        doc = self.doc_repo.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )

        file_path = self._resolve_existing_storage_path(doc.storage_path)
        if not file_path.exists():
            return self.doc_repo.update_state(
                doc,
                status=DocumentStatus.FAILED.value,
                error_message="Stored source file is missing from disk.",
                page_count=None,
                chunk_count=0,
            )

        raw_bytes = file_path.read_bytes()
        extension = Path(doc.filename).suffix.lower()
        return self._parse_and_index(
            document=doc,
            extension=extension,
            raw_bytes=raw_bytes,
        )

    def delete_document(
        self,
        *,
        user_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> None:
        """Delete an owned document record and remove its stored file."""
        doc = self.doc_repo.delete_for_user(document_id, user_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )

        file_path = self._resolve_existing_storage_path(doc.storage_path)
        if file_path.exists():
            file_path.unlink()
