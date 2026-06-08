"""Redis-backed sliding-window rate limiter (ASVS V2 / API4).

Algorithm:
- One sorted set per (key, window) — score = unix timestamp, member = unique id.
- Each hit appends + trims members older than the window.
- The set's cardinality is the current count.
- TTL is set so empty sets get cleaned up.

This is more accurate than a fixed-window counter and cheap enough for our
volumes.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass

from redis.asyncio import Redis

from osint_common.errors import RateLimitError


@dataclass(slots=True)
class RateLimiter:
    redis: Redis
    namespace: str = "ratelimit"

    async def check_and_increment(
        self,
        *,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> None:
        """Raise RateLimitError(retry_after_seconds) if the key is over its limit."""
        full_key = f"{self.namespace}:{key}"
        now_ms = int(time.time() * 1000)
        window_ms = window_seconds * 1000
        cutoff = now_ms - window_ms

        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.zremrangebyscore(full_key, "-inf", cutoff)
            pipe.zadd(full_key, {f"{now_ms}:{secrets.token_hex(4)}": now_ms})
            pipe.zcard(full_key)
            pipe.expire(full_key, window_seconds)
            _, _, count, _ = await pipe.execute()

        if int(count) > limit:
            # Look up the oldest entry to compute Retry-After
            oldest = await self.redis.zrange(full_key, 0, 0, withscores=True)
            retry_after = window_seconds
            if oldest:
                _, oldest_score = oldest[0]  # type: ignore[str-unpack]  # redis zrange withscores
                retry_after = max(1, int((float(oldest_score) + window_ms - now_ms) // 1000))
            raise RateLimitError(
                "too many requests",
                retry_after_seconds=retry_after,
            )

    async def reset(self, key: str) -> None:
        await self.redis.delete(f"{self.namespace}:{key}")
