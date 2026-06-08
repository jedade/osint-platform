"""RBAC lookup: given (user_id, org_id), return the active permission set.

Cached in Redis for short windows to keep hot-path latency low; cache is
invalidated on any role / membership / permission write.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from redis.asyncio import Redis

from iam_service.repositories.memberships import MembershipRepository


@dataclass(slots=True)
class RBACService:
    memberships: MembershipRepository
    redis: Redis
    cache_ttl_seconds: int = 60
    namespace: str = "iam:rbac"

    def _key(self, user_id: UUID, org_id: UUID) -> str:
        return f"{self.namespace}:{user_id}:{org_id}"

    async def get_permissions(
        self, *, user_id: UUID, organization_id: UUID
    ) -> tuple[str | None, list[str]]:
        cache_key = self._key(user_id, organization_id)
        cached = await self.redis.get(cache_key)
        if cached:
            # cached layout: role_slug, then a pipe, then comma-separated perms
            text = cached if isinstance(cached, str) else cached.decode()
            cached_role, _, perms = text.partition("|")
            return (cached_role or None), [p for p in perms.split(",") if p]

        role, slugs = await self.memberships.permissions_for(organization_id, user_id)
        role_slug = role.slug if role else None
        await self.redis.set(
            cache_key,
            f"{role_slug or ''}|{','.join(slugs)}",
            ex=self.cache_ttl_seconds,
        )
        return role_slug, slugs

    async def invalidate(self, *, user_id: UUID, organization_id: UUID) -> None:
        await self.redis.delete(self._key(user_id, organization_id))

    async def invalidate_org(self, *, organization_id: UUID) -> None:
        """When a role's permission set changes, invalidate every user in the org.

        Phase 3 strategy: blunt SCAN+DEL by org_id suffix. Future: maintain a
        per-org Redis set of user_ids to invalidate.
        """
        pattern = f"{self.namespace}:*:{organization_id}"
        async for key in self.redis.scan_iter(match=pattern, count=200):
            await self.redis.delete(key)
