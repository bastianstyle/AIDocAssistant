# Production Deployment & Cloud Requirements

## 1. Environment Configuration

1. Copy `.env.example` to `.env`.
2. Set `APP_ENV=production` and `APP_DEBUG=false`.
3. Generate a strong random `JWT_SECRET_KEY` (at least 32 characters). Application startup rejects the default placeholder key in production.
4. Set `CORS_ORIGINS` strictly to your deployed frontend origin(s), e.g. `https://docs.example.com`.
5. Keep `GOOGLE_API_KEY` (Gemini), `OPENAI_API_KEY` (OpenAI), and `DATABASE_URL` only in server environment secrets—never in frontend build variables (`VITE_*`).

The Settings page lets each user select OpenAI or Google Gemini and choose a model.
Keep `OPENAI_API_KEY` and `GOOGLE_API_KEY` on the server in `.env`; the selected provider
uses its matching key. Defaults are controlled by `LLM_PROVIDER`, `OPENAI_MODEL`, and
`GEMINI_MODEL`. Embeddings remain controlled separately by `EMBEDDING_PROVIDER`.

## 2. Database Migrations (PostgreSQL + pgvector)

Before starting application traffic, ensure PostgreSQL 16+ has `pgvector` available (`scripts/init_pgvector.sql`) and run Alembic migrations:

```bash
cd backend
alembic upgrade head
```

To verify current revision or revert one migration:

```bash
alembic current
alembic downgrade -1
```

## 3. Running Production Containers

```bash
docker compose -f docker-compose.prod.yml up --build -d
```

- `backend` automatically runs `alembic upgrade head` before starting Uvicorn and exposes `/api/v1/health` for container health checks.
- `frontend` builds the Vite bundle and serves it via Nginx (`frontend/Dockerfile.prod` + `frontend/nginx.conf`).

## 4. Cloud Infrastructure Constraints & Sizing

Do **not** assume a free hosting tier can run this full AI stack locally:

- **Managed PostgreSQL with `pgvector`**: Required for persistent vector storage and cosine similarity indexing (e.g., AWS RDS PostgreSQL, Google Cloud SQL, Supabase, or Neon with `pgvector` enabled).
- **Persistent File Storage**: Uploaded raw documents (`STORAGE_DIR`) must reside on persistent block storage (EBS/Persistent Disk volume) or object storage (S3/GCS). Ephemeral container filesystems lose uploads on redeploy or scaling.
- **Model Hosting, RAM, and CPU/GPU**:
  - **Local Embeddings (`BAAI/bge-m3` via Sentence Transformers)**: Requires ~2.5–4 GB RAM/disk for PyTorch + model weights; startup latency increases on CPU-only instances.
  - **Cloud API Option**: For low-memory app servers (e.g., 1–2 GB RAM), configure `LLM_PROVIDER=openai` and `EMBEDDING_PROVIDER=openai` (matching `EMBEDDING_DIMENSION=1536` before running initial migrations).
- **Horizontal Scaling**: Replace the in-memory sliding-window rate limiter (`backend/app/core/rate_limit.py`) with a shared Redis-backed store if running multiple backend replicas.
