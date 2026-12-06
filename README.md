# AI Document Assistant (RAG System)

Production-oriented **Document Intelligence & Retrieval-Augmented Generation (RAG)** platform built with **FastAPI**, **React + TypeScript**, and **PostgreSQL + pgvector**. Authenticated users upload documents into isolated knowledge bases, ask questions in **English or Indonesian**, and receive evidence-grounded answers with traceable citations.

---

## Key Features

- **Multi-Format Ingestion**: Upload single or multiple `.pdf`, `.docx`, `.txt`, and `.md` files with extension, MIME, magic-byte signature, size, and path-traversal validation.
- **Metadata-Preserving Parsing & Chunking**: Extracts PDF page numbers via `PyMuPDF` (never fabricating page numbers for DOCX/TXT/MD), normalizes text, and splits into configurable overlapping token chunks (`tiktoken`, baseline 800 tokens / 150 overlap).
- **Replaceable AI Providers**: Supports **Sentence Transformers** (`BAAI/bge-m3`) for local embeddings and OpenAI-compatible chat APIs, including OpenAI and Google Gemini.
- **Hybrid Retrieval & Reranking**: Combines dense `pgvector` cosine similarity with lexical/keyword search via **Reciprocal Rank Fusion (RRF)**, deterministic reranking, metadata filters, and conversational follow-up query rewriting.
- **Grounded Q&A & Traceable Citations**: Streams answers via Server-Sent Events (`POST /api/v1/chat/stream`), treats retrieved chunks as untrusted XML-escaped `<source>` context, abstains honestly when evidence is missing, and links every citation to stored `DocumentChunk` records.
- **Multi-Tenant Security & Analytics**: Argon2id password hashing, JWT authentication, strict `user_id` + `knowledge_base_id` repository isolation, rate limiting, request body size limits, secret-redacting logging, and a real database-backed dashboard.

---

## Architecture

```mermaid
flowchart LR
    UI["React + TypeScript + Vite"] -->|JWT Bearer + SSE| API["FastAPI /api/v1"]
    API --> AUTH["Auth (Argon2id + PyJWT)"]
    API --> DOC["Document Ingestion (PyMuPDF, python-docx)"]
    API --> RAG["RAG Orchestrator + Grounded Prompt"]
    DOC --> EMB["Embedding Service"]
    EMB --> DB[("PostgreSQL 16 + pgvector")]
    RAG --> RET["Hybrid Retrieval (Vector + Keyword RRF + Reranker)"]
    RET --> DB
    RAG --> LLM["LLM Provider (OpenAI-compatible API)"]
```

Detailed documentation:
- [System Architecture](docs/architecture.md)
- [API Reference](docs/api.md)
- [Production Deployment & Cloud Sizing](docs/deployment.md)
- [Evaluation Methodology & Actual Results](docs/evaluation.md)
- [Demo Walkthrough](docs/demo.md)

---

## Quick Start

### 1. Configure Environment

```bash
cp .env.example .env
```

Update `JWT_SECRET_KEY` and provider settings in `.env` before deploying. Never commit `.env`.

### 2. Run with Docker Compose (Development)

```bash
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- Swagger / OpenAPI: `http://localhost:8000/docs`
- PostgreSQL + pgvector: `localhost:5432`

For production multi-stage Nginx + multi-worker Uvicorn containers, see [docker-compose.prod.yml](docker-compose.prod.yml) and [Deployment Guide](docs/deployment.md).

### 3. Run Manually (Local Python 3.12 + Node.js 20+)

#### Backend

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### Frontend

```bash
cd frontend
npm install
npm run dev
```

---

## Testing, Linting & Evaluation

```bash
# Backend lint & test suite (38 tests)
cd backend
ruff check app tests alembic
pytest -v

# Frontend tests, typecheck & production build
cd frontend
npm test
npm run typecheck
npm run build

# Reproducible RAG evaluation (writes docs/evaluation_results.json)
python scripts/evaluate_rag.py --provider deterministic
```

---

## Evaluation Summary

Measured on the 10-case EN/ID dataset (`evaluation/dataset.json`) with `top_k=3` in deterministic offline mode ([full report](docs/evaluation.md)):



---

## Application Screenshots

### 1. Dashboard Overview

Displays document statistics, knowledge bases, conversations, vector chunks, recent activities, and system health.

![Dashboard](docs/images/dashboard.png)

### 2. Document Library

Manage PDF, DOCX, TXT, and Markdown documents, monitor indexing status, inspect files, and reindex documents.

![Document Library](docs/images/document-library.png)

### 3. Knowledge Base Management

Create, organize, rename, and manage isolated document collections for RAG retrieval.

![Knowledge Bases](docs/images/knowledge-bases.png)

### 4. Grounded AI Chat

Ask questions using Hybrid Retrieval (Vector Search + Keyword Search) and receive context-grounded answers with traceable source citations.

![AI Chat](docs/images/ai-chat.png)

### 5. Model Configuration

Configure LLM providers, embedding models, chunk size, chunk overlap, and retrieval Top K.

![Model Configuration](docs/images/model-configuration.png)

| Variant | Context Precision | Context Recall | Faithfulness | Answer Relevancy | Citation Correctness | Avg E2E Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Baseline (`vector`, threshold=0.0) | 0.300 | 0.900 | 0.900 | 0.798 | 0.567 | 9.86 ms |
| Hybrid + Rerank (threshold=0.0) | 0.300 | 0.900 | 0.900 | 0.798 | 0.633 | 12.20 ms |
| Hybrid + Rerank (threshold=0.20) | 0.300 | 0.900 | 0.900 | 0.798 | **0.667** | 12.85 ms |
