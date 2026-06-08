"""JWT revocation list backed by Redis.

When a token must be invalidated before its natural `exp` (logout, password
change, admin force-logout), its `jti` goes into a Redis set with TTL = exp.
The api-gateway checks this on every JWT validation.
"""

from __future__ import annotations

from dataclasses import dataclass

from redis.asyncio import Redis


@dataclass(slots=True)
class JTIBlacklist:
    redis: Redis
    namespace: str = "jwt:revoked"

    async def revoke(self, jti: str, ttl_seconds: int) -> None:
        key = f"{self.namespace}:{jti}"
        await self.redis.set(key, "1", ex=max(1, ttl_seconds))

    async def is_revoked(self, jti: str) -> bool:
        return (await self.redis.exists(f"{self.namespace}:{jti}")) > 0
