"""HTTP middleware for request logging, request ID correlation, and rate limiting."""

from collections import defaultdict, deque
import logging
import math
import threading
import time
import uuid

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.logging_config import request_id_ctx
from app.core.security import get_user_id_from_bearer

logger = logging.getLogger("campusbite.http")


class SlidingWindowRateLimiter:
    """In-memory per-user / per-IP sliding-window rate limiter."""

    def __init__(self, max_requests: int = 5, window_seconds: float = 1.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def reset(self) -> None:
        """Clear all tracked request timestamps (useful in tests)."""
        with self._lock:
            self._buckets.clear()

    def check(self, key: str) -> tuple[bool, int, float]:
        """Record a request if under limit; return (allowed, remaining, reset_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                oldest = bucket[0]
                retry_after = max(0.01, (oldest + self.window_seconds) - now)
                return False, 0, retry_after

            bucket.append(now)
            remaining = max(0, self.max_requests - len(bucket))
            reset_after = self.window_seconds if not bucket else max(
                0.01, (bucket[0] + self.window_seconds) - now
            )
            return True, remaining, reset_after


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Enforce per-user (or per-IP) API rate limit across CampusBite endpoints."""

    def __init__(self, app, limiter: SlidingWindowRateLimiter | None = None) -> None:
        super().__init__(app)
        settings = get_settings()
        self.limiter = limiter or SlidingWindowRateLimiter(
            max_requests=settings.RATE_LIMIT_REQUESTS,
            window_seconds=float(settings.RATE_LIMIT_WINDOW_SECONDS),
        )

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS" or request.url.path in {"/health", "/docs", "/openapi.json"}:
            return await call_next(request)

        user_id = get_user_id_from_bearer(request.headers.get("Authorization"))
        client_host = request.client.host if request.client else "unknown"
        key = f"user:{user_id}" if user_id else f"ip:{client_host}"

        allowed, remaining, reset_seconds = self.limiter.check(key)
        if not allowed:
            retry_after_int = max(1, math.ceil(reset_seconds))
            logger.warning(
                "Rate limit exceeded key=%s path=%s method=%s",
                key,
                request.url.path,
                request.method,
            )
            msg = (
                f"Rate limit exceeded ({self.limiter.max_requests} requests "
                f"per {int(self.limiter.window_seconds)}s). Please slow down."
            )
            return JSONResponse(
                status_code=429,
                content={
                    "message": msg,
                    "details": msg,
                    "detail": msg,
                    "error": {
                        "status": 429,
                        "message": msg,
                        "request_id": request_id_ctx.get("-"),
                    },
                },
                headers={
                    "Retry-After": str(retry_after_int),
                    "X-RateLimit-Limit": str(self.limiter.max_requests),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(retry_after_int),
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(self.limiter.max_requests)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(max(1, math.ceil(reset_seconds)))
        return response


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every HTTP request with correlation ID, status, latency, and caller IP."""

    async def dispatch(self, request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        client_host = request.client.host if request.client else "unknown"
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "Unhandled exception method=%s path=%s ip=%s duration_ms=%.2f",
                request.method,
                request.url.path,
                client_host,
                duration_ms,
            )
            request_id_ctx.reset(token)
            msg = "Internal server error."
            return JSONResponse(
                status_code=500,
                content={
                    "message": msg,
                    "details": msg,
                    "detail": msg,
                    "error": {"status": 500, "message": msg, "request_id": req_id},
                },
                headers={"X-Request-ID": req_id},
            )

        duration_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "method=%s path=%s status=%s duration_ms=%.2f ip=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            client_host,
        )
        response.headers["X-Request-ID"] = req_id
        request_id_ctx.reset(token)
        return response
