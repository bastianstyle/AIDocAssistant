"""Reproducible RAG evaluation runner comparing baseline and advanced retrieval variants."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import uuid

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.core.database import Base  # noqa: E402
from app.models.document import Document, DocumentChunk, DocumentStatus  # noqa: E402
from app.models.knowledge_base import KnowledgeBase  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.chunking_service import ChunkInputSegment, ChunkingService  # noqa: E402
from app.services.embedding_service import (  # noqa: E402
    EmbeddingProvider,
    EmbeddingService,
    build_embedding_service,
)
from app.services.evaluation_service import (  # noqa: E402
    EvaluationCase,
    ExpectedSource,
    RAGEvaluator,
)
from app.services.llm_service import (  # noqa: E402
    ChatMessageInput,
    LLMGenerationResult,
    LLMProvider,
    build_llm_provider,
)


class DeterministicEvalEmbeddingProvider(EmbeddingProvider):
    """Offline deterministic bag-of-words embedding provider for reproducible eval."""

    def __init__(self, dimension: int = 1024) -> None:
        self.provider_name = "eval-bow"
        self.model_name = "deterministic-1024"
        self.dimension = dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            for raw in text.split():
                tok = raw.strip(".,!?;:\"'()[]`").lower()
                if not tok:
                    continue
                digest = hashlib.sha256(tok.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self.dimension
                vec[idx] += 1.0
            norm = math.sqrt(sum(x * x for x in vec))
            if norm > 0.0:
                vec = [x / norm for x in vec]
            else:
                vec[0] = 1.0
            vectors.append(vec)
        return vectors


class ExtractiveEvalLLMProvider(LLMProvider):
    """Context-only extractive LLM double for offline faithfulness/citation evaluation."""

    def __init__(self) -> None:
        self.provider_name = "eval-extractive"
        self.model_name = "context-only-v1"

    def generate(
        self,
        *,
        system_prompt: str,
        messages: list[ChatMessageInput],
        temperature: float = 0.1,
    ) -> LLMGenerationResult:
        prompt = messages[-1].content
        sources = re.findall(
            r'<source id="(S\d+)"[^>]*>\n(.*?)\n</source>',
            prompt,
            flags=re.DOTALL,
        )
        question_match = re.search(
            r"User question:\n(.*?)\n\nAnswer concisely",
            prompt,
            flags=re.DOTALL,
        )
        question = question_match.group(1) if question_match else ""
        q_terms = {
            t.lower()
            for t in re.findall(r"[a-z0-9_-]+", question)
            if len(t) > 2
        }

        if not sources:
            return LLMGenerationResult(
                content="The available documents do not provide enough information.",
                model_name=f"{self.provider_name}:{self.model_name}",
            )

        # Pick top source (S1) and extract sentences with highest term overlap
        top_id, top_body = sources[0]
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", top_body) if s.strip()]
        scored = []
        for sent in sentences:
            s_terms = {t.lower() for t in re.findall(r"[a-z0-9_-]+", sent)}
            overlap = len(q_terms & s_terms)
            scored.append((overlap, sent))
        scored.sort(key=lambda x: x[0], reverse=True)

        best_overlap = scored[0][0] if scored else 0
        if best_overlap == 0 and q_terms:
            return LLMGenerationResult(
                content=(
                    "The available documents do not provide enough information "
                    "to answer this question reliably."
                ),
                model_name=f"{self.provider_name}:{self.model_name}",
            )

        selected = [sent for _, sent in scored[:2]]
        answer = f"{' '.join(selected)} [{top_id}]"
        return LLMGenerationResult(
            content=answer,
            model_name=f"{self.provider_name}:{self.model_name}",
        )


def load_dataset(path: Path) -> list[EvaluationCase]:
    """Load structured evaluation cases from JSON."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    cases: list[EvaluationCase] = []
    for item in raw:
        sources = [
            ExpectedSource(
                filename=s["filename"],
                key_terms=list(s.get("key_terms", [])),
            )
            for s in item.get("expected_sources", [])
        ]
        cases.append(
            EvaluationCase(
                id=item["id"],
                language=item["language"],
                question=item["question"],
                expected_answer=item["expected_answer"],
                expected_sources=sources,
                expect_insufficient_evidence=bool(
                    item.get("expect_insufficient_evidence", False)
                ),
            )
        )
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RAG evaluation variants.")
    parser.add_argument(
        "--provider",
        choices=["deterministic", "live"],
        default="deterministic",
        help="Use deterministic offline providers or live .env providers.",
    )
    parser.add_argument(
        "--output",
        default=str(ROOT_DIR / "docs" / "evaluation_results.json"),
        help="Path to write evaluation JSON report.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if args.provider == "live":
        embedding_service = build_embedding_service(settings)
        llm_provider = build_llm_provider(settings)
    else:
        embedding_service = EmbeddingService(
            DeterministicEvalEmbeddingProvider(dimension=settings.embedding_dimension),
            batch_size=16,
        )
        llm_provider = ExtractiveEvalLLMProvider()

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
        email="evaluator@example.com",
        full_name="RAG Evaluator",
        hashed_password="eval-hash-not-used",
    )
    db.add(user)
    db.flush()

    kb = KnowledgeBase(id=uuid.uuid4(), user_id=user.id, name="Evaluation KB")
    db.add(kb)
    db.flush()

    # Chunk each markdown document by ## section to simulate multi-chunk realistic corpus
    chunker = ChunkingService(chunk_size_tokens=160, chunk_overlap_tokens=30)
    docs_dir = ROOT_DIR / "evaluation" / "documents"

    for md_path in sorted(docs_dir.glob("*.md")):
        raw_text = md_path.read_text(encoding="utf-8")
        doc = Document(
            id=uuid.uuid4(),
            user_id=user.id,
            knowledge_base_id=kb.id,
            filename=md_path.name,
            storage_path=str(md_path),
            mime_type="text/markdown",
            file_size_bytes=len(raw_text.encode("utf-8")),
            status=DocumentStatus.INDEXED.value,
            page_count=None,
            chunk_count=0,
        )
        db.add(doc)
        db.flush()

        # Split by H2 headings so sections become distinct chunks with section_title
        sections = [sec.strip() for sec in raw_text.split("\n## ") if sec.strip()]
        segments: list[ChunkInputSegment] = []
        for idx, sec in enumerate(sections):
            lines = sec.splitlines()
            title = lines[0].lstrip("#").strip() if lines else None
            segments.append(
                ChunkInputSegment(
                    page_number=None,
                    section_title=title,
                    content=sec if idx == 0 else f"## {sec}",
                )
            )

        chunks = chunker.chunk_segments(
            document_id=doc.id,
            knowledge_base_id=kb.id,
            user_id=user.id,
            filename=md_path.name,
            segments=segments,
        )
        embeddings = embedding_service.embed_documents([c.content for c in chunks])
        doc.chunk_count = len(chunks)
        for chunk, vec in zip(chunks, embeddings, strict=True):
            db.add(
                DocumentChunk(
                    document_id=chunk.document_id,
                    user_id=chunk.user_id,
                    knowledge_base_id=chunk.knowledge_base_id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    embedding_model=embedding_service.model_identifier,
                    embedding=vec,
                )
            )
    db.commit()

    dataset = load_dataset(ROOT_DIR / "evaluation" / "dataset.json")
    evaluator = RAGEvaluator(
        db,
        embedding_service=embedding_service,
        llm_provider=llm_provider,
    )

    variants = [
        ("Baseline (Vector, threshold=0.0)", "vector", False, 0.0),
        ("Hybrid + Rerank (threshold=0.0)", "hybrid", True, 0.0),
        ("Hybrid + Rerank (calibrated threshold=0.20)", "hybrid", True, 0.20),
    ]

    summaries = []
    for name, mode, rerank, threshold in variants:
        summary = evaluator.evaluate_variant(
            variant_name=name,
            user_id=user.id,
            knowledge_base_id=kb.id,
            cases=dataset,
            top_k=3,
            retrieval_mode=mode,
            use_reranking=rerank,
            similarity_threshold=threshold,
        )
        summaries.append(summary.to_dict())
        print(
            f"[{name}] "
            f"Precision={summary.avg_context_precision:.3f} | "
            f"Recall={summary.avg_context_recall:.3f} | "
            f"Faithfulness={summary.avg_faithfulness:.3f} | "
            f"Relevancy={summary.avg_answer_relevancy:.3f} | "
            f"Citations={summary.avg_citation_correctness:.3f} | "
            f"RetMs={summary.avg_retrieval_latency_ms:.2f} | "
            f"E2EMs={summary.avg_end_to_end_latency_ms:.2f}"
        )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"provider_mode": args.provider, "variants": summaries}, indent=2),
        encoding="utf-8",
    )
    print(f"Saved evaluation report to {out_path}")

    db.close()
    engine.dispose()


if __name__ == "__main__":
    main()
