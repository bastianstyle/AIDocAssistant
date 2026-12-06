"""SQLAlchemy database engine, session management, and health inspection."""

import logging
import time
from collections.abc import Generator
from dataclasses import dataclass

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


settings = get_settings()

if settings.database_url.startswith("sqlite"):
    engine = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
else:
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        connect_args={"connect_timeout": 3},
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional SQLAlchemy database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@dataclass(frozen=True)
class DatabaseHealthResult:
    """Result of checking database and pgvector readiness."""

    connected: bool
    pgvector_enabled: bool
    latency_ms: float | None
    detail: str


def check_database_health() -> DatabaseHealthResult:
    """Verify database connectivity and pgvector extension availability."""
    start = time.perf_counter()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            if connection.dialect.name != "postgresql":
                elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
                return DatabaseHealthResult(
                    connected=True,
                    pgvector_enabled=False,
                    latency_ms=elapsed_ms,
                    detail="Connected to local SQLite mode (pgvector requires PostgreSQL).",
                )
            pgvector_row = connection.execute(
                text(
                    "SELECT EXISTS ("
                    "SELECT 1 FROM pg_extension WHERE extname = 'vector'"
                    ")"
                )
            ).scalar()
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        pgvector_enabled = bool(pgvector_row)
        detail = (
            "PostgreSQL reachable and pgvector extension enabled."
            if pgvector_enabled
            else "PostgreSQL reachable, but pgvector extension is not enabled."
        )
        return DatabaseHealthResult(
            connected=True,
            pgvector_enabled=pgvector_enabled,
            latency_ms=elapsed_ms,
            detail=detail,
        )
    except SQLAlchemyError as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return DatabaseHealthResult(
            connected=False,
            pgvector_enabled=False,
            latency_ms=None,
            detail=f"Database unreachable ({type(exc).__name__}).",
        )
