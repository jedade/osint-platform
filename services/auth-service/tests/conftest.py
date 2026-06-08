"""Shared pytest fixtures for auth-service tests.

Integration tests spin up Postgres + Redis via testcontainers. Unit tests
work without them.
"""

from __future__ import annotations

import os
import secrets
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio

# Override env BEFORE importing anything that loads Settings.
os.environ.setdefault("AUTH_DB_PASSWORD", "test")
os.environ.setdefault("REDIS_PASSWORD", "test")
os.environ.setdefault(
    "JWT_MASTER_KEY",
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
)
os.environ.setdefault(
    "FIELD_ENCRYPTION_MASTER_KEY",
    "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB",
)
os.environ.setdefault(
    "INTER_SERVICE_HMAC_SECRET",
    "CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC",
)


@pytest_asyncio.fixture
async def random_email() -> str:
    return f"user-{secrets.token_hex(4)}@example.com"
