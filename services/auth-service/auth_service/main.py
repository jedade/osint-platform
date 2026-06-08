"""FastAPI application factory + lifespan management."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from osint_common.hmac import HMACSigner
from osint_common.logging import configure_logging, get_logger
from osint_common.telemetry import setup_telemetry

from auth_service import exception_handlers
from auth_service.clients.iam_client import IAMClient
from auth_service.api import auth, health, internal, jwks, mfa, oauth, password_reset
from auth_service.config import Environment, get_settings
from auth_service.db.session import SessionFactory
from auth_service.domain.hibp_breach_checker import HIBPBreachChecker
from auth_service.domain.outbox_publisher import OutboxPublisherWorker
from auth_service.domain.password_service import build_pwd_context
from auth_service.email.sender import EmailSender
from auth_service.middleware import (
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

    # App-scoped singletons
    app.state.settings = settings
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    app.state.pwd_context = build_pwd_context(settings)
    app.state.email_sender = EmailSender.create(settings)
    app.state.breach_checker = HIBPBreachChecker(
        timeout_seconds=settings.HIBP_API_TIMEOUT_SECONDS,
        fail_open=settings.HIBP_FAIL_OPEN,
    )
    app.state.iam_client = IAMClient(
        base_url=settings.IAM_SERVICE_URL,
        signer=HMACSigner(
            service_name=settings.SERVICE_NAME,
            secret=settings.inter_service_secret_bytes,
        ),
    )

    # Outbox publisher background loop
    publisher = OutboxPublisherWorker(
        session_factory=SessionFactory,
        redis=app.state.redis,
    )
    publisher_task = asyncio.create_task(publisher.run_forever())

    logger.info("auth_service_started", env=settings.ENV.value)
    try:
        yield
    finally:
        publisher_task.cancel()
        try:
            await publisher_task
        except asyncio.CancelledError:
            pass
        await app.state.redis.aclose()
        logger.info("auth_service_stopped")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="OSINT Platform — Auth Service",
        description="""
Issues and validates JWTs, owns credentials, sessions, MFA challenges, and OAuth bindings.

## Standards
- **OWASP ASVS 5.0** Level 2
- **NIST SP 800-63B-4** — AAL2
- **OWASP API Top 10 (2023)** — full coverage

See `docs/COMPLIANCE.md` for the traceability matrix.
        """,
        version="0.1.0",
        openapi_url="/api/openapi.json" if settings.ENABLE_DOCS else None,
        docs_url="/api/docs" if settings.ENABLE_DOCS else None,
        redoc_url="/api/redoc" if settings.ENABLE_DOCS else None,
        swagger_ui_parameters={
            "syntaxHighlight.theme": "obsidian",
            "tryItOutEnabled": True,
            "persistAuthorization": True,
            "displayRequestDuration": True,
        },
        servers=[{"url": settings.PUBLIC_API_URL, "description": settings.ENV.value}],
        lifespan=lifespan,
    )

    # Middleware order (last added = innermost)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=1_048_576)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)

    exception_handlers.register(app)

    # Routers
    app.include_router(health.router)
    app.include_router(jwks.router)
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(mfa.router, prefix="/api/v1")
    app.include_router(password_reset.router, prefix="/api/v1")
    app.include_router(oauth.router, prefix="/api/v1")
    app.include_router(internal.router)

    if settings.ENV is Environment.PRODUCTION and settings.ENABLE_DOCS:
        raise RuntimeError("Refusing to start: ENABLE_DOCS=true in production")

    return app


app = create_app()
