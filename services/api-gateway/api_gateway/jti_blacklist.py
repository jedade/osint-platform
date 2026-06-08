"""JTI blacklist lookup (shared Redis with auth-service)."""

from __future__ import annotations

from dataclasses import dataclass

from redis.asyncio import Redis


@dataclass(slots=True)
class JTIBlacklist:
    redis: Redis
    namespace: str = "jwt:revoked"

    async def is_revoked(self, jti: str) -> bool:
        return (await self.redis.exists(f"{self.namespace}:{jti}")) > 0
