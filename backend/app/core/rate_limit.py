"""In-memory sliding-window rate limiter for protecting API endpoints."""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window rate limiter."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int) -> None:
        """Record a request hit and raise HTTP 429 if limit is exceeded."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please try again shortly.",
                    headers={"Retry-After": str(retry_after)},
                )
            bucket.append(now)

    def reset(self) -> None:
        """Clear all tracked rate-limit buckets (useful in tests)."""
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter(window_seconds=60)


def _client_identifier(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit_auth(request: Request) -> None:
    """Apply rate limit to authentication endpoints."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    key = f"auth:{_client_identifier(request)}"
    rate_limiter.check(key, settings.rate_limit_auth_per_minute)


def rate_limit_chat(request: Request) -> None:
    """Apply rate limit to RAG chat endpoints."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    key = f"chat:{_client_identifier(request)}"
    rate_limiter.check(key, settings.rate_limit_chat_per_minute)


def rate_limit_upload(request: Request) -> None:
    """Apply rate limit to document upload endpoints."""
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    key = f"upload:{_client_identifier(request)}"
    rate_limiter.check(key, settings.rate_limit_upload_per_minute)
