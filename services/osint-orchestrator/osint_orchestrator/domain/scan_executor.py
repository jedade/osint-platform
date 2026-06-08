"""Scan execution — runs in-process via FastAPI BackgroundTasks for the MVP.

Sprint 1 deliberately skips the arq queue: a `POST /scans` returns 201 + a
scan_id, the BG task immediately drives the engines and persists results. This
is good enough for one user driving a 47-tool scan on a domain (worst case ~6s
of HTTP fan-out), and keeps the dev stack small.

Sprint 2 swaps this out for `arq` workers reading from Redis with no API
contract change — the route still creates the rows and enqueues; only the
"who actually runs" changes.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from osint_common.engines.base import TargetRef, TargetType
from osint_common.engines.registry import discover_engines
from osint_common.engines.runner import EngineRunner
from osint_common.llm.router import LLMRouter
from osint_orchestrator.db.models import ScanStatus
from osint_orchestrator.domain.knowledge import match_for_dns
from osint_orchestrator.domain.report_service import ReportService
from osint_orchestrator.domain.scoring import compute_score
from osint_orchestrator.repositories.raw_blobs import RawBlobRepository
from osint_orchestrator.repositories.reports import ReportRepository
from osint_orchestrator.repositories.scan_runs import ScanRunRepository
from osint_orchestrator.repositories.scan_scores import ScanScoreRepository
from osint_orchestrator.repositories.scans import ScanRepository
from osint_orchestrator.repositories.targets import TargetRepository

logger = structlog.get_logger(__name__)

# Cache the engine registry once per process — discovery walks importlib.
_ENGINE_REGISTRY: dict[str, type] | None = None


def _registry() -> dict[str, type]:
    global _ENGINE_REGISTRY
    if _ENGINE_REGISTRY is None:
        _ENGINE_REGISTRY = discover_engines()
    return _ENGINE_REGISTRY


class _ToolCtx:
    """Lightweight ToolContext implementation. The SDK accepts any object that
    quacks like the Protocol — we don't need to import the Protocol here."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http
        self.redis = None
        self.settings: dict[str, object] = {}


class _EngineCtx:
    """Implémente le Protocol EngineContext (http / redis / settings)."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http
        self.redis: Redis | None = None
        self.settings: Mapping[str, Any] = {}


async def execute_scan(
    *,
    scan_id: UUID,
    session_factory: async_sessionmaker,
    llm_router: LLMRouter | None = None,
) -> None:
    """Drives one scan from queued → completed/failed.

    Owns its own DB session(s) — this is called from a BG task that runs
    AFTER the HTTP response is returned, so request.state.db is long gone.
    """
    log = logger.bind(scan_id=str(scan_id))
    log.info("scan_execute_start")

    # 1. Load the scan + target (own session, short-lived)
    async with session_factory() as session:
        scans = ScanRepository(session)
        targets = TargetRepository(session)
        scan = await scans.get(scan_id)
        if scan is None:
            log.warning("scan_execute_not_found")
            return
        target = await targets.get(scan.target_id)
        if target is None:
            await scans.mark_status(scan_id, ScanStatus.FAILED, error="target not found")
            await session.commit()
            return
        engine_slugs = list(scan.requested_engine_slugs)
        target_ref = TargetRef(type=TargetType(target.type), value=target.value)
        await scans.mark_running(scan_id)
        await session.commit()

    registry = _registry()

    # 2. Run each engine (sequential for MVP — parallelism comes with arq).
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as http:
        for engine_slug in engine_slugs:
            engine_cls = registry.get(engine_slug)
            if engine_cls is None:
                # Engine not present in this build → record failure and move on.
                async with session_factory() as session:
                    runs = ScanRunRepository(session)
                    rows = await runs.list_for_scan(scan_id)
                    matching = next((r for r in rows if r.engine_slug == engine_slug), None)
                    if matching is not None:
                        await runs.mark_failed(
                            matching.id,
                            error=f"engine '{engine_slug}' not registered",
                        )
                    await session.commit()
                continue

            await _run_one_engine(
                scan_id=scan_id,
                engine_slug=engine_slug,
                engine_cls=engine_cls,
                target=target_ref,
                http=http,
                session_factory=session_factory,
            )

    # 3. Compute deterministic security score (knowledge-only, no LLM).
    # This runs ALWAYS (no API key needed) so users get a score even when
    # the LLM provider chain is down.
    async with session_factory() as session:
        runs_repo = ScanRunRepository(session)
        scans_repo = ScanRepository(session)
        targets_repo = TargetRepository(session)
        scores_repo = ScanScoreRepository(session)
        all_runs = await runs_repo.list_for_scan(scan_id)
        any_done = any(r.status == "done" for r in all_runs)
        scan_row = await scans_repo.get(scan_id)
        if any_done and scan_row is not None:
            matched = []
            for r in all_runs:
                if r.status == "done" and r.engine_slug == "dns" and r.normalized_output_json:
                    matched.extend(match_for_dns(r.normalized_output_json))
            score = compute_score(matched)
            try:
                await scores_repo.upsert(
                    scan_id=scan_id,
                    org_id=scan_row.org_id,
                    target_id=scan_row.target_id,
                    total=score.total,
                    grade=score.grade,
                    breakdown_json=score.breakdown_dict(),
                    penalties_json=score.penalties_dict(),
                    rubric_version=score.rubric_version,
                )
                await session.commit()
                log.info("score_computed", total=score.total, grade=score.grade)
            except Exception:
                log.exception("score_persist_failed")
                await session.rollback()

    # 4. Aggregate (LLM report) — only when at least one engine succeeded
    # AND we have an LLM router configured. Done BEFORE marking completed
    # so the SPA never sees `status=completed` without a report ready.
    async with session_factory() as session:
        runs_repo = ScanRunRepository(session)
        scans_repo = ScanRepository(session)
        targets_repo = TargetRepository(session)
        all_runs = await runs_repo.list_for_scan(scan_id)
        any_done = any(r.status == "done" for r in all_runs)
        if any_done and llm_router is not None:
            await scans_repo.mark_status(scan_id, ScanStatus.AGGREGATING)
            await session.commit()
            scan_row = await scans_repo.get(scan_id)
            target_row = await targets_repo.get(scan_row.target_id) if scan_row else None
            if scan_row is not None and target_row is not None:
                reports_repo = ReportRepository(session)
                service = ReportService(router=llm_router, repo=reports_repo)
                try:
                    # Auto path: knowledge always-on, web_search disabled
                    # (we don't burn rate-limit on every scan; users get web
                    # refs via the "Régénérer" button or chat).
                    await service.generate(
                        target=target_row,
                        scan=scan_row,
                        runs=all_runs,
                        org_id=str(scan_row.org_id),
                    )
                    await session.commit()
                except Exception:
                    log.exception("aggregator_unexpected_error")
                    await session.rollback()

    # 5. Finalize the scan status.
    async with session_factory() as session:
        runs_repo = ScanRunRepository(session)
        scans_repo = ScanRepository(session)
        all_runs = await runs_repo.list_for_scan(scan_id)
        any_done = any(r.status == "done" for r in all_runs)
        all_failed = all(r.status == "failed" for r in all_runs)
        final = (
            ScanStatus.COMPLETED
            if any_done
            else ScanStatus.FAILED
            if all_failed
            else ScanStatus.COMPLETED
        )
        await scans_repo.mark_status(scan_id, final)
        await session.commit()
    log.info("scan_execute_done", final=final.value)


async def _run_one_engine(
    *,
    scan_id: UUID,
    engine_slug: str,
    engine_cls: type,
    target: TargetRef,
    http: httpx.AsyncClient,
    session_factory: async_sessionmaker,
) -> None:
    """Runs one engine_cls against `target`, persists scan_run + raw_blobs."""
    log = logger.bind(scan_id=str(scan_id), engine=engine_slug)

    # Find the matching ScanRun row
    async with session_factory() as session:
        runs = ScanRunRepository(session)
        rows = await runs.list_for_scan(scan_id)
        run_row = next((r for r in rows if r.engine_slug == engine_slug), None)
        if run_row is None:
            log.warning("run_row_missing")
            return
        run_id = run_row.id
        await runs.mark_running(run_id)
        await session.commit()

    started = time.monotonic()
    try:
        runner = EngineRunner(engine_cls, ctx_factory=lambda: _EngineCtx(http))
        result = await runner.run(target)
    except Exception as e:
        duration_ms = int((time.monotonic() - started) * 1000)
        log.exception("engine_runner_crashed")
        async with session_factory() as session:
            runs = ScanRunRepository(session)
            await runs.mark_failed(
                run_id, error=f"{type(e).__name__}: {e}", duration_ms=duration_ms
            )
            await session.commit()
        return

    duration_ms = int((time.monotonic() - started) * 1000)
    output_dict = (
        result.output.data.model_dump(mode="json")
        if (result.output and result.output.data)
        else None
    )
    tools_called = [{"slug": s, "ok": True} for s in result.succeeded_tools] + [
        {"slug": s, "ok": False, "error": err} for (s, err) in result.failed_tools
    ]

    async with session_factory() as session:
        runs = ScanRunRepository(session)
        blobs = RawBlobRepository(session)
        for blob in result.raw_sources:
            await blobs.create(
                scan_run_id=run_id,
                tool_slug=blob.tool_slug,
                fetched_at=blob.fetched_at
                if isinstance(blob.fetched_at, datetime)
                else datetime.now(UTC),
                content_type=blob.content_type,
                content=blob.content,
                citation_label=blob.citation_label,
            )
        await runs.mark_done(
            run_id,
            normalized_output_json=output_dict,
            tools_called_json=tools_called,
            duration_ms=duration_ms,
        )
        await session.commit()
    log.info(
        "engine_done",
        duration_ms=duration_ms,
        succeeded=len(result.succeeded_tools),
        failed=len(result.failed_tools),
    )
