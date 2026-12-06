"""Protected, user-isolated Document management and ingestion endpoints."""

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_embedding_service
from app.core.database import get_db
from app.core.rate_limit import rate_limit_upload
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.schemas.resources import (
    DocumentChunkResponse,
    DocumentContentResponse,
    DocumentPageResponse,
    DocumentResponse,
)
from app.services.document_service import DocumentService
from app.services.embedding_service import EmbeddingService

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post(
    "/upload",
    response_model=list[DocumentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Upload and parse one or more documents",
    dependencies=[Depends(rate_limit_upload)],
)
async def upload_documents(
    knowledge_base_id: uuid.UUID = Form(...),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> list[DocumentResponse]:
    """Validate, store securely, parse, chunk, and index uploaded documents."""
    docs = await DocumentService(db, embedding_service=embedding_service).upload_documents(
        user_id=current_user.id,
        knowledge_base_id=knowledge_base_id,
        files=files,
    )
    return [DocumentResponse.model_validate(doc) for doc in docs]


@router.get(
    "",
    response_model=list[DocumentResponse],
    summary="List authenticated user's documents",
)
def list_documents(
    knowledge_base_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    """Return only documents owned by the authenticated user."""
    docs = DocumentRepository(db).list_for_user(
        current_user.id,
        knowledge_base_id=knowledge_base_id,
    )
    return [DocumentResponse.model_validate(doc) for doc in docs]


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get document details",
)
def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Return document details if owned by the authenticated user."""
    doc = DocumentRepository(db).get_by_id_for_user(document_id, current_user.id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return DocumentResponse.model_validate(doc)


@router.get(
    "/{document_id}/content",
    response_model=DocumentContentResponse,
    summary="Inspect extracted text and page metadata for a document",
)
def get_document_content(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentContentResponse:
    """Return extracted page segments and metadata for an owned document."""
    doc, pages = DocumentService(db).get_document_content(
        user_id=current_user.id,
        document_id=document_id,
    )
    return DocumentContentResponse(
        document=DocumentResponse.model_validate(doc),
        pages=[DocumentPageResponse.model_validate(page) for page in pages],
    )


@router.post(
    "/{document_id}/reindex",
    response_model=DocumentResponse,
    summary="Re-parse and re-index an owned document",
)
def reindex_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> DocumentResponse:
    """Re-run document extraction, chunking, and embedding for an owned document."""
    doc = DocumentService(db, embedding_service=embedding_service).reindex_document(
        user_id=current_user.id,
        document_id=document_id,
    )
    return DocumentResponse.model_validate(doc)


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an owned document",
)
def delete_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete an owned document record, extracted pages, chunks, and stored file."""
    DocumentService(db).delete_document(
        user_id=current_user.id,
        document_id=document_id,
    )


@router.get(
    "/{document_id}/chunks",
    response_model=list[DocumentChunkResponse],
    summary="List chunks for an owned document",
)
def list_document_chunks(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentChunkResponse]:
    """Return chunks for a document only if owned by the authenticated user."""
    repo = DocumentRepository(db)
    doc = repo.get_by_id_for_user(document_id, current_user.id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    chunks = repo.list_chunks_for_user(document_id, current_user.id)
    return [DocumentChunkResponse.model_validate(chunk) for chunk in chunks]
