"""recon.subdomains engine — passive subdomain discovery via CT logs.

Today's tool: crt.sh (Sectigo's CT-log search UI). The engine is built to
accept additional CT sources later (Censys CT, Google CT search) with the
same `subdomains[].sources` concordance pattern — ≥ 2 tools reporting the
same FQDN bump the confidence tier downstream.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, ClassVar

from osint_common.engines.base import (
    EngineOutput,
    TargetRef,
    TargetType,
    Tool,
    ToolResult,
)

from .schema import Subdomain, SubdomainsOutput
from .tools import AlienVaultOTXTool, CertSpotterTool, CrtShTool, WaybackTool


class SubdomainsEngine:
    family: ClassVar[str] = "recon"
    slug: ClassVar[str] = "subdomains"
    name: ClassVar[str] = "Subdomains (multi-source)"
    description: ClassVar[str] = (
        "Énumération passive des sous-domaines depuis 4 sources "
        "indépendantes : journaux Certificate Transparency (crt.sh + "
        "CertSpotter), archives Wayback Machine, et passive-DNS "
        "AlienVault OTX. La concordance entre sources confirme "
        "l'existence d'un sous-domaine avec un niveau de confiance élevé."
    )
    # Bumped: tool set went from 1 to 4 (multi-source concordance).
    version: ClassVar[str] = "2.0.0"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})
    output_schema: ClassVar[type[SubdomainsOutput]] = SubdomainsOutput
    tools: ClassVar[tuple[type[Tool], ...]] = (
        CrtShTool,
        CertSpotterTool,
        WaybackTool,
        AlienVaultOTXTool,
    )
    # One tool minimum still — if 3/4 fail (rate-limit, outage…), a single
    # source result is better than nothing. Concordance scoring downstream
    # naturally rewards multi-source confirmation without forcing a floor.
    requires_at_least: ClassVar[int] = 1
    # Bumped from 30 → 60: Wayback can be slow, multiple tools run in
    # parallel inside the runner but the overall wall-clock cap covers them.
    timeout_seconds: ClassVar[float] = 60.0

    async def normalize(
        self, tool_results: list[ToolResult], target: TargetRef,
    ) -> EngineOutput:
        # Dedupe across all tool results. Source attribution: list of tool
        # slugs that reported each subdomain.
        merged: dict[str, list[str]] = {}
        tools_used: list[str] = []
        for tr in tool_results:
            tool_slug = tr.raw_sources[0].tool_slug if tr.raw_sources else "unknown"
            if tool_slug not in tools_used:
                tools_used.append(tool_slug)
            for entry in tr.normalized.get("subdomains", []):
                value = (entry.get("value") or "").strip().lower().rstrip(".")
                if not value:
                    continue
                lst = merged.setdefault(value, [])
                if tool_slug not in lst:
                    lst.append(tool_slug)

        subdomains = [Subdomain(value=v, sources=srcs) for v, srcs in sorted(merged.items())]
        wildcard_count = sum(1 for s in subdomains if s.value.startswith("*."))

        data = SubdomainsOutput(
            target=target.value,
            subdomains=subdomains,
            queried_at=datetime.now(timezone.utc),
            tools_used=tools_used,
            total_unique=len(subdomains),
            wildcard_count=wildcard_count,
        )
        # Per-finding attribution mirrors the dns engine's concordance map:
        # key = "subdomain:<fqdn>", value = list of tool slugs that found it.
        per_tool_attribution: dict[str, list[str]] = {
            f"subdomain:{s.value}": list(s.sources) for s in subdomains
        }
        return EngineOutput(data=data, per_tool_attribution=per_tool_attribution)


__all__ = ["SubdomainsEngine"]
