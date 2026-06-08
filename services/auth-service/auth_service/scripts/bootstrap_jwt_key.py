"""Bootstrap the first JWT signing key into auth_db.

Idempotent: if any active key exists, this is a no-op.

Run via:
    uv run python -m auth_service.scripts.bootstrap_jwt_key

Wired into `make migrate` so a fresh database can sign tokens immediately.
"""

from __future__ import annotations

import asyncio

import structlog

from auth_service.config import get_settings
from auth_service.db.session import SessionFactory
from auth_service.domain.jwt_service import JWTService
from auth_service.repositories.jwt_keys import JWTKeyRepository

logger = structlog.get_logger(__name__)


async def run() -> None:
    settings = get_settings()
    async with SessionFactory() as session:
        repo = JWTKeyRepository(session)
        existing = await repo.get_active()
        if existing is not None:
            print(f"✓ JWT signing key already present (kid={existing.kid})")
            return
        service = JWTService(settings=settings, keys_repo=repo)
        key = await service.generate_and_store_new_key()
        await session.commit()
        print(
            f"✓ Generated first JWT signing key (kid={key.kid}, expires_at={key.expires_at.isoformat()})"
        )


if __name__ == "__main__":
    asyncio.run(run())
