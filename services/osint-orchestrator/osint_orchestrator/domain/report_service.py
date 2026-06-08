"""Report generation — turns a completed scan into a narrative MD report.

Triggered from `scan_executor.py` after the last engine completes. Also
exposed via POST /scans/{id}/report (manual regeneration by an analyst).

Failure handling:
- If the entire LLM chain falls over, we DON'T mark the scan failed —
  the engine data is valid on its own. We just leave `reports` empty;
  the SPA shows "Rapport indisponible, ré-essayer".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import httpx
import structlog
from pydantic import BaseModel, ConfigDict, Field
from redis.asyncio import Redis

from osint_common.llm.base import LLMError
from osint_common.llm.router import LLMRouter
from osint_orchestrator.db.models import Scan, ScanRun, Target
from osint_orchestrator.domain.fallback_report import (
    FALLBACK_MODEL,
    FALLBACK_PROMPT_VERSION,
    FALLBACK_PROVIDER,
    build_fallback_report,
)
from osint_orchestrator.domain.knowledge import MatchedKnowledge, match_for_dns
from osint_orchestrator.domain.llm_context_builder import (
    SanitizedContext,
    build_context,
)
from osint_orchestrator.domain.prompts import (
    REPORT_PROMPT_VERSION,
    REPORT_SYSTEM,
)
from osint_orchestrator.domain.scoring import compute_score
from osint_orchestrator.domain.web_search import WebRef, web_search
from osint_orchestrator.repositories.reports import ReportRepository

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# LLM output schema — what we ask the model to return
# ---------------------------------------------------------------------------
class ReportLLMOutput(BaseModel):
    """Validated LLM response.

    `extra="ignore"` (not "forbid") because free-tier models routinely leak
    helper fields like `reasoning`, `thoughts`, `notes`. We just drop them
    and keep the useful ones rather than rejecting the whole reply.

    `min_length=1` (not 10/80) so a tersely-correct response isn't rejected
    when the schema is the only thing wrong with it.
    """

    model_config = ConfigDict(extra="ignore")
    # exec_summary_md is the MANAGER view (150-300 words plain language).
    # Capped generously so the model can give exec context + asks.
    exec_summary_md: str = Field(..., min_length=1, max_length=2000)
    # body_md is the TECHNICAL view (per-engine sections, sourced).
    # Bumped to fit a multi-engine breakdown — French is token-heavy.
    body_md: str = Field(..., min_length=20, max_length=12000)


@dataclass(slots=True)
class GeneratedReport:
    body_md: str
    exec_summary_md: str
    citations: list[dict]
    provider: str
    model: str
    prompt_version: str


# Match all three citation namespaces in one pass.
# Group 1 = full marker (e.g. "src_1", "ref_dmarc_2", "web_3")
_CITATION_RE = re.compile(r"\[\^((?:src|web)_\d+|ref_[a-z0-9_]+)\]")


def _extract_citations(body_md: str, ctx: SanitizedContext) -> list[dict]:
    """Resolve every marker to a {marker, source_type, source_id, label, url}.

    Markers not in the source_map are dropped silently (the LLM hallucinated
    a citation — better to ignore than to point at nothing).
    """
    seen: set[str] = set()
    out: list[dict] = []
    for match in _CITATION_RE.finditer(body_md):
        marker = match.group(1)
        if marker in seen:
            continue
        seen.add(marker)
        target = ctx.source_map.get(marker)
        if target is None:
            continue
        out.append(
            {
                "marker": marker,
                "source_type": target.source_type,
                "source_id": target.source_id,
                "label": target.label,
                "url": target.url,
            }
        )
    return out


def _build_web_search_query(matched: list[MatchedKnowledge]) -> str | None:
    """Pick at most ONE web search query per report.

    Strategy: the most-severe triggered signal across all matched topics
    becomes the query. Returns None if nothing actionable was found.
    """
    severity_order = {"critical": 3, "high": 2, "medium": 1, "ok": 0, "info": 0}
    best: tuple[int, str] | None = None
    for mk in matched:
        for sig in mk.triggered_signals:
            score = severity_order.get(sig.severity, 0)
            if score == 0:
                continue
            if best is None or score > best[0]:
                best = (score, f"{mk.entry.title} {sig.id} best practices")
    return best[1] if best else None


async def _fetch_web_refs(
    matched: list[MatchedKnowledge],
    *,
    http: httpx.AsyncClient | None,
    redis: Redis | None,
    org_id: str,
) -> list[WebRef]:
    """Best-effort web search; returns [] silently on any failure."""
    if http is None or redis is None:
        return []
    query = _build_web_search_query(matched)
    if not query:
        return []
    try:
        return await web_search(
            query=query,
            org_id=org_id,
            http=http,
            redis=redis,
            max_results=3,
        )
    except Exception:
        logger.exception("web_search_unexpected_error")
        return []


def _collect_dns_outputs(runs: list[ScanRun]) -> list[dict[str, Any]]:
    """Return every successful DNS run's normalised payload."""
    out: list[dict[str, Any]] = []
    for r in runs:
        if r.status != "done":
            continue
        if r.engine_slug != "dns":
            continue
        if not r.normalized_output_json:
            continue
        out.append(r.normalized_output_json)
    return out


class ReportService:
    def __init__(self, router: LLMRouter, repo: ReportRepository) -> None:
        self._router = router
        self._repo = repo

    async def generate(
        self,
        *,
        target: Target,
        scan: Scan,
        runs: list[ScanRun],
        org_id: str,
        http: httpx.AsyncClient | None = None,
        redis: Redis | None = None,
    ) -> GeneratedReport | None:
        """Build context, call LLM, parse citations, persist. Returns None on
        catastrophic LLM failure (every provider in the chain failed).

        Knowledge refs are ALWAYS injected (free, deterministic, local).
        Web refs are injected ONLY when both `http` and `redis` are provided
        — typically the regenerate endpoint, not the auto post-scan path.
        """
        # 1. Match knowledge against every DNS output.
        knowledge: list[MatchedKnowledge] = []
        for dns_out in _collect_dns_outputs(runs):
            knowledge.extend(match_for_dns(dns_out))

        # 2. Optional live web refs (1 query max per report).
        web_refs = await _fetch_web_refs(knowledge, http=http, redis=redis, org_id=org_id)

        # 3. Build sanitized context with everything.
        ctx = build_context(
            target=target,
            scan=scan,
            runs=runs,
            knowledge=knowledge,
            web_refs=web_refs,
        )
        usable = [r for r in ctx.runs if r["status"] == "done" and r.get("data")]
        if not usable:
            # No engine produced data. Persist an honest "no data" report
            # rather than returning None — the SPA needs SOMETHING to render,
            # otherwise the user is stuck in polling-loop hell.
            logger.info("report_skipped_no_data_using_stub", scan_id=str(scan.id))
            return await self._persist_no_data_stub(
                target=target,
                scan=scan,
                runs=runs,
            )

        # 4. Call the LLM.
        try:
            resp = await self._router.chat_structured(
                system=REPORT_SYSTEM,
                user=ctx.to_user_prompt(),
                schema=ReportLLMOutput,
                prompt_version=REPORT_PROMPT_VERSION,
                temperature=0.2,
                # Bumped: now produces TWO outputs in one call (manager + technical),
                # and technical sections need room per engine.
                max_tokens=4500,
            )
            # Defence-in-depth: the stub provider returns `model_construct()`
            # which creates a Pydantic instance with NO fields set. Reading
            # `.body_md` on it raises AttributeError. Treat any such empty/
            # partial parse as an LLM failure so we go through the fallback
            # path rather than crashing.
            parsed_check: ReportLLMOutput = resp.parsed
            if not getattr(parsed_check, "body_md", None) or not getattr(
                parsed_check, "exec_summary_md", None
            ):
                raise LLMError(
                    f"{resp.provider}: provider returned an empty/partial response",
                )
        except LLMError as e:
            # Every LLM provider in the chain failed (or produced unusable
            # output). Persist the deterministic fallback so the user still
            # sees a useful report — built from the same knowledge signals
            # the LLM would have seen.
            logger.warning(
                "report_llm_failed_using_fallback",
                scan_id=str(scan.id),
                error=str(e),
            )
            return await self._persist_fallback(
                target=target,
                scan=scan,
                knowledge=knowledge,
                runs=runs,
            )

        parsed: ReportLLMOutput = resp.parsed
        citations = _extract_citations(parsed.body_md, ctx)
        # The exec summary may also carry citations — fold them in.
        citations += [
            c
            for c in _extract_citations(parsed.exec_summary_md, ctx)
            if c["marker"] not in {x["marker"] for x in citations}
        ]

        await self._repo.upsert(
            scan_id=scan.id,
            body_md=parsed.body_md,
            exec_summary_md=parsed.exec_summary_md,
            citations_json=citations,
            provider=resp.provider,
            model=resp.model,
            prompt_version=resp.prompt_version,
        )
        logger.info(
            "report_generated",
            scan_id=str(scan.id),
            provider=resp.provider,
            model=resp.model,
            citations=len(citations),
            knowledge_refs=sum(len(mk.entry.refs) for mk in knowledge),
            web_refs=len(web_refs),
            latency_ms=resp.latency_ms,
        )
        return GeneratedReport(
            body_md=parsed.body_md,
            exec_summary_md=parsed.exec_summary_md,
            citations=citations,
            provider=resp.provider,
            model=resp.model,
            prompt_version=resp.prompt_version,
        )

    async def _persist_no_data_stub(
        self,
        *,
        target: Target,
        scan: Scan,
        runs: list[ScanRun],
    ) -> GeneratedReport:
        """Persist a report when NO engine returned usable data.

        Honest stub — explains the situation per engine (failed / skipped /
        no payload) so the user understands why there's nothing to narrate,
        and points them at the Aperçu tab for the raw run details.
        """
        lines: list[str] = []
        lines.append(
            f"**TL;DR** — Aucun moteur n'a retourné de données exploitables "
            f"pour **{target.value}**. Le scan a tourné mais n'a rien produit "
            f"d'analysable.",
        )
        lines.append("")
        lines.append("## État des moteurs")
        if not runs:
            lines.append("- Aucun moteur exécuté.")
        else:
            for r in runs:
                if r.status == "done":
                    lines.append(f"- `{r.engine_slug}` — terminé mais payload vide.")
                elif r.status == "failed":
                    err = (r.error_msg or "raison inconnue").replace("`", "'")[:200]
                    lines.append(f"- `{r.engine_slug}` — **échec** : {err}")
                elif r.status == "skipped":
                    lines.append(f"- `{r.engine_slug}` — ignoré.")
                else:
                    lines.append(f"- `{r.engine_slug}` — statut `{r.status}`.")
        lines.append("")
        lines.append("## Pistes")
        lines.append(
            "- Vérifie l'onglet **Aperçu** pour le message d'erreur exact de chaque moteur.",
        )
        lines.append(
            "- Si tous les moteurs ont échoué : problème réseau côté plateforme, "
            "ou cible invalide (domaine inexistant, IP non routable).",
        )
        lines.append(
            "- Relance un nouveau scan une fois la cause identifiée.",
        )
        body_md = "\n".join(lines)
        summary = (
            f"**TL;DR** — Aucun moteur n'a retourné de données pour "
            f"**{target.value}**. Consulte l'onglet Aperçu pour les détails."
        )
        await self._repo.upsert(
            scan_id=scan.id,
            body_md=body_md,
            exec_summary_md=summary,
            citations_json=[],
            provider=FALLBACK_PROVIDER,
            model="no-data-stub-v1",
            prompt_version=FALLBACK_PROMPT_VERSION,
        )
        logger.info("report_no_data_stub_persisted", scan_id=str(scan.id))
        return GeneratedReport(
            body_md=body_md,
            exec_summary_md=summary,
            citations=[],
            provider=FALLBACK_PROVIDER,
            model="no-data-stub-v1",
            prompt_version=FALLBACK_PROMPT_VERSION,
        )

    async def _persist_fallback(
        self,
        *,
        target: Target,
        scan: Scan,
        knowledge: list[MatchedKnowledge],
        runs: list[ScanRun],
    ) -> GeneratedReport:
        """Build + persist the deterministic fallback report. Always succeeds
        (no network, no validation). Logged separately so ops can spot when
        we're running on fallback in production."""
        score = compute_score(knowledge)
        fb = build_fallback_report(
            target_value=target.value,
            knowledge=knowledge,
            score=score,
            runs=runs,
        )
        await self._repo.upsert(
            scan_id=scan.id,
            body_md=fb.body_md,
            exec_summary_md=fb.exec_summary_md,
            citations_json=fb.citations,
            provider=FALLBACK_PROVIDER,
            model=FALLBACK_MODEL,
            prompt_version=FALLBACK_PROMPT_VERSION,
        )
        logger.info(
            "report_fallback_persisted",
            scan_id=str(scan.id),
            citations=len(fb.citations),
            triggered_signals=sum(len(mk.triggered_signals) for mk in knowledge),
            score=score.total,
            grade=score.grade,
        )
        return GeneratedReport(
            body_md=fb.body_md,
            exec_summary_md=fb.exec_summary_md,
            citations=fb.citations,
            provider=FALLBACK_PROVIDER,
            model=FALLBACK_MODEL,
            prompt_version=FALLBACK_PROMPT_VERSION,
        )
