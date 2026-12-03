"""Production HTTP security headers and sliding-window rate limiting middleware."""
from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import settings


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.path.startswith(settings.api_v1_prefix):
            response.headers.setdefault("Cache-Control", "no-store")
        if settings.environment.strip().lower() == "production":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Thread-safe in-memory sliding-window rate limiter per client IP and bucket."""

    def __init__(self, app):
        super().__init__(app)
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = {}
        self._last_prune = time.monotonic()

    @staticmethod
    def _client_ip(request: Request) -> str:
        if settings.trust_proxy_headers:
            forwarded = request.headers.get("x-forwarded-for", "")
            if forwarded:
                first = forwarded.split(",")[0].strip()
                if first:
                    return first
        return request.client.host if request.client else "unknown"

    def _prune(self, now: float, window: float) -> None:
        if now - self._last_prune < 60.0:
            return
        cutoff = now - window
        stale_keys = [key for key, q in self._hits.items() if not q or q[-1] < cutoff]
        for key in stale_keys:
            del self._hits[key]
        self._last_prune = now

    async def dispatch(self, request: Request, call_next):
        if not settings.rate_limit_enabled or request.method == "OPTIONS":
            return await call_next(request)

        path = request.url.path
        if not path.startswith(settings.api_v1_prefix):
            return await call_next(request)

        is_auth = path == f"{settings.api_v1_prefix}/auth/login"
        limit = settings.auth_rate_limit_per_minute if is_auth else settings.api_rate_limit_per_minute
        if limit <= 0:
            return await call_next(request)

        bucket = "auth_login" if is_auth else "api"
        key = (self._client_ip(request), bucket)
        now = time.monotonic()
        window = 60.0

        with self._lock:
            self._prune(now, window)
            q = self._hits.setdefault(key, deque())
            cutoff = now - window
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window - (now - q[0])))
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please wait and try again."},
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

        return await call_next(request)

