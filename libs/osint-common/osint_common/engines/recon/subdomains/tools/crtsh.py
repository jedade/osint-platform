"""crt.sh — Certificate Transparency log query for subdomain discovery.

crt.sh is the public CT-log search UI maintained by Sectigo. It exposes a
free JSON endpoint that returns every certificate whose SAN matches a
wildcard query like `%.example.com`. Each cert's `name_value` field
contains all the SANs separated by newlines, including the parent domain.

Why this is OSINT-passive:
- We query CT logs, NOT the target. Certificates are public-by-design.
- No DNS or HTTP probing of the target's infrastructure.
- No API key, no auth.

Caveats:
- crt.sh sometimes returns very slowly (5-30s) or 502s under load.
  We use a generous client timeout and let the engine runner mark the
  tool as failed on timeout — the engine still produces an empty result
  rather than crashing.
- The output can contain wildcards (`*.example.com`) and historical names
  for expired services. The engine treats them as data; the SPA flags
  wildcards visually.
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


class CrtShTool:
    slug: ClassVar[str] = "crtsh"
    name: ClassVar[str] = "crt.sh (CT logs)"
    publisher: ClassVar[str] = "Sectigo"
    allowed_hosts: ClassVar[frozenset[str]] = frozenset({"crt.sh"})
    passive: ClassVar[bool] = True
    free: ClassVar[bool] = True
    rate_limit_key: ClassVar[str] = "subdomains:crtsh"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})

    # Catalogue metadata for the OSINT Framework UI
    description: ClassVar[str] = (
        "Recherche dans les journaux Certificate Transparency (CT) via "
        "crt.sh. Pour chaque certificat émis pour le domaine ou un de "
        "ses sous-domaines, on extrait tous les SANs : les sous-domaines "
        "oubliés y apparaissent presque toujours, car leur certificat "
        "TLS a été journalisé publiquement à l'émission."
    )
    homepage_url: ClassVar[str] = "https://crt.sh/"
    repository_url: ClassVar[str | None] = None
    license: ClassVar[str] = "Service public Sectigo (gratuit, sans clé)"
    maintenance_status: ClassVar[str] = "active"
    last_update: ClassVar[str] = "2024-10-01"

    async def fetch(self, target: TargetRef, ctx: ToolContext) -> ToolResult:
        domain = target.value.strip().lower().rstrip(".")
        url = f"https://crt.sh/?q=%25.{domain}&output=json"
        soft_errors: list[str] = []
        subdomains: dict[str, dict[str, str]] = {}
        raw_sources: list[RawSource] = []
        try:
            # crt.sh can be slow; the engine runner enforces an overall
            # timeout via timeout_seconds on the engine.
            resp = await ctx.http.get(
                url,
                headers={"Accept": "application/json", "User-Agent": "OSINTIA defensive recon"},
                timeout=20.0,
            )
            if resp.status_code != 200:
                soft_errors.append(f"crt.sh HTTP {resp.status_code}")
                return ToolResult(
                    normalized={"subdomains": []},
                    raw_sources=[],
                    tool_metadata={"url": url, "status_code": resp.status_code},
                    soft_errors=soft_errors,
                )
            body_bytes = resp.content
            entries = resp.json()  # list of dicts
        except Exception as e:  # noqa: BLE001 — boundary, surface as soft error
            soft_errors.append(f"crt.sh fetch failed: {type(e).__name__}")
            return ToolResult(
                normalized={"subdomains": []},
                raw_sources=[],
                tool_metadata={"url": url},
                soft_errors=soft_errors,
            )

        # One blob per fetch — keep the size reasonable so a 50 KB DB row
        # doesn't bloat the audit chain. crt.sh JSON for a busy domain can
        # exceed 1 MB, so we cap the persisted raw at 256 KB.
        max_raw = 256 * 1024
        clipped = body_bytes[:max_raw]
        raw_sources.append(
            RawSource(
                tool_slug=self.slug,
                fetched_at=datetime.now(timezone.utc),
                content_type="application/json",
                content=clipped,
                citation_label=f"crt.sh:{domain}",
            ),
        )

        # Each entry's `name_value` can contain multiple newline-separated
        # SANs. Dedupe case-insensitively, keep all that fall within the
        # target domain (CT can return unrelated names if the cert was
        # multi-tenant — strict filter prevents leaks).
        target_suffix = "." + domain
        for entry in entries if isinstance(entries, list) else []:
            raw_names = (entry.get("name_value") or "").splitlines()
            for raw_name in raw_names:
                name = raw_name.strip().lower().rstrip(".")
                if not name:
                    continue
                # Keep only names INSIDE the target zone (and the apex itself).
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
                "raw_entries": len(entries) if isinstance(entries, list) else 0,
            },
            soft_errors=soft_errors,
        )
