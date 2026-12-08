"""Thread-safe sliding-window rate limiting middleware."""

import threading
import time
from collections import defaultdict, deque

from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    """In-memory per-client sliding-window request limiter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, *, max_requests: int, window_seconds: int = 60) -> tuple[bool, int]:
        """Record a hit and return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - dq[0])) + 1)
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all tracked buckets (used between automated test cases)."""
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Applies per-IP rate limits to authentication, chat/tool, and API routes."""

    async def dispatch(self, request: Request, call_next):
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return await call_next(request)

        path = request.url.path
        if path in {"/health", "/docs", "/redoc", "/openapi.json"}:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        if path.startswith("/api/admin/auth/"):
            bucket_name = "auth"
            limit = max(1, settings.rate_limit_auth_per_minute)
        elif path.startswith("/api/chat/") or path.startswith("/api/tools/"):
            bucket_name = "chat_tools"
            limit = max(1, settings.rate_limit_chat_per_minute)
        else:
            bucket_name = "api"
            limit = max(1, settings.rate_limit_default_per_minute)

        allowed, retry_after = rate_limiter.check(f"{bucket_name}:{client_ip}", max_requests=limit)
        if not allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Rate limit exceeded. Please try again later."},
                headers={"Retry-After": str(retry_after)},
            )

        return await call_next(request)
