"""FastAPI app factory + lifespan."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from osint_common.logging import configure_logging, get_logger
from osint_common.telemetry import setup_telemetry

from iam_service import exception_handlers
from iam_service.api import (
    audit,
    health,
    internal,
    invitations,
    memberships,
    onboarding,
    organizations,
    policy,
    roles,
    users,
)
from iam_service.config import Environment, get_settings
from iam_service.db.session import SessionFactory
from iam_service.domain.deletion_worker import DeletionWorker
from iam_service.domain.event_consumer import EventConsumer
from iam_service.domain.outbox_publisher import OutboxPublisherWorker
from iam_service.email.sender import EmailSender
from iam_service.middleware import (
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
    app.state.email_sender = EmailSender.create(settings)

    consumer = EventConsumer(
        settings=settings, session_factory=SessionFactory, redis=app.state.redis
    )
    publisher = OutboxPublisherWorker(session_factory=SessionFactory, redis=app.state.redis)
    deletion = DeletionWorker(settings=settings, session_factory=SessionFactory)

    consumer_task = asyncio.create_task(consumer.run_forever())
    publisher_task = asyncio.create_task(publisher.run_forever())
    deletion_task = asyncio.create_task(deletion.run_forever())

    logger.info("iam_service_started", env=settings.ENV.value)
    try:
        yield
    finally:
        consumer_task.cancel()
        publisher_task.cancel()
        deletion_task.cancel()
        for task in (consumer_task, publisher_task, deletion_task):
            try:
                await task
            except asyncio.CancelledError:
                pass
        await app.state.redis.aclose()
        logger.info("iam_service_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="OSINT Platform — IAM Service",
        description="""
Owns users (profile), organizations, memberships, roles, permissions,
invitations, and the audit log (append-only with SHA-256 hash chain).

## Multi-tenant invariants
- Every tenant-scoped row carries `organization_id`.
- BOLA prevention: cross-org access raises `NotFoundError` (404, not 403).
- BOPLA: per-view DTOs (`UserPublic` / `UserSelf` / `UserAdmin`).
- Mass-assignment: every input DTO is `extra='forbid'`.
        """,
        version="0.1.0",
        openapi_url="/api/openapi.json" if settings.ENABLE_DOCS else None,
        docs_url="/api/docs" if settings.ENABLE_DOCS else None,
        redoc_url="/api/redoc" if settings.ENABLE_DOCS else None,
        servers=[{"url": settings.PUBLIC_API_URL, "description": settings.ENV.value}],
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=1_048_576)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)

    exception_handlers.register(app)

    app.include_router(health.router)
    app.include_router(users.router, prefix="/api/v1")
    app.include_router(organizations.router, prefix="/api/v1")
    app.include_router(memberships.router, prefix="/api/v1")
    app.include_router(invitations.router, prefix="/api/v1")
    app.include_router(invitations.accept_router, prefix="/api/v1")
    app.include_router(roles.router, prefix="/api/v1")
    app.include_router(roles.permissions_router, prefix="/api/v1")
    app.include_router(policy.router, prefix="/api/v1")
    app.include_router(onboarding.router, prefix="/api/v1")
    app.include_router(audit.router, prefix="/api/v1")
    app.include_router(internal.router)

    if settings.ENV is Environment.PRODUCTION and settings.ENABLE_DOCS:
        raise RuntimeError("Refusing to start: ENABLE_DOCS=true in production")

    return app


app = create_app()
