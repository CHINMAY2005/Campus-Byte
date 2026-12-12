"""FastAPI application entrypoint for CampusBite."""

import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import ai, auth, dashboard, deliveries, orders, restaurants, users
from app.core.config import get_settings
from app.core.logging_config import request_id_ctx, setup_logging
from app.core.middleware import (
    RateLimitMiddleware,
    RequestLoggingMiddleware,
    SlidingWindowRateLimiter,
)
from app.db.seed import seed_demo_data
from app.db.session import Base, SessionLocal, engine
from app.schemas import HealthResponse
from app.services.reminders import reminder_worker

setup_logging()
logger = logging.getLogger("campusbite.main")


def _initialize_and_seed_sync() -> None:
    """Create schema tables and optionally seed initial demo rows."""
    settings = get_settings()
    Base.metadata.create_all(bind=engine)
    if settings.SEED_DEMO_DATA:
        with SessionLocal() as db:
            seed_demo_data(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Async startup/shutdown: initializes DB off event loop and runs reminder worker."""
    settings = get_settings()
    await asyncio.to_thread(_initialize_and_seed_sync)

    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(reminder_worker(stop_event))
    logger.info("CampusBite API started environment=%s", settings.ENVIRONMENT)
    try:
        yield
    finally:
        stop_event.set()
        await worker_task
        logger.info("CampusBite API shutdown complete.")


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        description="Full-stack campus restaurant ordering, delivery, and AI insights REST API.",
        version="1.0.0",
        lifespan=lifespan,
    )

    limiter = SlidingWindowRateLimiter(
        max_requests=settings.RATE_LIMIT_REQUESTS,
        window_seconds=float(settings.RATE_LIMIT_WINDOW_SECONDS),
    )
    app.state.rate_limiter = limiter
    app.state.ai_rate_limiter = SlidingWindowRateLimiter(
        max_requests=settings.AI_REQUEST_PER_HOUR,
        window_seconds=3600.0,
    )

    # Note: Starlette executes middlewares in reverse order of add_middleware.
    # Adding CORSMiddleware LAST makes it outermost so even 429 responses get CORS headers.
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(RateLimitMiddleware, limiter=limiter)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.get_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"],
    )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
        req_id = request_id_ctx.get("-")
        message = str(exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "message": message,
                "details": message,
                "detail": message,
                "error": {"status": exc.status_code, "message": message, "request_id": req_id},
            },
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        req_id = request_id_ctx.get("-")
        errors = jsonable_encoder(exc.errors())
        first = errors[0] if errors else {}
        loc = " -> ".join(str(x) for x in first.get("loc", []) if x != "body")
        msg = f"{loc}: {first.get('msg', 'Invalid input')}" if loc else first.get("msg", "Validation failed")
        return JSONResponse(
            status_code=422,
            content={
                "message": msg,
                "details": errors,
                "detail": msg,
                "errors": errors,
                "error": {"status": 422, "message": msg, "request_id": req_id},
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        req_id = request_id_ctx.get("-")
        logger.exception("Unhandled server error: %s", exc)
        msg = "Internal server error."
        return JSONResponse(
            status_code=500,
            content={
                "message": msg,
                "details": msg,
                "detail": msg,
                "error": {"status": 500, "message": msg, "request_id": req_id},
            },
        )

    @app.get("/", tags=["Health"])
    def root_status():
        return {
            "status": "ok",
            "service": settings.APP_NAME,
            "health": "/health",
            "docs": "/docs",
        }

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check():
        return HealthResponse(status="ok", service=settings.APP_NAME)

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(restaurants.router)
    app.include_router(orders.router)
    app.include_router(deliveries.router)
    app.include_router(ai.router)
    app.include_router(dashboard.router)

    return app


app = create_app()
