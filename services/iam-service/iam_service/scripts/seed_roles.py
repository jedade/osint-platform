"""Idempotent seed: create system roles and bind their permissions."""

from __future__ import annotations

import asyncio

import structlog

from iam_service.db.session import SessionFactory
from iam_service.domain.permissions_catalog import ROLES
from iam_service.repositories.permissions import PermissionRepository
from iam_service.repositories.roles import RoleRepository

logger = structlog.get_logger(__name__)


async def run() -> None:
    async with SessionFactory() as session:
        perms_repo = PermissionRepository(session)
        roles_repo = RoleRepository(session)

        for role_def in ROLES:
            existing = await roles_repo.get_system_by_slug(role_def.slug)
            if existing is None:
                role = await roles_repo.create_system(
                    slug=role_def.slug,
                    name=role_def.name,
                    description=role_def.description,
                )
                action = "created"
            else:
                existing.name = role_def.name
                existing.description = role_def.description
                role = existing
                action = "updated"

            perms = await perms_repo.get_many_by_slugs(list(role_def.permissions))
            missing = set(role_def.permissions) - {p.slug for p in perms}
            if missing:
                raise RuntimeError(
                    f"role {role_def.slug} references unknown permissions: {missing}"
                )
            await roles_repo.replace_permissions(role.id, [p.id for p in perms])

            logger.info("role_seeded", slug=role_def.slug, action=action, perm_count=len(perms))
            print(f"✓ role {role_def.slug}: {action}, {len(perms)} permissions")

        await session.commit()


if __name__ == "__main__":
    asyncio.run(run())
