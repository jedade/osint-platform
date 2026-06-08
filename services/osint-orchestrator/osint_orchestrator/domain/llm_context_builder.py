"""Sanitized LLM context for report generation + chat.

Whitelist-only. Anything not explicitly added here NEVER reaches the LLM
provider — that includes raw_blobs, user emails, IP addresses, session IDs,
JWTs, request headers, audit trails.

Why a hard whitelist?
- The free LLM tier providers (Groq/Gemini/Cerebras/Mistral) are third parties.
  Their TOS allow caching prompts for abuse detection. Treat anything sent to
  them as "leaked to a third party" and minimise accordingly.
- GDPR/RGPD: minimisation principle (Art. 5.1.c) — collect/process only what
  is strictly necessary.

Citation tag scheme:
- `[^src_N]` — a scan_run that produced data (N = stable index in `runs`)
- `[^ref_X]` — a knowledge-base reference (X = `{entry_id}_{ref_index}`)
- `[^web_N]` — an authoritative external URL fetched on demand
Citations are resolved back to UUIDs/URLs by the parser; markers the LLM
makes up that don't exist in `source_map` are dropped.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from osint_orchestrator.db.models import Scan, ScanRun, Target
from osint_orchestrator.domain.knowledge import MatchedKnowledge
from osint_orchestrator.domain.web_search import WebRef


@dataclass(slots=True)
class CitationTarget:
    """What a citation marker resolves to. Persisted in `reports.citations_json`."""

    source_type: str  # 'scan_run' | 'knowledge' | 'web'
    source_id: str  # UUID for scan_run, ref_id slug for knowledge, URL for web
    label: str  # human label shown in the UI
    url: str | None = None  # external link (knowledge, web) or None (scan_run)


@dataclass(slots=True)
class SanitizedContext:
    """All fields go to the LLM. Anything not on this dataclass stays internal."""

    target_value: str
    target_type: str
    scan_profile: str
    scan_status: str
    runs: list[dict[str, Any]] = field(default_factory=list)
    knowledge_refs: list[dict[str, Any]] = field(default_factory=list)
    web_refs: list[dict[str, Any]] = field(default_factory=list)
    # Resolved at build time: marker -> CitationTarget, used by the report
    # citation parser to turn [^marker] back into a structured citation entry.
    source_map: dict[str, CitationTarget] = field(default_factory=dict)

    def to_user_prompt(self) -> str:
        """Serialise as compact JSON the LLM can quote from."""
        payload: dict[str, Any] = {
            "target": {"value": self.target_value, "type": self.target_type},
            "scan": {"profile": self.scan_profile, "status": self.scan_status},
            "sources": self.runs,
        }
        if self.knowledge_refs:
            payload["knowledge_refs"] = self.knowledge_refs
        if self.web_refs:
            payload["web_refs"] = self.web_refs
        return json.dumps(payload, ensure_ascii=False, indent=2)


# Fields we DO allow through, per engine slug. Anything outside this list is
# stripped before sending to the LLM. New engines must be added explicitly.
_ENGINE_OUTPUT_WHITELIST: dict[str, set[str]] = {
    "dns": {
        "target",
        "records",
        "txt_analysis",
        "queried_at",
        "resolvers_used",
        "concordance",
    },
    "subdomains": {
        "target",
        "subdomains",
        "queried_at",
        "tools_used",
        "total_unique",
        "wildcard_count",
    },
    "whois": {
        "target",
        "available",
        "privacy_protected",
        "registrar",
        "registrant",
        "created_at",
        "expires_at",
        "updated_at",
        "nameservers",
        "status_codes",
        "queried_at",
        "source",
        "notes",
    },
}


def _filter_engine_output(engine_slug: str, raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    allowed = _ENGINE_OUTPUT_WHITELIST.get(engine_slug)
    if allowed is None:
        # Unknown engine → forward nothing (safer than leaking unfamiliar fields).
        return {}
    return {k: v for k, v in raw.items() if k in allowed}


def build_context(
    *,
    target: Target,
    scan: Scan,
    runs: list[ScanRun],
    knowledge: list[MatchedKnowledge] | None = None,
    web_refs: list[WebRef] | None = None,
) -> SanitizedContext:
    """Build the sanitized context. Only successful runs contribute sources.

    Failed/skipped runs are still mentioned (slug + reason) so the LLM can
    explain WHY some signal is missing — but their `normalized_output_json`
    is never forwarded.

    `knowledge` and `web_refs` are optional: if provided, they are exposed
    under stable `ref_*` and `web_*` markers the LLM can cite.
    """
    ctx = SanitizedContext(
        target_value=target.value,
        target_type=target.type,
        scan_profile=scan.profile,
        scan_status=scan.status,
    )
    # ---- scan_run sources ----
    for i, run in enumerate(runs, start=1):
        src_id = f"src_{i}"
        ctx.source_map[src_id] = CitationTarget(
            source_type="scan_run",
            source_id=str(run.id),
            label=run.engine_slug,
            url=None,
        )
        entry: dict[str, Any] = {
            "id": src_id,
            "engine_slug": run.engine_slug,
            "status": run.status,
        }
        if run.status == "done":
            entry["data"] = _filter_engine_output(
                run.engine_slug,
                run.normalized_output_json,
            )
            if run.duration_ms is not None:
                entry["duration_ms"] = run.duration_ms
        elif run.status == "failed":
            entry["error"] = run.error_msg or "unknown error"
        ctx.runs.append(entry)

    # ---- knowledge refs (deterministic, from local YAML) ----
    if knowledge:
        for mk in knowledge:
            k_entry = mk.entry
            triggered_ids = [s.id for s in mk.triggered_signals]
            for j, ref in enumerate(k_entry.refs, start=1):
                ref_id = f"ref_{k_entry.id}_{j}"
                ctx.source_map[ref_id] = CitationTarget(
                    source_type="knowledge",
                    source_id=ref_id,
                    label=f"{ref.publisher} — {ref.title}",
                    url=ref.url,
                )
                ctx.knowledge_refs.append(
                    {
                        "id": ref_id,
                        "topic": k_entry.id,
                        "title": ref.title,
                        "url": ref.url,
                        "publisher": ref.publisher,
                        "framework": ref.framework,
                        "applies_when": triggered_ids,
                    }
                )

    # ---- web refs (live, optional, allowlist-filtered) ----
    if web_refs:
        for k, w in enumerate(web_refs, start=1):
            web_id = f"web_{k}"
            ctx.source_map[web_id] = CitationTarget(
                source_type="web",
                source_id=w.url,
                label=f"{w.host} — {w.title}",
                url=w.url,
            )
            ctx.web_refs.append(
                {
                    "id": web_id,
                    "title": w.title,
                    "url": w.url,
                    "host": w.host,
                    "snippet": w.snippet,
                }
            )
    return ctx
