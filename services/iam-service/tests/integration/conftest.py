"""Integration fixtures for iam-service."""

from __future__ import annotations

import os
import sys
from collections.abc import AsyncGenerator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio

_ROOT = Path(__file__).resolve().parents[4]
for p in (_ROOT, _ROOT / "libs" / "osint-common", _ROOT / "services" / "iam-service"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from tests._testing.containers import (  # noqa: E402
    create_db_with_extensions,
    docker_available,
    postgres_container,  # noqa: F401
    redis_container,     # noqa: F401
)
from tests._testing.keys import export_secret_env  # noqa: E402

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session", autouse=True)
def _configure_env(postgres_container, redis_container) -> Iterator[None]:
    if not docker_available():
        pytest.skip("Docker unavailable")

    export_secret_env()

    db_name = "iam_db_test"
    db_user = "iam_user_test"
    db_password = "test_pw_change_me"
    create_db_with_extensions(postgres_container, db_name, db_user, db_password)

    os.environ["POSTGRES_HOST"] = postgres_container.get_container_host_ip()
    os.environ["POSTGRES_PORT"] = str(postgres_container.get_exposed_port(5432))
    os.environ["IAM_DB_NAME"] = db_name
    os.environ["IAM_DB_USER"] = db_user
    os.environ["IAM_DB_PASSWORD"] = db_password
    os.environ["REDIS_HOST"] = redis_container.get_container_host_ip()
    os.environ["REDIS_PORT"] = str(redis_container.get_exposed_port(6379))
    os.environ["REDIS_PASSWORD"] = ""
    os.environ["ENV"] = "dev"
    os.environ["ENABLE_DOCS"] = "true"

    from iam_service.config import get_settings
    get_settings.cache_clear()
    yield


@pytest.fixture(scope="session")
def _apply_migrations(_configure_env) -> None:
    import asyncio

    from alembic import command
    from alembic.config import Config

    alembic_cfg = Config(str(_ROOT / "services" / "iam-service" / "alembic.ini"))
    alembic_cfg.set_main_option(
        "script_location", str(_ROOT / "services" / "iam-service" / "iam_service" / "alembic")
    )
    command.upgrade(alembic_cfg, "head")

    # Seed permissions + system roles
    from iam_service.scripts.seed_permissions import run as seed_perms
    from iam_service.scripts.seed_roles import run as seed_roles
    asyncio.run(seed_perms())
    asyncio.run(seed_roles())


@pytest_asyncio.fixture
async def app_client(_apply_migrations) -> AsyncGenerator:
    from httpx import ASGITransport, AsyncClient

    from iam_service.main import create_app

    app = create_app()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client


@pytest_asyncio.fixture(autouse=True)
async def _reset_state(_apply_migrations) -> AsyncGenerator[None, None]:
    yield
    # Truncate tenant-data tables; keep seeded permissions + system roles.
    from sqlalchemy import text

    from iam_service.db.session import engine

    async with engine.begin() as conn:
        await conn.execute(text("""
            TRUNCATE TABLE
                outbox_events, processed_events,
                invitations, organization_memberships,
                audit_logs, organizations, users
            RESTART IDENTITY CASCADE
        """))
        await conn.execute(text(
            "DELETE FROM roles WHERE is_system = FALSE"
        ))

    from redis.asyncio import Redis
    from iam_service.config import get_settings
    r = Redis.from_url(get_settings().redis_url, decode_responses=True)
    try:
        await r.flushdb()
    finally:
        await r.aclose()
