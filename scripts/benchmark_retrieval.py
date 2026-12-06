"""Benchmark baseline vector retrieval vs Phase 7 hybrid + rerank retrieval."""

import hashlib
import math
from pathlib import Path
import sys
import time
import uuid

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base  # noqa: E402
from app.models.document import Document, DocumentChunk, DocumentStatus  # noqa: E402
from app.models.knowledge_base import KnowledgeBase  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.chunking_service import ChunkInputSegment, ChunkingService  # noqa: E402
from app.services.embedding_service import EmbeddingProvider, EmbeddingService  # noqa: E402
from app.services.retrieval_service import RetrievalService  # noqa: E402


class BenchmarkEmbeddingProvider(EmbeddingProvider):
    """Deterministic hashed embedding provider for reproducible offline benchmarking."""

    def __init__(self, dimension: int = 1024) -> None:
        self.provider_name = "benchmark-bow"
        self.model_name = "deterministic-1024"
        self.dimension = dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            for raw_tok in text.split():
                tok = raw_tok.strip(".,!?;:\"'()[]").lower()
                if not tok:
                    continue
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self.dimension
                vec[idx] += 1.0
            norm = math.sqrt(sum(x * x for x in vec))
            vectors.append([x / norm for x in vec] if norm > 0 else [1.0] + [0.0] * (self.dimension - 1))
        return vectors


CORPUS = [
    (
        "security_policy.md",
        1,
        "Password rotation requires minimum 14 characters and MFA hardware keys for admin roles.",
    ),
    (
        "incident_runbook.md",
        1,
        "Error ERR-4092 occurs during pgvector HNSW index rebuilds when maintenance_work_mem is low.",
    ),
    (
        "hr_handbook_id.pdf",
        3,
        "Cuti tahunan karyawan tetap berjumlah 18 hari kerja per tahun kalender sesuai Pasal 12.",
    ),
    (
        "remote_work.pdf",
        2,
        "Remote work equipment allowance reimburses up to 750 USD annually for monitors and chairs.",
    ),
    (
        "api_limits.md",
        1,
        "Public REST endpoints enforce 120 requests per minute; HTTP 429 indicates rate limiting.",
    ),
    (
        "onboarding.txt",
        1,
        "New engineers complete Docker Compose setup, PostgreSQL migrations, and Ruff checks on day one.",
    ),
]

BENCHMARK_QUERIES = [
    ("ERR-4092", "incident_runbook.md"),
    ("HTTP 429 rate", "api_limits.md"),
    ("Pasal 12 cuti", "hr_handbook_id.pdf"),
    ("hardware keys admin MFA", "security_policy.md"),
    ("750 USD monitors", "remote_work.pdf"),
    ("Docker Compose Ruff", "onboarding.txt"),
    ("pgvector maintenance_work_mem", "incident_runbook.md"),
    ("18 hari kerja", "hr_handbook_id.pdf"),
]


def run_benchmark() -> None:
    """Evaluate Recall@3, MRR, and average latency for baseline vs hybrid+rerank."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()

    user = User(
        id=uuid.uuid4(),
        email="bench@example.com",
        full_name="Bench",
        hashed_password="hash",
    )
    db.add(user)
    db.flush()

    kb = KnowledgeBase(id=uuid.uuid4(), user_id=user.id, name="Benchmark KB")
    db.add(kb)
    db.flush()

    emb_service = EmbeddingService(BenchmarkEmbeddingProvider(), batch_size=16)
    chunker = ChunkingService(chunk_size_tokens=800, chunk_overlap_tokens=150)

    for filename, page_num, content in CORPUS:
        doc = Document(
            id=uuid.uuid4(),
            user_id=user.id,
            knowledge_base_id=kb.id,
            filename=filename,
            storage_path=f"storage/{filename}",
            mime_type="text/plain",
            file_size_bytes=len(content),
            status=DocumentStatus.INDEXED.value,
            page_count=page_num,
            chunk_count=1,
        )
        db.add(doc)
        db.flush()
        chunks = chunker.chunk_segments(
            document_id=doc.id,
            knowledge_base_id=kb.id,
            user_id=user.id,
            filename=filename,
            segments=[ChunkInputSegment(page_number=page_num, section_title=None, content=content)],
        )
        vecs = emb_service.embed_documents([c.content for c in chunks])
        for c, v in zip(chunks, vecs, strict=True):
            db.add(
                DocumentChunk(
                    document_id=c.document_id,
                    user_id=c.user_id,
                    knowledge_base_id=c.knowledge_base_id,
                    chunk_index=c.chunk_index,
                    page_number=c.page_number,
                    content=c.content,
                    token_count=c.token_count,
                    embedding_model=emb_service.model_identifier,
                    embedding=v,
                )
            )
    db.commit()

    retriever = RetrievalService(db, emb_service)

    for label, mode, rerank in [
        ("Baseline (Vector Only)", "vector", False),
        ("Phase 7 (Hybrid RRF + Rerank)", "hybrid", True),
    ]:
        hits_at_3 = 0
        rr_sum = 0.0
        latencies: list[float] = []

        for query, expected_file in BENCHMARK_QUERIES:
            t0 = time.perf_counter()
            results = retriever.retrieve(
                user_id=user.id,
                knowledge_base_id=kb.id,
                query=query,
                top_k=3,
                retrieval_mode=mode,
                use_reranking=rerank,
            )
            latencies.append((time.perf_counter() - t0) * 1000)
            filenames = [r.filename for r in results]
            if expected_file in filenames:
                hits_at_3 += 1
                rank = filenames.index(expected_file) + 1
                rr_sum += 1.0 / rank

        n = len(BENCHMARK_QUERIES)
        recall_3 = hits_at_3 / n
        mrr = rr_sum / n
        avg_ms = sum(latencies) / n
        print(
            f"{label}: Recall@3={recall_3:.3f} ({hits_at_3}/{n}), "
            f"MRR={mrr:.3f}, AvgLatency={avg_ms:.2f}ms"
        )

    db.close()
    engine.dispose()


if __name__ == "__main__":
    run_benchmark()
