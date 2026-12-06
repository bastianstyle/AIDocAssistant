"""Protected, user-isolated Knowledge Base management endpoints."""

import uuid

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_embedding_service
from app.core.database import get_db
from app.core.rate_limit import rate_limit_upload
from app.models.user import User
from app.schemas.resources import (
    DocumentResponse,
    KnowledgeBaseAttachDocumentRequest,
    KnowledgeBaseCreate,
    KnowledgeBaseDetailResponse,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
)
from app.services.document_service import DocumentService
from app.services.embedding_service import EmbeddingService
from app.services.knowledge_base_service import KnowledgeBaseService

router = APIRouter(prefix="/knowledge-bases", tags=["Knowledge Bases"])


def _to_kb_response(kb: object, document_count: int) -> KnowledgeBaseResponse:
    base = KnowledgeBaseResponse.model_validate(kb)
    return base.model_copy(update={"document_count": document_count})


@router.get(
    "",
    response_model=list[KnowledgeBaseResponse],
    summary="List authenticated user's knowledge bases",
)
def list_knowledge_bases(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[KnowledgeBaseResponse]:
    """Return only knowledge bases owned by the authenticated user."""
    items = KnowledgeBaseService(db).list_knowledge_bases(current_user.id)
    return [_to_kb_response(kb, count) for kb, count in items]


@router.post(
    "",
    response_model=KnowledgeBaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a knowledge base",
)
def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeBaseResponse:
    """Create a knowledge base owned by the authenticated user."""
    kb = KnowledgeBaseService(db).create_knowledge_base(
        user_id=current_user.id,
        name=payload.name,
        description=payload.description,
    )
    return _to_kb_response(kb, 0)


@router.get(
    "/{knowledge_base_id}",
    response_model=KnowledgeBaseDetailResponse,
    summary="View a knowledge base and its documents",
)
def get_knowledge_base(
    knowledge_base_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeBaseDetailResponse:
    """Fetch a knowledge base and its documents if owned by the user."""
    kb, docs = KnowledgeBaseService(db).get_knowledge_base_detail(
        user_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    return KnowledgeBaseDetailResponse(
        knowledge_base=_to_kb_response(kb, len(docs)),
        documents=[DocumentResponse.model_validate(doc) for doc in docs],
    )


@router.patch(
    "/{knowledge_base_id}",
    response_model=KnowledgeBaseResponse,
    summary="Rename or update a knowledge base",
)
def update_knowledge_base(
    knowledge_base_id: uuid.UUID,
    payload: KnowledgeBaseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeBaseResponse:
    """Rename or update description for an owned knowledge base."""
    kb, doc_count = KnowledgeBaseService(db).update_knowledge_base(
        user_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
        name=payload.name,
        description=payload.description,
        update_description="description" in payload.model_fields_set,
    )
    return _to_kb_response(kb, doc_count)


@router.delete(
    "/{knowledge_base_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a knowledge base",
)
def delete_knowledge_base(
    knowledge_base_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete an owned knowledge base along with its documents and stored files."""
    KnowledgeBaseService(db).delete_knowledge_base(
        user_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
    )


@router.post(
    "/{knowledge_base_id}/documents",
    response_model=DocumentResponse,
    summary="Add/assign an existing owned document to this knowledge base",
)
def add_existing_document_to_knowledge_base(
    knowledge_base_id: uuid.UUID,
    payload: KnowledgeBaseAttachDocumentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Move an existing owned document and its indexed chunks to this knowledge base."""
    doc = KnowledgeBaseService(db).add_document_to_knowledge_base(
        user_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
        document_id=payload.document_id,
    )
    return DocumentResponse.model_validate(doc)


@router.post(
    "/{knowledge_base_id}/documents/upload",
    response_model=list[DocumentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index documents directly into this knowledge base",
    dependencies=[Depends(rate_limit_upload)],
)
async def upload_documents_to_knowledge_base(
    knowledge_base_id: uuid.UUID,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> list[DocumentResponse]:
    """Upload one or more files directly into the selected knowledge base."""
    docs = await DocumentService(db, embedding_service=embedding_service).upload_documents(
        user_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
        files=files,
    )
    return [DocumentResponse.model_validate(doc) for doc in docs]


@router.delete(
    "/{knowledge_base_id}/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a document from this knowledge base",
)
def remove_document_from_knowledge_base(
    knowledge_base_id: uuid.UUID,
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Remove an owned document from the knowledge base and delete its stored file."""
    KnowledgeBaseService(db).remove_document_from_knowledge_base(
        user_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
        document_id=document_id,
    )
