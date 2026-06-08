"""Integration fixtures for auth-service.

Spins up Postgres + Redis once per test session via testcontainers, sets the
env BEFORE auth_service is imported (Settings are lru_cache'd), applies
Alembic migrations + bootstraps a JWT signing key, and returns an `httpx`
client pointed at the in-process FastAPI app.

Each test starts with a clean state: tables TRUNCATEd, Redis FLUSHDB'd.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import AsyncGenerator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio

# Make root utilities importable
_ROOT = Path(__file__).resolve().parents[4]
for p in (_ROOT, _ROOT / "libs" / "osint-common", _ROOT / "services" / "auth-service"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from tests._testing.containers import (  # noqa: E402
    create_db_with_extensions,
    docker_available,
    postgres_container,  # noqa: F401 — re-exported as a fixture
    redis_container,     # noqa: F401
)
from tests._testing.keys import export_secret_env  # noqa: E402


# Run if Docker is available; skip the whole module otherwise.
pytestmark = pytest.mark.integration


@pytest.fixture(scope="session", autouse=True)
def _configure_env(postgres_container, redis_container) -> Iterator[None]:
    if not docker_available():
        pytest.skip("Docker unavailable")

    export_secret_env()

    db_name = "auth_db_test"
    db_user = "auth_user_test"
    db_password = "test_pw_change_me"
    create_db_with_extensions(postgres_container, db_name, db_user, db_password)

    # Env vars BEFORE importing auth_service.config
    os.environ["POSTGRES_HOST"] = postgres_container.get_container_host_ip()
    os.environ["POSTGRES_PORT"] = str(postgres_container.get_exposed_port(5432))
    os.environ["AUTH_DB_NAME"] = db_name
    os.environ["AUTH_DB_USER"] = db_user
    os.environ["AUTH_DB_PASSWORD"] = db_password
    os.environ["REDIS_HOST"] = redis_container.get_container_host_ip()
    os.environ["REDIS_PORT"] = str(redis_container.get_exposed_port(6379))
    os.environ["REDIS_PASSWORD"] = ""
    os.environ["ENV"] = "dev"
    os.environ["ENABLE_DOCS"] = "true"
    os.environ["SMTP_HOST"] = "127.0.0.1"  # MailHog won't be reachable; sender swallows errors
    os.environ["HIBP_API_ENABLED"] = "false"  # avoid network in tests
    os.environ["IAM_SERVICE_URL"] = "http://127.0.0.1:1"  # fail-open IAM client

    # Reset Settings cache
    from auth_service.config import get_settings
    get_settings.cache_clear()

    yield


@pytest.fixture(scope="session")
def _apply_migrations(_configure_env) -> None:
    """Run Alembic upgrade head + bootstrap JWT key once."""
    from alembic import command
    from alembic.config import Config

    alembic_cfg = Config(str(_ROOT / "services" / "auth-service" / "alembic.ini"))
    alembic_cfg.set_main_option(
        "script_location", str(_ROOT / "services" / "auth-service" / "auth_service" / "alembic")
    )
    command.upgrade(alembic_cfg, "head")

    # Bootstrap the JWT signing key
    from auth_service.scripts.bootstrap_jwt_key import run as bootstrap_run
    asyncio.run(bootstrap_run())


@pytest_asyncio.fixture
async def app_client(_apply_migrations) -> AsyncGenerator:
    """Yield an httpx AsyncClient bound to the auth-service FastAPI app."""
    from httpx import ASGITransport, AsyncClient

    from auth_service.main import create_app

    app = create_app()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


@pytest_asyncio.fixture(autouse=True)
async def _reset_state(_apply_migrations) -> AsyncGenerator[None, None]:
    """TRUNCATE all tables + flush Redis before each test.

    We TRUNCATE explicitly named tables (not pg_catalog ones) to keep the JWT
    signing key alive — bootstrap is a session-scoped fixture.
    """
    yield
    # AFTER each test: cleanup so the next test starts fresh.
    from sqlalchemy import text
    from auth_service.db.session import engine

    async with engine.begin() as conn:
        await conn.execute(text("""
            TRUNCATE TABLE
                active_sessions, refresh_tokens, mfa_challenges,
                email_verifications, password_resets, login_attempts,
                outbox_events, oauth_accounts, credentials
            RESTART IDENTITY CASCADE
        """))

    from redis.asyncio import Redis
    from auth_service.config import get_settings
    r = Redis.from_url(get_settings().redis_url, decode_responses=True)
    try:
        await r.flushdb()
    finally:
        await r.aclose()
