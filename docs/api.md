# API Reference (`/api/v1`)

Base URL (local default): `http://localhost:8000/api/v1`  
Interactive OpenAPI docs: `http://localhost:8000/docs`

All endpoints except `/health`, `/health/database`, `/auth/register`, and `/auth/login` require an `Authorization: Bearer <jwt>` header.

## Health

| Method | Path | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/health` | No | Service liveness check (`200 OK`). |
| `GET` | `/api/v1/health/database` | No | PostgreSQL connectivity & `pgvector` extension check (`200` or `503`). |

## Authentication

| Method | Path | Rate Limit | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/auth/register` | 30/min | Register user (`email`, `full_name`, `password >= 8 chars`). Returns `201`. |
| `POST` | `/api/v1/auth/login` | 30/min | Authenticate and receive JWT `access_token` (`200`). |
| `GET` | `/api/v1/auth/me` | — | Return current authenticated user profile. |

## Knowledge Bases

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/knowledge-bases` | List user's knowledge bases with real document counts. |
| `POST` | `/api/v1/knowledge-bases` | Create a knowledge base (`name`, optional `description`). |
| `GET` | `/api/v1/knowledge-bases/{id}` | View knowledge base details and contained documents. |
| `PATCH` | `/api/v1/knowledge-bases/{id}` | Rename or update description. |
| `DELETE` | `/api/v1/knowledge-bases/{id}` | Delete knowledge base, cascaded records, and stored files. |
| `POST` | `/api/v1/knowledge-bases/{id}/documents` | Move an existing owned document (and its chunks) into this KB. |
| `POST` | `/api/v1/knowledge-bases/{id}/documents/upload` | Upload & index files directly into this KB. |
| `DELETE` | `/api/v1/knowledge-bases/{id}/documents/{doc_id}` | Remove document from KB and delete stored file. |

## Documents

| Method | Path | Rate Limit | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/documents/upload` | 20/min | Multipart upload (`knowledge_base_id`, `files[]`) for `.pdf`, `.docx`, `.txt`, `.md`. |
| `GET` | `/api/v1/documents` | — | List user's documents (optional `?knowledge_base_id=`). |
| `GET` | `/api/v1/documents/{id}` | — | Get document metadata and processing status (`uploaded`, `processing`, `indexed`, `failed`). |
| `GET` | `/api/v1/documents/{id}/content` | — | Inspect extracted pages/segments and page metadata. |
| `GET` | `/api/v1/documents/{id}/chunks` | — | List indexed chunks for an owned document. |
| `POST` | `/api/v1/documents/{id}/reindex` | — | Re-parse, re-chunk, and re-embed an owned document. |
| `DELETE` | `/api/v1/documents/{id}` | — | Delete document record and stored file (`204`). |

## RAG Chat & Conversations

| Method | Path | Rate Limit | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/chat` | 40/min | Ask a question (`knowledge_base_id`, `question`, optional `conversation_id`, `top_k`, `retrieval_mode`, `filters`). |
| `POST` | `/api/v1/chat/stream` | 40/min | SSE stream emitting `meta`, `delta`, and `done` (with verified `citations`) or `error`. |
| `GET` | `/api/v1/conversations` | — | List user's conversations. |
| `GET` | `/api/v1/conversations/{id}` | — | Get conversation metadata. |
| `GET` | `/api/v1/conversations/{id}/messages` | — | List persisted user & assistant messages with `citations_json`. |
| `DELETE` | `/api/v1/conversations/{id}` | — | Delete conversation and messages (`204`). |

## Dashboard & Settings

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/dashboard/summary` | Real DB counts (documents by status, KBs, conversations, chunks, recent activity, config). |
| `GET` | `/api/v1/settings/provider-config` | Get user's LLM/embedding/chunking/Top-K config (secrets excluded). |
| `PATCH` | `/api/v1/settings/provider-config` | Update user's LLM/embedding/chunking/Top-K settings. |
