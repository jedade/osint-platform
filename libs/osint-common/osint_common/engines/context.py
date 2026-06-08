"""Context objects passed to tools and engines by the runner.

Kept as Protocols (structural typing) so service code can inject whatever
container it likes (FastAPI Depends-built objects, plain dataclasses, etc.)
as long as the attributes are present.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable

import httpx
from redis.asyncio import Redis


@runtime_checkable
class ToolContext(Protocol):
    """Dependency bag for a single tool invocation.

    `http` MUST already be allowlist-enforced (SSRF guard, egress proxy, etc.)
    by the runner / service wiring. Tools never construct their own client.
    """

    http: httpx.AsyncClient
    redis: Redis | None
    settings: Mapping[str, Any]


@runtime_checkable
class EngineContext(Protocol):
    """Dependency bag for an engine run.

    The runner re-uses the same `http`/`redis` for every tool by wrapping this
    into a per-tool `ToolContext` (see `runner.EngineRunner`).
    """

    http: httpx.AsyncClient
    redis: Redis | None
    settings: Mapping[str, Any]
