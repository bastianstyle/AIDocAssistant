"""Service managing knowledge bases, renaming, deletion, and document membership."""

import uuid
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase
from app.repositories.document_repository import DocumentRepository
from app.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.services.document_service import DocumentService


class KnowledgeBaseService:
    """Business logic for user-isolated KnowledgeBase management."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.kb_repo = KnowledgeBaseRepository(db)
        self.doc_repo = DocumentRepository(db)
        self.settings = get_settings()

    def list_knowledge_bases(
        self,
        user_id: uuid.UUID,
    ) -> list[tuple[KnowledgeBase, int]]:
        """List all knowledge bases owned by user with document counts."""
        return self.kb_repo.list_for_user_with_counts(user_id)

    def create_knowledge_base(
        self,
        *,
        user_id: uuid.UUID,
        name: str,
        description: str | None = None,
    ) -> KnowledgeBase:
        """Create a new knowledge base with unique name per user."""
        cleaned_name = name.strip()
        if not cleaned_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Knowledge base name cannot be empty.",
            )
        if self.kb_repo.get_by_name_for_user(cleaned_name, user_id) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A knowledge base with this name already exists.",
            )
        return self.kb_repo.create(
            user_id=user_id,
            name=cleaned_name,
            description=description,
        )

    def get_knowledge_base_detail(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
    ) -> tuple[KnowledgeBase, list[Document]]:
        """Return an owned knowledge base and all documents inside it."""
        kb = self.kb_repo.get_by_id_for_user(knowledge_base_id, user_id)
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found.",
            )
        docs = self.doc_repo.list_for_user(
            user_id,
            knowledge_base_id=knowledge_base_id,
        )
        return kb, docs

    def update_knowledge_base(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        name: str | None = None,
        description: str | None = None,
        update_description: bool = False,
    ) -> tuple[KnowledgeBase, int]:
        """Rename or update description for an owned knowledge base."""
        kb = self.kb_repo.get_by_id_for_user(knowledge_base_id, user_id)
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found.",
            )

        cleaned_name: str | None = None
        if name is not None:
            cleaned_name = name.strip()
            if not cleaned_name:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Knowledge base name cannot be empty.",
                )
            existing = self.kb_repo.get_by_name_for_user(cleaned_name, user_id)
            if existing is not None and existing.id != kb.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A knowledge base with this name already exists.",
                )

        updated = self.kb_repo.update(
            kb,
            name=cleaned_name,
            description=description,
            update_description=update_description,
        )
        doc_count = len(
            self.doc_repo.list_for_user(user_id, knowledge_base_id=updated.id)
        )
        return updated, doc_count

    def delete_knowledge_base(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
    ) -> None:
        """Delete an owned knowledge base and remove stored files for its documents."""
        kb = self.kb_repo.get_by_id_for_user(knowledge_base_id, user_id)
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found.",
            )

        docs = self.doc_repo.list_for_user(
            user_id,
            knowledge_base_id=knowledge_base_id,
        )
        storage_paths = [doc.storage_path for doc in docs]

        self.kb_repo.delete(kb)

        storage_root = Path(self.settings.storage_dir).resolve()
        for raw_path in storage_paths:
            candidate = Path(raw_path)
            resolved = (
                candidate.resolve()
                if candidate.is_absolute()
                else (storage_root / candidate).resolve()
            )
            if resolved.is_relative_to(storage_root) and resolved.exists():
                resolved.unlink()

    def add_document_to_knowledge_base(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> Document:
        """Attach/move an existing owned document (and its chunks) to a knowledge base."""
        kb = self.kb_repo.get_by_id_for_user(knowledge_base_id, user_id)
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found.",
            )
        doc = self.doc_repo.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        return self.doc_repo.move_to_knowledge_base(
            document=doc,
            user_id=user_id,
            target_knowledge_base_id=knowledge_base_id,
        )

    def remove_document_from_knowledge_base(
        self,
        *,
        user_id: uuid.UUID,
        knowledge_base_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> None:
        """Remove a document from an owned knowledge base and delete its stored file."""
        kb = self.kb_repo.get_by_id_for_user(knowledge_base_id, user_id)
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found.",
            )
        doc = self.doc_repo.get_by_id_for_user(document_id, user_id)
        if doc is None or doc.knowledge_base_id != knowledge_base_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found in this knowledge base.",
            )
        DocumentService(self.db).delete_document(
            user_id=user_id,
            document_id=document_id,
        )
