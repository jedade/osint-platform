"""Wayback Machine CDX — historical URL archive (Internet Archive).

The Wayback CDX server indexes ~ trillions of URLs crawled since 1996.
A query like `url=*.example.com/*` returns every hostname-and-path the
Archive has ever captured for any subdomain of the target. We pull just
the hostnames and dedupe.

Why this complements CT-log sources:
- CT logs only see hostnames for which a TLS certificate was ISSUED.
  Wayback sees hostnames that were ever VISITED (even with HTTP-only or
  self-signed certs). The two sets overlap but rarely coincide — old
  staging or dev subdomains often appear in Wayback long after their
  cert expired and was rotated out of CT logs.

Caveats:
- Wayback CDX can be slow (5-15s) and occasionally times out. We use a
  short-ish client timeout and surface failures as soft errors.
- Large domains can return millions of URLs. We cap with `limit=10000`
  on the query side AND truncate the persisted raw blob to 512 KB.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import ClassVar
from urllib.parse import urlparse

from osint_common.engines.base import (
    RawSource,
    TargetRef,
    TargetType,
    ToolContext,
    ToolResult,
)


class WaybackTool:
    slug: ClassVar[str] = "wayback"
    name: ClassVar[str] = "Wayback Machine (CDX)"
    publisher: ClassVar[str] = "Internet Archive"
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"web.archive.org"})
    passive: ClassVar[bool] = True
    free: ClassVar[bool] = True
    rate_limit_key: ClassVar[str] = "subdomains:wayback"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})

    description: ClassVar[str] = (
        "Interroge le CDX server du Wayback Machine pour extraire tous "
        "les sous-domaines historiquement visités. Trouve des actifs "
        "oubliés (staging, dev, sous-domaines abandonnés) que les "
        "sources CT n'ont pas — leurs certificats ont pu être révoqués "
        "il y a longtemps, mais l'archive garde trace de la navigation."
    )
    homepage_url: ClassVar[str] = "https://archive.org/help/wayback_api.php"
    repository_url: ClassVar[str | None] = None
    license: ClassVar[str] = "Service public Internet Archive (gratuit, sans clé)"
    maintenance_status: ClassVar[str] = "active"
    last_update: ClassVar[str] = "2024-03-01"

    async def fetch(self, target: TargetRef, ctx: ToolContext) -> ToolResult:
        domain = target.value.strip().lower().rstrip(".")
        # `collapse=urlkey` dédupe les URLs proches côté serveur ;
        # `fl=original` ne ramène que la colonne URL ; `limit=10000` cap.
        url = (
            "https://web.archive.org/cdx/search/cdx"
            f"?url=*.{domain}/*&output=json&fl=original&collapse=urlkey&limit=10000"
        )
        soft_errors: list[str] = []
        try:
            resp = await ctx.http.get(
                url,
                headers={"Accept": "application/json", "User-Agent": "OSINTIA defensive recon"},
                timeout=20.0,
            )
            if resp.status_code != 200:
                soft_errors.append(f"wayback HTTP {resp.status_code}")
                return ToolResult(
                    normalized={"subdomains": []},
                    raw_sources=[],
                    tool_metadata={"url": url, "status_code": resp.status_code},
                    soft_errors=soft_errors,
                )
            body_bytes = resp.content
            rows = resp.json()
        except Exception as e:
            soft_errors.append(f"wayback fetch failed: {type(e).__name__}")
            return ToolResult(
                normalized={"subdomains": []},
                raw_sources=[],
                tool_metadata={"url": url},
                soft_errors=soft_errors,
            )

        # CDX returns JSON as array-of-arrays. First row is the header
        # (["original"]) when fl=original. Rest are data rows.
        if not isinstance(rows, list) or len(rows) < 2:
            return ToolResult(
                normalized={"subdomains": []},
                raw_sources=[],
                tool_metadata={"url": url, "raw_entries": 0},
                soft_errors=soft_errors,
            )

        # Larger cap here — Wayback raw can be info-dense and worth keeping.
        max_raw = 512 * 1024
        raw_sources = [
            RawSource(
                tool_slug=self.slug,
                fetched_at=datetime.now(UTC),
                content_type="application/json",
                content=body_bytes[:max_raw],
                citation_label=f"wayback:{domain}",
            ),
        ]

        target_suffix = "." + domain
        subdomains: dict[str, dict[str, str]] = {}
        # Skip header (rows[0]).
        for row in rows[1:]:
            if not row:
                continue
            raw_url = (row[0] if isinstance(row, list) else row) or ""
            try:
                host = (
                    (urlparse(raw_url if "://" in raw_url else f"http://{raw_url}").hostname or "")
                    .lower()
                    .rstrip(".")
                )
            except ValueError:
                continue
            if not host:
                continue
            # Strip port if present (rare in CDX but possible).
            host = host.split(":", 1)[0]
            if host != domain and not host.endswith(target_suffix):
                continue
            if host in subdomains:
                continue
            subdomains[host] = {"value": host}

        return ToolResult(
            normalized={"subdomains": list(subdomains.values())},
            raw_sources=raw_sources,
            tool_metadata={
                "url": url,
                "raw_entries": len(rows) - 1,  # minus header
            },
            soft_errors=soft_errors,
        )
