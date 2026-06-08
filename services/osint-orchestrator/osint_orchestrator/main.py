"""FastAPI app factory + lifespan for osint-orchestrator."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from osint_common.logging import configure_logging, get_logger
from osint_common.telemetry import setup_telemetry

from osint_orchestrator import exception_handlers
from osint_orchestrator.api import (
    assistant,
    chat,
    families,
    health,
    inventory,
    reports,
    scans,
    scores,
    targets,
)
from osint_orchestrator.config import Environment, get_settings
from osint_orchestrator.domain.llm_factory import build_llm_router
from osint_orchestrator.middleware import (
    BodySizeLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(service_name=settings.SERVICE_NAME, level=settings.LOG_LEVEL)
    setup_telemetry(settings.SERVICE_NAME)

    app.state.settings = settings
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    # Single LLM router instance — providers are stateless, the router caches
    # nothing. Built once at startup so we don't re-instantiate per request.
    app.state.llm_router = build_llm_router(settings)

    logger.info("osint_orchestrator_started", env=settings.ENV.value)
    try:
        yield
    finally:
        await app.state.redis.aclose()
        logger.info("osint_orchestrator_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="OSINT Platform — Orchestrator",
        description="""
Schedules and runs OSINT engines on targets, persists raw evidence + findings,
and exposes the catalog (`/families`, `/engines`) consumed by the SPA.

## Pipeline
1. `POST /api/v1/orgs/{id}/targets`   — declare an asset to investigate.
2. `POST /api/v1/orgs/{id}/scans`     — pick engines + profile, returns scan_id.
3. (BG task) — engines run in parallel via the SDK Engine/Tool runner.
4. `GET  /api/v1/orgs/{id}/scans/{id}` — poll for progress / results.

## Multi-tenant invariants
- Every tenant-scoped row carries `org_id`. BOLA-safe lookups raise NotFound.
- Engines refuse any HTTP call to a host not in their `allowed_hosts` allowlist.
- No active traffic to the target — checked statically and at runtime.
        """,
        version="0.1.0",
        openapi_url="/api/openapi.json" if settings.ENABLE_DOCS else None,
        docs_url="/api/docs" if settings.ENABLE_DOCS else None,
        redoc_url="/api/redoc" if settings.ENABLE_DOCS else None,
        servers=[{"url": settings.PUBLIC_API_URL, "description": settings.ENV.value}],
        lifespan=lifespan,
    )

    # ---- Middleware (order matters — outermost runs first on requests) ----
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=1_048_576)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["*"],
        max_age=600,
    )

    exception_handlers.register(app)

    # ---- Routes ----
    app.include_router(health.router)
    app.include_router(families.router)
    app.include_router(targets.router)
    app.include_router(scans.router)
    app.include_router(reports.router)
    app.include_router(chat.router)
    app.include_router(scores.scan_router)
    app.include_router(scores.target_router)
    app.include_router(scores.org_router)
    app.include_router(inventory.org_router)
    app.include_router(inventory.target_router)
    app.include_router(assistant.router)
    return app


app = create_app()
