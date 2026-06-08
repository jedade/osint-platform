"""Concrete runner that drives one engine against one target.

Responsibilities:

1. Validate the target type is one this engine accepts.
2. Instantiate each registered tool and fan out fetches in parallel.
3. Enforce the passive-only invariant (no tool may declare the target's host
   as an allowed upstream) — violation raises `ActiveScanAttemptError`.
4. Apply `engine.timeout_seconds` as a hard per-engine ceiling.
5. Collapse `ToolError`s into the failed-tools list (soft fail). Anything
   else propagates.
6. If fewer than `requires_at_least` tools succeed, return an EngineRunResult
   with `output=None` (the caller decides whether to retry / surface).
7. Otherwise call `engine.normalize()` and return the structured output.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

import structlog

from .base import (
    Engine,
    EngineContext,
    EngineOutput,
    RawSource,
    TargetRef,
    Tool,
    ToolResult,
)
from .exceptions import ActiveScanAttemptError, EngineError, ToolError

_log = structlog.get_logger(__name__)


@dataclass(slots=True)
class EngineRunResult:
    """Aggregated outcome of a single engine run."""

    engine_slug: str
    target: TargetRef
    succeeded_tools: list[str]
    failed_tools: list[tuple[str, str]]
    output: EngineOutput | None
    raw_sources: list[RawSource]
    started_at: datetime
    finished_at: datetime


class EngineRunner:
    """Drives ONE engine against ONE target.

    Not a Protocol — concrete orchestration logic. The `ctx_factory` is called
    once per `run()` so callers can scope an `httpx.AsyncClient` to the run.
    """

    def __init__(
        self,
        engine_cls: type[Engine],
        *,
        ctx_factory: Callable[[], EngineContext],
    ) -> None:
        self._engine_cls = engine_cls
        self._ctx_factory = ctx_factory
        self._engine = engine_cls()  # type: ignore[call-arg]

    async def run(self, target: TargetRef) -> EngineRunResult:
        eng = self._engine_cls
        started_at = datetime.now(timezone.utc)

        if target.type not in eng.target_types:
            raise EngineError(
                f"engine {eng.slug!r} does not accept target type {target.type.value!r}"
            )

        ctx = self._ctx_factory()
        target_host = _extract_host(target.value)

        coros = [
            self._run_tool(tool_cls, target, ctx, target_host)
            for tool_cls in eng.tools
        ]
        # `asyncio.wait_for` is per-engine, not per-tool. Tools also enforce
        # their own per-request HTTP timeout via the shared httpx client.
        try:
            outcomes = await asyncio.wait_for(
                asyncio.gather(*coros, return_exceptions=True),
                timeout=eng.timeout_seconds,
            )
        except asyncio.TimeoutError:
            outcomes = [TimeoutError("engine timeout")] * len(coros)

        succeeded: list[str] = []
        failed: list[tuple[str, str]] = []
        successful_results: list[ToolResult] = []
        raw_sources: list[RawSource] = []

        for tool_cls, outcome in zip(eng.tools, outcomes, strict=True):
            slug = tool_cls.slug
            if isinstance(outcome, ActiveScanAttemptError):
                # Hard invariant breach — never swallow.
                raise outcome
            if isinstance(outcome, BaseException):
                msg = f"{type(outcome).__name__}: {outcome}"
                failed.append((slug, msg))
                _log.warning(
                    "tool_failed",
                    engine=eng.slug,
                    tool=slug,
                    target=target.value,
                    error=msg,
                )
                continue
            succeeded.append(slug)
            successful_results.append(outcome)
            raw_sources.extend(outcome.raw_sources)
            _log.info(
                "tool_succeeded",
                engine=eng.slug,
                tool=slug,
                target=target.value,
            )

        output: EngineOutput | None = None
        if len(succeeded) >= eng.requires_at_least:
            output = await self._engine.normalize(successful_results, target)
        else:
            _log.warning(
                "engine_insufficient_tools",
                engine=eng.slug,
                target=target.value,
                succeeded=len(succeeded),
                requires_at_least=eng.requires_at_least,
            )

        return EngineRunResult(
            engine_slug=eng.slug,
            target=target,
            succeeded_tools=succeeded,
            failed_tools=failed,
            output=output,
            raw_sources=raw_sources,
            started_at=started_at,
            finished_at=datetime.now(timezone.utc),
        )

    async def _run_tool(
        self,
        tool_cls: type[Tool],
        target: TargetRef,
        ctx: EngineContext,
        target_host: str,
    ) -> ToolResult:
        if not tool_cls.allowed_hosts:
            raise ToolError(f"tool {tool_cls.slug!r} declares no allowed_hosts")
        if not tool_cls.passive:
            raise ActiveScanAttemptError(
                f"tool {tool_cls.slug!r} is not declared passive"
            )
        # The target itself must NEVER be the upstream — that would mean we are
        # connecting to the asset under investigation.
        if target_host and target_host in {h.lower() for h in tool_cls.allowed_hosts}:
            raise ActiveScanAttemptError(
                f"tool {tool_cls.slug!r} allowed_hosts include the target {target_host!r}"
            )

        instance = tool_cls()  # type: ignore[call-arg]
        try:
            return await instance.fetch(target, ctx)  # type: ignore[arg-type]
        except ToolError:
            raise
        except ActiveScanAttemptError:
            raise
        except (asyncio.TimeoutError, TimeoutError) as e:
            raise ToolError(f"timeout: {e}") from e
        except Exception as e:  # noqa: BLE001 — bound to the tool boundary
            raise ToolError(f"unexpected: {type(e).__name__}: {e}") from e


def _extract_host(value: str) -> str:
    """Best-effort host extraction for the no-active check.

    For DOMAIN / IP targets, `value` IS the host. For EMAIL it is the part
    after '@'. For other target types we return "" (no host to check).
    """
    v = value.strip().lower()
    if "@" in v:
        return v.rsplit("@", 1)[1]
    # Strip scheme/path if a caller passed a URL by mistake.
    if "://" in v:
        v = v.split("://", 1)[1]
    if "/" in v:
        v = v.split("/", 1)[0]
    return v
