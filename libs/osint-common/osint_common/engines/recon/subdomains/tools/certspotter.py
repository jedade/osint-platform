"""CertSpotter (SSLMate) — Certificate Transparency search.

CertSpotter exposes a free JSON endpoint that returns issuances containing
a given domain. For each issuance we read the `dns_names` array and keep
those that fall within the target zone.

Why pair this with crt.sh:
- Two independent CT-log aggregators with different scanning cadences →
  concordance (≥ 2 tools confirming a subdomain) is stronger evidence
  than any single source.
- CertSpotter is operated by SSLMate (commercial CA), crt.sh by Sectigo.
  Different orgs, different ops teams = robust against single-vendor bias.

Free-tier limits:
- ~ 75 requests per hour from an unauthenticated client. We hit it ONCE
  per scan, so this is plenty.
- HTTP 429 is treated as a soft error (engine still produces a result).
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


class CertSpotterTool:
    slug: ClassVar[str] = "certspotter"
    name: ClassVar[str] = "CertSpotter (SSLMate)"
    publisher: ClassVar[str] = "SSLMate, Inc."
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"api.certspotter.com"})
    passive: ClassVar[bool] = True
    free: ClassVar[bool] = True
    rate_limit_key: ClassVar[str] = "subdomains:certspotter"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})

    description: ClassVar[str] = (
        "Recherche dans les journaux Certificate Transparency via l'API "
        "publique CertSpotter (SSLMate). Sert de second émetteur indépendant "
        "à crt.sh : la concordance entre les deux services CT donne une "
        "confiance élevée sur l'existence d'un sous-domaine."
    )
    homepage_url: ClassVar[str] = "https://sslmate.com/certspotter/api/"
    repository_url: ClassVar[str | None] = "https://github.com/SSLMate/certspotter"
    license: ClassVar[str] = "API publique SSLMate (gratuit, sans clé pour usage modéré)"
    maintenance_status: ClassVar[str] = "active"
    last_update: ClassVar[str] = "2024-08-15"

    async def fetch(self, target: TargetRef, ctx: ToolContext) -> ToolResult:
        domain = target.value.strip().lower().rstrip(".")
        url = (
            "https://api.certspotter.com/v1/issuances"
            f"?domain={domain}&include_subdomains=true&expand=dns_names"
        )
        soft_errors: list[str] = []
        try:
            resp = await ctx.http.get(
                url,
                headers={"Accept": "application/json", "User-Agent": "OSINTIA defensive recon"},
                timeout=15.0,
            )
            if resp.status_code == 429:
                soft_errors.append("certspotter rate-limited (HTTP 429)")
                return ToolResult(
                    normalized={"subdomains": []},
                    raw_sources=[],
                    tool_metadata={"url": url, "status_code": 429},
                    soft_errors=soft_errors,
                )
            if resp.status_code != 200:
                soft_errors.append(f"certspotter HTTP {resp.status_code}")
                return ToolResult(
                    normalized={"subdomains": []},
                    raw_sources=[],
                    tool_metadata={"url": url, "status_code": resp.status_code},
                    soft_errors=soft_errors,
                )
            body_bytes = resp.content
            issuances = resp.json()
        except Exception as e:  # noqa: BLE001 — boundary
            soft_errors.append(f"certspotter fetch failed: {type(e).__name__}")
            return ToolResult(
                normalized={"subdomains": []},
                raw_sources=[],
                tool_metadata={"url": url},
                soft_errors=soft_errors,
            )

        # Cap raw blob at 256 KB (same as crt.sh) so the audit chain stays slim.
        max_raw = 256 * 1024
        raw_sources = [
            RawSource(
                tool_slug=self.slug,
                fetched_at=datetime.now(timezone.utc),
                content_type="application/json",
                content=body_bytes[:max_raw],
                citation_label=f"certspotter:{domain}",
            ),
        ]

        target_suffix = "." + domain
        subdomains: dict[str, dict[str, str]] = {}
        for issuance in issuances if isinstance(issuances, list) else []:
            for raw_name in issuance.get("dns_names") or []:
                name = (raw_name or "").strip().lower().rstrip(".")
                if not name:
                    continue
                # Strict zone filter — anti-leak for multi-tenant certs.
                if name != domain and not name.endswith(target_suffix):
                    continue
                if name in subdomains:
                    continue
                subdomains[name] = {"value": name}

        return ToolResult(
            normalized={"subdomains": list(subdomains.values())},
            raw_sources=raw_sources,
            tool_metadata={
                "url": url,
                "raw_entries": len(issuances) if isinstance(issuances, list) else 0,
            },
            soft_errors=soft_errors,
        )
