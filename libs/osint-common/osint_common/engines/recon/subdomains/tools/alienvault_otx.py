"""AlienVault OTX — passive DNS dataset.

AT&T Alien Labs' Open Threat Exchange exposes a public read-only API for
indicators of compromise + telemetry. Its `passive_dns` endpoint returns
every hostname OTX has ever seen resolving for/under a given domain,
sourced from a mix of crawlers, partner feeds, and community submissions.

Why pair this with CT-log + Wayback:
- Passive DNS is yet another orthogonal source: it sees ACTUAL DNS
  resolutions captured by sensors, not just certificate issuances or
  HTTP crawls. A subdomain confirmed by ≥ 2 of {crt.sh, certspotter,
  wayback, otx} is essentially impossible to fake.

Auth: optional. Without an API key you get a lower-but-usable rate limit.
We never require a key — the engine works the same on the free public
tier as on a paid OTX account.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import ClassVar

from osint_common.engines.base import (
    RawSource,
    TargetRef,
    TargetType,
    ToolContext,
    ToolResult,
)


class AlienVaultOTXTool:
    slug: ClassVar[str] = "alienvault_otx"
    name: ClassVar[str] = "AlienVault OTX (passive DNS)"
    publisher: ClassVar[str] = "AT&T Alien Labs"
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"otx.alienvault.com"})
    passive: ClassVar[bool] = True
    free: ClassVar[bool] = True
    rate_limit_key: ClassVar[str] = "subdomains:otx"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})

    description: ClassVar[str] = (
        "Interroge le passive-DNS d'AlienVault OTX : tous les hostnames "
        "que les capteurs OTX ont vu résoudre sous ce domaine. Source "
        "orthogonale aux CT logs et à Wayback : voit ce qui a réellement "
        "été interrogé par des résolveurs, pas seulement ce qui a été "
        "publié dans des certificats ou archivé par le crawl IA."
    )
    homepage_url: ClassVar[str] = "https://otx.alienvault.com/api"
    repository_url: ClassVar[str | None] = None
    license: ClassVar[str] = "Open Threat Exchange (gratuit, clé facultative)"
    maintenance_status: ClassVar[str] = "active"
    last_update: ClassVar[str] = "2024-07-01"

    async def fetch(self, target: TargetRef, ctx: ToolContext) -> ToolResult:
        domain = target.value.strip().lower().rstrip(".")
        url = f"https://otx.alienvault.com/api/v1/indicators/domain/{domain}/passive_dns"
        soft_errors: list[str] = []
        try:
            resp = await ctx.http.get(
                url,
                headers={"Accept": "application/json", "User-Agent": "OSINTIA defensive recon"},
                timeout=15.0,
            )
            if resp.status_code == 429:
                soft_errors.append("otx rate-limited (HTTP 429)")
                return ToolResult(
                    normalized={"subdomains": []},
                    raw_sources=[],
                    tool_metadata={"url": url, "status_code": 429},
                    soft_errors=soft_errors,
                )
            if resp.status_code == 404:
                # OTX returns 404 when it has no data for the domain — that's a
                # valid empty result, not an error.
                return ToolResult(
                    normalized={"subdomains": []},
                    raw_sources=[],
                    tool_metadata={"url": url, "status_code": 404, "reason": "no_data"},
                    soft_errors=soft_errors,
                )
            if resp.status_code != 200:
                soft_errors.append(f"otx HTTP {resp.status_code}")
                return ToolResult(
                    normalized={"subdomains": []},
                    raw_sources=[],
                    tool_metadata={"url": url, "status_code": resp.status_code},
                    soft_errors=soft_errors,
                )
            body_bytes = resp.content
            body = resp.json()
        except Exception as e:  # noqa: BLE001
            soft_errors.append(f"otx fetch failed: {type(e).__name__}")
            return ToolResult(
                normalized={"subdomains": []},
                raw_sources=[],
                tool_metadata={"url": url},
                soft_errors=soft_errors,
            )

        max_raw = 256 * 1024
        raw_sources = [
            RawSource(
                tool_slug=self.slug,
                fetched_at=datetime.now(timezone.utc),
                content_type="application/json",
                content=body_bytes[:max_raw],
                citation_label=f"otx:{domain}",
            ),
        ]

        # Shape: {"passive_dns": [{"hostname": "...", "record_type": "A", ...}, ...]}
        entries = body.get("passive_dns") or [] if isinstance(body, dict) else []
        target_suffix = "." + domain
        subdomains: dict[str, dict[str, str]] = {}
        for entry in entries:
            host = ((entry.get("hostname") or "")).strip().lower().rstrip(".")
            if not host:
                continue
            if host != domain and not host.endswith(target_suffix):
                continue
            if host in subdomains:
                continue
            subdomains[host] = {"value": host}

        return ToolResult(
            normalized={"subdomains": list(subdomains.values())},
            raw_sources=raw_sources,
            tool_metadata={"url": url, "raw_entries": len(entries)},
            soft_errors=soft_errors,
        )
