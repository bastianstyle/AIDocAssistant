"""Replaceable embedding provider interfaces, implementations, and validation."""

import logging
import math
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


class EmbeddingError(Exception):
    """Base error raised during embedding generation or validation."""


class EmbeddingDimensionError(EmbeddingError):
    """Raised when generated vectors do not match expected database dimensions."""


class EmbeddingProviderError(EmbeddingError):
    """Raised when an embedding provider fails or is misconfigured."""


def l2_normalize(vector: list[float]) -> list[float]:
    """Return L2-normalized copy of a vector when norm > 0."""
    norm = math.sqrt(sum(val * val for val in vector))
    if norm <= 0.0:
        return vector
    return [val / norm for val in vector]


def validate_vectors(
    vectors: list[list[float]],
    *,
    expected_count: int,
    expected_dimension: int,
) -> list[list[float]]:
    """Verify vector count, exact dimensions, and finite numeric values."""
    if len(vectors) != expected_count:
        raise EmbeddingProviderError(
            f"Expected {expected_count} embedding vectors, received {len(vectors)}."
        )
    validated: list[list[float]] = []
    for idx, vec in enumerate(vectors):
        if len(vec) != expected_dimension:
            raise EmbeddingDimensionError(
                f"Embedding dimension mismatch at index {idx}: "
                f"expected {expected_dimension}, got {len(vec)}."
            )
        floats = [float(x) for x in vec]
        if any(not math.isfinite(x) for x in floats):
            raise EmbeddingProviderError(
                f"Embedding vector at index {idx} contains non-finite values."
            )
        validated.append(l2_normalize(floats))
    return validated


class EmbeddingProvider(ABC):
    """Abstract interface for text embedding providers."""

    provider_name: str
    model_name: str
    dimension: int

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate normalized embeddings for a batch of texts."""

    def embed_query(self, query: str) -> list[float]:
        """Generate a normalized embedding for a single query string."""
        vectors = self.embed_texts([query])
        return vectors[0]


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    """Local embedding provider backed by Sentence Transformers."""

    def __init__(
        self,
        *,
        model_name: str,
        dimension: int,
        batch_size: int = 16,
    ) -> None:
        self.provider_name = "sentence-transformers"
        self.model_name = model_name
        self.dimension = dimension
        self.batch_size = batch_size
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name)
            except Exception as exc:
                raise EmbeddingProviderError(
                    f"Failed to load SentenceTransformer model '{self.model_name}': "
                    f"{type(exc).__name__}"
                ) from exc
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        try:
            raw = model.encode(
                texts,
                batch_size=self.batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            vectors = [list(map(float, row)) for row in raw]
        except Exception as exc:
            raise EmbeddingProviderError(
                f"SentenceTransformer encoding failed: {type(exc).__name__}"
            ) from exc

        return validate_vectors(
            vectors,
            expected_count=len(texts),
            expected_dimension=self.dimension,
        )


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """HTTP embedding provider backed by OpenAI Embeddings API."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        dimension: int,
        timeout_seconds: float = 60.0,
    ) -> None:
        if not api_key:
            raise EmbeddingProviderError(
                "OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai."
            )
        self.provider_name = "openai"
        self._api_key = api_key
        self.model_name = model_name
        self.dimension = dimension
        self.timeout_seconds = timeout_seconds

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"model": self.model_name, "input": texts},
                )
                response.raise_for_status()
                data = response.json().get("data", [])
                ordered = sorted(data, key=lambda item: int(item["index"]))
                vectors = [item["embedding"] for item in ordered]
        except httpx.HTTPError as exc:
            raise EmbeddingProviderError(
                f"OpenAI embedding request failed ({type(exc).__name__})."
            ) from exc

        return validate_vectors(
            vectors,
            expected_count=len(texts),
            expected_dimension=self.dimension,
        )


class EmbeddingService:
    """High-level batching and validation wrapper around an EmbeddingProvider."""

    def __init__(
        self,
        provider: EmbeddingProvider,
        *,
        batch_size: int = 16,
    ) -> None:
        self.provider = provider
        self.batch_size = max(1, batch_size)

    @property
    def model_identifier(self) -> str:
        """Return canonical provider:model identifier stored alongside chunks."""
        return f"{self.provider.provider_name}:{self.provider.model_name}"

    @property
    def dimension(self) -> int:
        """Return configured vector dimension."""
        return self.provider.dimension

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed document chunk texts in configured batches."""
        if not texts:
            return []
        results: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            batch_vectors = self.provider.embed_texts(batch)
            validated = validate_vectors(
                batch_vectors,
                expected_count=len(batch),
                expected_dimension=self.provider.dimension,
            )
            results.extend(validated)
        return results

    def embed_query(self, query: str) -> list[float]:
        """Embed and validate a user search query using the same model."""
        cleaned = query.strip()
        if not cleaned:
            raise EmbeddingError("Query text cannot be empty.")
        vector = self.provider.embed_query(cleaned)
        return validate_vectors(
            [vector],
            expected_count=1,
            expected_dimension=self.provider.dimension,
        )[0]


def build_embedding_service(settings: Settings) -> EmbeddingService:
    """Instantiate the configured EmbeddingService from application settings."""
    provider_name = settings.embedding_provider.strip().lower()
    if provider_name == "sentence-transformers":
        provider: EmbeddingProvider = SentenceTransformerEmbeddingProvider(
            model_name=settings.embedding_model,
            dimension=settings.embedding_dimension,
            batch_size=settings.embedding_batch_size,
        )
    elif provider_name == "openai":
        provider = OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            model_name=settings.embedding_model,
            dimension=settings.embedding_dimension,
            timeout_seconds=settings.llm_timeout_seconds,
        )
    else:
        raise EmbeddingProviderError(
            f"Unsupported EMBEDDING_PROVIDER '{settings.embedding_provider}'."
        )

    return EmbeddingService(provider, batch_size=settings.embedding_batch_size)
