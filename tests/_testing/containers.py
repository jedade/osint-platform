"""Session-scoped Postgres + Redis containers used by integration tests.

Postgres is started ONCE per pytest session; databases per service are created
inside that single instance to keep startup cost down. Redis is also session-
scoped; tests flush the relevant DBs between cases.

Skips the suite if Docker is unavailable so unit-only test runs still work.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterator
from typing import Any

import pytest

try:  # pragma: no cover — feature detection
    from testcontainers.postgres import PostgresContainer
    from testcontainers.redis import RedisContainer

    _HAS_TC = True
except ImportError:  # pragma: no cover
    _HAS_TC = False


def docker_available() -> bool:
    if not _HAS_TC:
        return False
    return shutil.which("docker") is not None


def skip_if_no_docker() -> None:
    if not docker_available():
        pytest.skip("Docker / testcontainers unavailable — integration test skipped")


@pytest.fixture(scope="session")
def postgres_container() -> Iterator[Any]:
    skip_if_no_docker()
    with PostgresContainer("postgres:16-alpine") as pg:
        yield pg


@pytest.fixture(scope="session")
def redis_container() -> Iterator[Any]:
    skip_if_no_docker()
    with RedisContainer("redis:7-alpine") as r:
        yield r


def create_db_with_extensions(container: Any, db_name: str, user: str, password: str) -> None:
    """CREATE DATABASE + user + required extensions on an existing PostgresContainer."""
    import psycopg

    super_url = container.get_connection_url().replace("+psycopg2", "")
    with psycopg.connect(super_url, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute(f"DROP DATABASE IF EXISTS {db_name}")
        cur.execute(f"DROP USER IF EXISTS {user}")
        cur.execute(f"CREATE USER {user} WITH PASSWORD %s", (password,))
        cur.execute(f"CREATE DATABASE {db_name} OWNER {user}")
    with (
        psycopg.connect(super_url.rsplit("/", 1)[0] + f"/{db_name}", autocommit=True) as conn,
        conn.cursor() as cur,
    ):
        cur.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
        cur.execute('CREATE EXTENSION IF NOT EXISTS "citext"')
        cur.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')


def export_env_for_service(
    *,
    pg_container: Any,
    redis_container: Any,
    db_name: str,
    db_user: str,
    db_password: str,
) -> None:
    """Set the os.environ variables the service expects.

    Must be called BEFORE importing the service (Settings are cached via
    @lru_cache).
    """
    os.environ["POSTGRES_HOST"] = pg_container.get_container_host_ip()
    os.environ["POSTGRES_PORT"] = str(pg_container.get_exposed_port(5432))
    os.environ["REDIS_HOST"] = redis_container.get_container_host_ip()
    os.environ["REDIS_PORT"] = str(redis_container.get_exposed_port(6379))
    os.environ["REDIS_PASSWORD"] = ""  # default RedisContainer has no password
    os.environ["AUTH_DB_NAME"] = (
        db_name if db_name == "auth_db" else os.environ.get("AUTH_DB_NAME", "auth_db")
    )
    os.environ["IAM_DB_NAME"] = (
        db_name if db_name == "iam_db" else os.environ.get("IAM_DB_NAME", "iam_db")
    )
    os.environ["AUTH_DB_USER"] = (
        db_user if db_user == "auth_user" else os.environ.get("AUTH_DB_USER", "auth_user")
    )
    os.environ["IAM_DB_USER"] = (
        db_user if db_user == "iam_user" else os.environ.get("IAM_DB_USER", "iam_user")
    )
    os.environ["AUTH_DB_PASSWORD"] = db_password
    os.environ["IAM_DB_PASSWORD"] = db_password
