"""Engine / Tool SDK for OSINTIA moteurs.

Public surface:

- Protocols + dataclasses from `base`: `Engine`, `Tool`, `TargetRef`,
  `TargetType`, `ToolResult`, `EngineOutput`, `RawSource`.
- `EngineRunner` + `EngineRunResult` from `runner`.
- Discovery helpers from `registry`.
- Exceptions from `exceptions`.

TODO (deps to add manually to libs/osint-common/pyproject.toml if absent):
    dnspython>=2.6        # TXT parsing helpers
    httpx>=0.27           # already present
    structlog>=24         # already present
    pydantic>=2.5         # already present
"""

from __future__ import annotations

from .base import (
    Engine,
    EngineContext,
    EngineOutput,
    RawSource,
    TargetRef,
    TargetType,
    Tool,
    ToolContext,
    ToolResult,
)
from .exceptions import ActiveScanAttemptError, EngineError, ToolError
from .registry import discover_engines, discover_families
from .runner import EngineRunner, EngineRunResult

__all__ = [
    "ActiveScanAttemptError",
    "Engine",
    "EngineContext",
    "EngineError",
    "EngineOutput",
    "EngineRunResult",
    "EngineRunner",
    "RawSource",
    "TargetRef",
    "TargetType",
    "Tool",
    "ToolContext",
    "ToolError",
    "ToolResult",
    "discover_engines",
    "discover_families",
]
