"""Grounded RAG question-answering endpoints (standard and SSE streaming)."""

import json
from collections.abc import Iterator
from dataclasses import asdict

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_embedding_service, get_llm_provider
from app.core.database import get_db
from app.core.rate_limit import rate_limit_chat
from app.models.user import User
from app.repositories.document_repository import RetrievalFilters
from app.schemas.chat import ChatRequest, ChatResponse, CitationResponse
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMProvider
from app.services.rag_service import RAGService

router = APIRouter(prefix="/chat", tags=["Chat"])


def _to_repo_filters(payload: ChatRequest) -> RetrievalFilters | None:
    if payload.filters is None:
        return None
    return RetrievalFilters(
        document_ids=payload.filters.document_ids,
        filename_contains=payload.filters.filename_contains,
        page_number=payload.filters.page_number,
    )


@router.post(
    "",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Ask a question grounded in an authorized knowledge base",
    dependencies=[Depends(rate_limit_chat)],
)
def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    llm_provider: LLMProvider = Depends(get_llm_provider),
) -> ChatResponse:
    """Retrieve relevant chunks, generate a grounded answer, and return citations."""
    rag_service = RAGService(
        db,
        embedding_service=embedding_service,
        llm_provider=llm_provider,
    )
    result = rag_service.answer_question(
        user_id=current_user.id,
        knowledge_base_id=payload.knowledge_base_id,
        question=payload.question,
        conversation_id=payload.conversation_id,
        top_k=payload.top_k,
        retrieval_mode=payload.retrieval_mode,
        filters=_to_repo_filters(payload),
    )
    return ChatResponse(
        conversation_id=result.conversation_id,
        message_id=result.message_id,
        answer=result.answer,
        citations=[CitationResponse(**asdict(c)) for c in result.citations],
        model_name=result.model_name,
        insufficient_evidence=result.insufficient_evidence,
        retrieval_mode=result.retrieval_mode,
        rewritten_query=result.rewritten_query,
    )


@router.post(
    "/stream",
    status_code=status.HTTP_200_OK,
    summary="Stream a grounded RAG answer via Server-Sent Events",
    dependencies=[Depends(rate_limit_chat)],
)
def chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    llm_provider: LLMProvider = Depends(get_llm_provider),
) -> StreamingResponse:
    """Stream grounded answer deltas and verified citations over SSE."""
    rag_service = RAGService(
        db,
        embedding_service=embedding_service,
        llm_provider=llm_provider,
    )
    event_iter = rag_service.stream_answer_question(
        user_id=current_user.id,
        knowledge_base_id=payload.knowledge_base_id,
        question=payload.question,
        conversation_id=payload.conversation_id,
        top_k=payload.top_k,
        retrieval_mode=payload.retrieval_mode,
        filters=_to_repo_filters(payload),
    )

    # Consume the first event eagerly so HTTP 400/404 validation errors raise cleanly
    first_event = next(event_iter)

    def sse_generator() -> Iterator[str]:
        yield (
            f"event: {first_event['event']}\n"
            f"data: {json.dumps(first_event['data'])}\n\n"
        )
        for item in event_iter:
            yield (
                f"event: {item['event']}\n"
                f"data: {json.dumps(item['data'])}\n\n"
            )

    return StreamingResponse(
        sse_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
