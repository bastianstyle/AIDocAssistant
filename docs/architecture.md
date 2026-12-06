# System Architecture

## Overview

AI Document Assistant is structured into cleanly separated layers so ingestion, vector storage, retrieval, LLM inference, and presentation remain independently testable and replaceable.

```mermaid
flowchart LR
    U["Authenticated User (React + Vite)"] -->|JWT Bearer| API["FastAPI API v1 + Rate Limiter"]
    API --> AUTH["Auth Service (Argon2id + PyJWT)"]
    API --> DOC["Document Service (PyMuPDF, python-docx)"]
    API --> KB["Knowledge Base Service"]
    API --> RAG["RAG Service (Grounded Prompt + Citations)"]
    DOC --> CHUNK["Chunking Service (tiktoken)"]
    CHUNK --> EMB["Embedding Service (SentenceTransformers / OpenAI)"]
    EMB --> DB[("PostgreSQL 16 + pgvector")]
    RAG --> RET["Hybrid Retrieval (Vector + Keyword RRF + Reranker)"]
    RET --> DB
    RAG --> LLM["LLM Provider (OpenAI-compatible API)"]
```

## Core Components

1. **Frontend (`frontend/src/`)**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Axios, and `ReadableStream` SSE client.
2. **API & Security (`backend/app/api/`, `backend/app/core/`)**: FastAPI routers (`/api/v1`), sliding-window rate limiter, body size limit middleware, security headers, CORS, and secret-redacting structured logging.
3. **Persistence (`backend/app/models/`, `backend/app/repositories/`, `backend/alembic/`)**: SQLAlchemy 2.0 ORM and Alembic migrations (`0001_initial_schema`, `0002_add_document_pages`) with strict `user_id` + `knowledge_base_id` filtering on every query.
4. **Document & RAG Services (`backend/app/services/`)**:
   - `document_parser.py`: Validates extension, MIME, magic bytes, file size, and extracts normalized text with page metadata (only where reliable).
   - `chunking_service.py`: Token-aware overlapping window splitting (`800` tokens / `150` overlap baseline).
   - `embedding_service.py`: Batch encoding + L2 normalization + vector dimension validation.
   - `retrieval_service.py` + `reranker.py` + `query_rewriter.py`: Hybrid vector + lexical RRF search, reranking, metadata filtering, and conversational follow-up rewriting.
   - `rag_service.py`: Separates system prompt from untrusted `<source>` blocks (XML-escaped) and returns citations verified against stored chunks.
