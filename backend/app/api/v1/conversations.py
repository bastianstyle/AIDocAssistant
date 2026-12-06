"""Protected, user-isolated Conversation endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.repositories.conversation_repository import ConversationRepository
from app.schemas.resources import ChatMessageResponse, ConversationResponse

router = APIRouter(prefix="/conversations", tags=["Conversations"])


@router.get(
    "",
    response_model=list[ConversationResponse],
    summary="List authenticated user's conversations",
)
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    """Return only conversations owned by the authenticated user."""
    items = ConversationRepository(db).list_for_user(current_user.id)
    return [ConversationResponse.model_validate(item) for item in items]


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Get conversation metadata",
)
def get_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Return conversation metadata if owned by the authenticated user."""
    conv = ConversationRepository(db).get_by_id_for_user(
        conversation_id,
        current_user.id,
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    return ConversationResponse.model_validate(conv)


@router.get(
    "/{conversation_id}/messages",
    response_model=list[ChatMessageResponse],
    summary="List messages in an owned conversation",
)
def list_conversation_messages(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ChatMessageResponse]:
    """Return messages for a conversation only if owned by the authenticated user."""
    repo = ConversationRepository(db)
    conv = repo.get_by_id_for_user(conversation_id, current_user.id)
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    messages = repo.list_messages_for_user(conversation_id, current_user.id)
    return [ChatMessageResponse.model_validate(msg) for msg in messages]


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an owned conversation",
)
def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a conversation and its messages if owned by the authenticated user."""
    deleted = ConversationRepository(db).delete_for_user(
        conversation_id,
        current_user.id,
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
