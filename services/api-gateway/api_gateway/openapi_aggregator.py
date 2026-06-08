"""OpenAPI aggregator.

Fetches `/api/openapi.json` from each backend service on demand and merges
into a single spec served at `/api/openapi.json` on the gateway. Lazy-fetched
+ cached for `cache_ttl_seconds`.

Internal endpoints (`/internal/*`, `include_in_schema=False`) are already
excluded by each backend's FastAPI config; this aggregator simply joins what
the backends publish.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import structlog

from api_gateway.config import Settings

logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class _Cache:
    document: dict[str, Any] | None = None
    fetched_at: float = 0.0


@dataclass(slots=True)
class OpenAPIAggregator:
    settings: Settings
    cache_ttl_seconds: int = 300
    _cache: _Cache = field(default_factory=_Cache)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def get(self) -> dict[str, Any]:
        if self._cache.document and (time.time() - self._cache.fetched_at) < self.cache_ttl_seconds:
            return self._cache.document

        async with self._lock:
            if (
                self._cache.document
                and (time.time() - self._cache.fetched_at) < self.cache_ttl_seconds
            ):
                return self._cache.document
            merged = await self._fetch_and_merge()
            self._cache.document = merged
            self._cache.fetched_at = time.time()
            return merged

    async def _fetch_and_merge(self) -> dict[str, Any]:
        backends = [
            ("auth", self.settings.AUTH_SERVICE_URL),
            ("iam", self.settings.IAM_SERVICE_URL),
        ]
        merged: dict[str, Any] = {
            "openapi": "3.1.0",
            "info": {
                "title": "OSINT Platform API",
                "version": "1.0.0",
                "description": (
                    "Aggregated API surface from auth-service + iam-service. "
                    "All endpoints are reached via the api-gateway, which "
                    "validates JWTs locally against the JWKS published by "
                    "auth-service and enforces rate limits."
                ),
            },
            "servers": [{"url": self.settings.PUBLIC_API_URL}],
            "paths": {},
            "components": {
                "schemas": {},
                "securitySchemes": {
                    "BearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
                },
            },
            "tags": [],
        }
        for name, base in backends:
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.get(base.rstrip("/") + "/api/openapi.json")
                    resp.raise_for_status()
                    doc = resp.json()
            except Exception as e:
                logger.warning("openapi_fetch_failed", backend=name, error=str(e))
                continue
            for path, ops in doc.get("paths", {}).items():
                merged["paths"][path] = ops
            for k, v in (doc.get("components") or {}).get("schemas", {}).items():
                merged["components"]["schemas"][k] = v
            for tag in doc.get("tags") or []:
                if tag not in merged["tags"]:
                    merged["tags"].append(tag)
        return merged
