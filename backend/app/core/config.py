"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings validated via Pydantic."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "AI Document Assistant"
    app_version: str = "0.1.0"
    app_env: str = "development"
    app_debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Server & CORS
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Database
    database_url: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/ai_document_assistant"
    )

    # Security & JWT
    jwt_secret_key: str = "dev-insecure-secret-change-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Embeddings & RAG defaults
    embedding_provider: str = "sentence-transformers"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dimension: int = 1024
    embedding_batch_size: int = 16
    chunk_size_tokens: int = 800
    chunk_overlap_tokens: int = 150
    retrieval_top_k: int = 5
    retrieval_similarity_threshold: float = 0.0
    enable_hybrid_search: bool = True
    enable_reranking: bool = True
    enable_conversational_retrieval: bool = True
    rrf_k: int = 60

    # LLM providers
    llm_provider: str = "openai"
    google_api_key: str = ""
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_model: str = "gemini-3.5-flash-lite"
    llm_timeout_seconds: float = 60.0

    # Storage & Request Limits
    storage_dir: str = "./storage"
    max_upload_size_mb: int = 25
    max_request_body_mb: int = 30

    # Rate limiting
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 30
    rate_limit_chat_per_minute: int = 40
    rate_limit_upload_per_minute: int = 20

    @property
    def openai_key_configured(self) -> bool:
        """Report whether a distinct OpenAI key is configured."""
        return bool(self.openai_api_key.strip())

    @property
    def gemini_key_configured(self) -> bool:
        """Report whether a Gemini key is configured."""
        return bool(self.google_api_key.strip())

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Parse comma-separated CORS origins from environment variables."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                import json

                parsed = json.loads(stripped)
                return [str(item).strip() for item in parsed if str(item).strip()]
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
