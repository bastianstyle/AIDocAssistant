"""Pytest fixtures for isolated database, deterministic AI providers, and API client."""

import hashlib
import math
from collections.abc import Generator

import app.models  # noqa: F401
import pytest
from app.api.deps import get_embedding_service, get_llm_provider
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.rate_limit import rate_limiter
from app.main import app
from app.services.embedding_service import EmbeddingProvider, EmbeddingService
from app.services.llm_service import (
    ChatMessageInput,
    LLMGenerationResult,
    LLMProvider,
)
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


class DeterministicTestEmbeddingProvider(EmbeddingProvider):
    """Lightweight bag-of-words hashed embedding provider for fast offline tests."""

    def __init__(self, dimension: int = 1024) -> None:
        self.provider_name = "test-bow"
        self.model_name = "deterministic-1024"
        self.dimension = dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            tokens = [tok.strip(".,!?;:\"'()[]").lower() for tok in text.split()]
            for tok in tokens:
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


class FakeGroundedLLMProvider(LLMProvider):
    """Deterministic LLM double capturing prompts and returning cited answers."""

    def __init__(self) -> None:
        self.provider_name = "test-llm"
        self.model_name = "grounded-double"
        self.last_system_prompt: str | None = None
        self.last_messages: list[ChatMessageInput] = []

    def generate(
        self,
        *,
        system_prompt: str,
        messages: list[ChatMessageInput],
        temperature: float = 0.1,
    ) -> LLMGenerationResult:
        self.last_system_prompt = system_prompt
        self.last_messages = list(messages)
        return LLMGenerationResult(
            content="Based on the retrieved document evidence [S1], the answer is grounded.",
            model_name=f"{self.provider_name}:{self.model_name}",
        )


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create an isolated in-memory SQLite session per test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def fake_llm() -> FakeGroundedLLMProvider:
    """Provide inspectable deterministic LLM test double."""
    return FakeGroundedLLMProvider()


@pytest.fixture()
def client(
    db_session: Session,
    fake_llm: FakeGroundedLLMProvider,
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to isolated DB and test AI providers."""
    settings = get_settings()
    test_embedding_service = EmbeddingService(
        DeterministicTestEmbeddingProvider(dimension=settings.embedding_dimension),
        batch_size=8,
    )

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_embedding_service] = lambda: test_embedding_service
    app.dependency_overrides[get_llm_provider] = lambda: fake_llm
    rate_limiter.reset()

    with TestClient(app) as test_client:
        yield test_client
    rate_limiter.reset()
    app.dependency_overrides.clear()
