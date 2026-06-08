"""Idempotent seed: write the permission catalogue into iam_db.

Run via `make seed` or directly:
    uv run python -m iam_service.scripts.seed_permissions
"""

from __future__ import annotations

import asyncio

import structlog

from iam_service.db.session import SessionFactory
from iam_service.domain.permissions_catalog import PERMISSIONS
from iam_service.repositories.permissions import PermissionRepository

logger = structlog.get_logger(__name__)


async def run() -> None:
    inserted, updated = 0, 0
    async with SessionFactory() as session:
        repo = PermissionRepository(session)
        existing_slugs = {p.slug for p in await repo.list_all()}
        for perm in PERMISSIONS:
            await repo.upsert(
                slug=perm.slug,
                category=perm.category,
                description=perm.description,
            )
            if perm.slug in existing_slugs:
                updated += 1
            else:
                inserted += 1
        await session.commit()
    logger.info("permissions_seeded", inserted=inserted, updated=updated)
    print(f"✓ permissions: {inserted} inserted, {updated} updated")


if __name__ == "__main__":
    asyncio.run(run())
