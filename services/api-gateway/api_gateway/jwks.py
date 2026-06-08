"""JWKS fetcher + JWT validator.

Fetches the JWKS from auth-service once, caches in-process for TTL seconds,
and refreshes lazily on cache miss + on `kid` not found (handles rotation).

Local validation = fast (no backend call per request). We still consult Redis
for the JTI blacklist (shared with auth-service).
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import jwt
import structlog
from jwt import PyJWKSet
from jwt.algorithms import RSAAlgorithm

from osint_common.errors import AuthenticationError

from api_gateway.config import Settings

logger = structlog.get_logger(__name__)

ALLOWED_ALGS = ("RS256",)


@dataclass(slots=True)
class _JWKSCache:
    keys_by_kid: dict[str, Any] = field(default_factory=dict)
    fetched_at: float = 0.0


@dataclass(slots=True)
class JWKSValidator:
    """Fetch + cache JWKS, then validate JWTs against it.

    Thread/coroutine-safe via an asyncio.Lock around refresh.
    """

    settings: Settings
    _cache: _JWKSCache = field(default_factory=_JWKSCache)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def _is_fresh(self) -> bool:
        return (time.time() - self._cache.fetched_at) < self.settings.JWKS_CACHE_TTL_SECONDS

    async def _refresh(self) -> None:
        url = self.settings.AUTH_SERVICE_URL.rstrip("/") + self.settings.JWKS_FETCH_PATH
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            doc = response.json()
        jwks = PyJWKSet.from_dict(doc)
        # Recent PyJWT versions return a ready-to-use `cryptography` public-key
        # object directly from `PyJWK.key` (the old jwcrypto-style indirection
        # with `.export(as_dict=True)` was removed). We can pass it straight to
        # `jwt.decode(...)`, so no re-import via `RSAAlgorithm.from_jwk` is
        # needed — and indeed that path crashes ("RSAPublicKey has no
        # attribute 'export'") on cryptography ≥ 43.
        self._cache.keys_by_kid = {j.key_id: j.key for j in jwks.keys}
        self._cache.fetched_at = time.time()
        logger.info("jwks_refreshed", kids=list(self._cache.keys_by_kid.keys()))

    async def _key_for(self, kid: str) -> Any:
        if kid in self._cache.keys_by_kid and self._is_fresh():
            return self._cache.keys_by_kid[kid]
        async with self._lock:
            # Re-check after acquiring the lock
            if kid in self._cache.keys_by_kid and self._is_fresh():
                return self._cache.keys_by_kid[kid]
            await self._refresh()
        if kid not in self._cache.keys_by_kid:
            raise AuthenticationError("unknown kid")
        return self._cache.keys_by_kid[kid]

    async def validate(self, token: str) -> dict[str, Any]:
        """Strict RS256 validation. Returns claims on success, raises AuthenticationError on any failure."""
        try:
            unverified_header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as e:
            raise AuthenticationError("invalid token") from e

        alg = unverified_header.get("alg")
        if alg not in ALLOWED_ALGS:
            raise AuthenticationError("invalid token algorithm")
        kid = unverified_header.get("kid")
        if not kid:
            raise AuthenticationError("missing kid")

        public_key = await self._key_for(kid)

        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                public_key,
                algorithms=list(ALLOWED_ALGS),
                audience=self.settings.JWT_AUDIENCE,
                issuer=self.settings.JWT_ISSUER,
                options={"require": ["exp", "iat", "nbf", "sub", "jti", "iss", "aud"]},
            )
        except jwt.ExpiredSignatureError as e:
            raise AuthenticationError("token expired") from e
        except jwt.PyJWTError as e:
            raise AuthenticationError("invalid token") from e

        return claims
