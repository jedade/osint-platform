"""FastAPI app factory."""

from __future__ import annotations

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from osint_common.logging import configure_logging, get_logger
from osint_common.telemetry import setup_telemetry

from api_gateway import exception_handlers
from api_gateway.api import catchall, docs, health
from api_gateway.config import Environment, get_settings
from api_gateway.jti_blacklist import JTIBlacklist
from api_gateway.jwks import JWKSValidator
from api_gateway.middleware import RequestIDMiddleware, SecurityHeadersMiddleware
from api_gateway.openapi_aggregator import OpenAPIAggregator
from api_gateway.proxy import GatewayProxy
from api_gateway.rate_limiter import RateLimiter

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(service_name=settings.SERVICE_NAME, level=settings.LOG_LEVEL)
    setup_telemetry(settings.SERVICE_NAME)

    app.state.settings = settings
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    app.state.http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(
            settings.UPSTREAM_TIMEOUT_SECONDS,
            connect=settings.UPSTREAM_CONNECT_TIMEOUT_SECONDS,
        ),
        # Keep-alive pool — important for upstream throughput
        limits=httpx.Limits(max_keepalive_connections=64, max_connections=256),
    )
    app.state.jwks_validator = JWKSValidator(settings=settings)
    app.state.jti_blacklist = JTIBlacklist(redis=app.state.redis)
    app.state.rate_limiter = RateLimiter(redis=app.state.redis)
    app.state.openapi_aggregator = OpenAPIAggregator(settings=settings)
    app.state.proxy = GatewayProxy(
        settings=settings,
        jwks=app.state.jwks_validator,
        blacklist=app.state.jti_blacklist,
        rate_limiter=app.state.rate_limiter,
        client=app.state.http_client,
    )

    logger.info("api_gateway_started", env=settings.ENV.value)
    try:
        yield
    finally:
        await app.state.http_client.aclose()
        await app.state.redis.aclose()
        logger.info("api_gateway_stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="OSINT Platform API Gateway",
        description=(
            "Single entry point. Validates JWTs locally against the JWKS "
            "published by auth-service, strips client-supplied X-* headers, "
            "injects validated identity headers, then forwards to the right "
            "backend service."
        ),
        version="0.1.0",
        # We DON'T use FastAPI's auto OpenAPI — the gateway aggregates the
        # backends' specs into a single document served by `/api/docs.py`.
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIDMiddleware)

    exception_handlers.register(app)

    app.include_router(health.router)
    if settings.ENABLE_DOCS:
        app.include_router(docs.router)
    app.include_router(catchall.router)  # MUST be last (catch-all)

    if settings.ENV is Environment.PRODUCTION and settings.ENABLE_DOCS:
        raise RuntimeError("Refusing to start: ENABLE_DOCS=true in production")

    return app


app = create_app()
