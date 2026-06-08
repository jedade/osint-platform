"""Engine + Tool Protocols and core dataclasses.

An OSINTIA `moteur` (engine) orchestrates several `outils` (tools), aggregates
their normalized contributions, and emits a single typed `EngineOutput`
together with a per-finding attribution map. The deterministic confidence
score is computed downstream (>= 2 concordant tools = high) — the engine
itself only records which tools agreed on what.

Hard invariants (enforced by `EngineRunner`):

- `passive = True` for every tool — engines NEVER contact the target.
- `allowed_hosts` is a closed allowlist of the upstream APIs the tool may hit.
- The target FQDN/IP MUST NOT appear in `allowed_hosts` (no-active check).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Protocol, runtime_checkable

from pydantic import BaseModel

from .context import EngineContext, ToolContext


class TargetType(StrEnum):
    """Closed set of target types the platform reasons about."""

    DOMAIN = "domain"
    IP = "ip"
    EMAIL = "email"
    ORG = "org"
    PERSON = "person"


@dataclass(frozen=True, slots=True)
class TargetRef:
    """Immutable reference to a single OSINT target."""

    type: TargetType
    value: str


@dataclass(slots=True)
class RawSource:
    """Citable evidence emitted by a tool.

    Persisted as a `raw_blobs` row downstream; LLM narration must cite using
    `citation_label`.
    """

    tool_slug: str
    fetched_at: datetime
    content_type: str
    content: bytes
    citation_label: str


@dataclass(slots=True)
class ToolResult:
    """A single tool's contribution to its parent engine."""

    normalized: dict[str, Any]
    raw_sources: list[RawSource]
    tool_metadata: dict[str, Any]
    soft_errors: list[str] = field(default_factory=list)


@runtime_checkable
class Tool(Protocol):
    """Structural type for a tool.

    Concrete tools are classes (NOT instances) registered via
    `Engine.tools`; the runner instantiates them via `cls()`.

    Required ClassVars are the bare minimum the runner needs. The rest
    (description, homepage_url, repository_url, license, maintenance_status,
    last_update) are OPTIONAL — the seed script reads them via getattr and
    falls back to safe defaults. New tools should populate them for the
    OSINT Framework UI; legacy tools without them still work.
    """

    slug: ClassVar[str]
    name: ClassVar[str]
    publisher: ClassVar[str]
    allowed_hosts: ClassVar[frozenset[str]]
    passive: ClassVar[bool]
    free: ClassVar[bool]
    rate_limit_key: ClassVar[str]
    target_types: ClassVar[frozenset[TargetType]]

    async def fetch(self, target: TargetRef, ctx: ToolContext) -> ToolResult: ...


@dataclass(slots=True)
class EngineOutput:
    """Typed engine result + attribution map (finding_key -> tool slugs)."""

    data: BaseModel
    per_tool_attribution: dict[str, list[str]]


@runtime_checkable
class Engine(Protocol):
    """Structural type for an engine."""

    family: ClassVar[str]
    slug: ClassVar[str]
    name: ClassVar[str]
    description: ClassVar[str]
    version: ClassVar[str]
    target_types: ClassVar[frozenset[TargetType]]
    output_schema: ClassVar[type[BaseModel]]
    tools: ClassVar[tuple[type[Tool], ...]]
    requires_at_least: ClassVar[int]
    timeout_seconds: ClassVar[float]

    async def normalize(
        self, tool_results: list[ToolResult], target: TargetRef
    ) -> EngineOutput: ...


# Re-exported for callers that wire runners by hand. Kept in this module to
# avoid every consumer needing to know about `context.py`.
__all__ = [
    "Engine",
    "EngineContext",
    "EngineOutput",
    "RawSource",
    "TargetRef",
    "TargetType",
    "Tool",
    "ToolContext",
    "ToolResult",
]
