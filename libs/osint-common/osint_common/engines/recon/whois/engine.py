"""recon.whois engine — passive registration data via RDAP.

Single-source by design: registration data is authoritative from the registry,
so the cross-source concordance pattern used by recon.dns / recon.subdomains is
not meaningful here. The RdapTool never raises on a lookup failure — it returns
a structured "unavailable" / "redacted" result — so the engine always emits a
typed `WhoisOutput`, covering the three error cases cleanly:

  - domain not found   → available=False
  - server down/timeout → available=False (+ note)
  - privacy-redacted    → available=True, privacy_protected=True, registrant=None
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, ClassVar

from osint_common.engines.base import (
    EngineOutput,
    TargetRef,
    TargetType,
    Tool,
    ToolResult,
)

from .schema import WhoisOutput
from .tools import RdapTool


class WhoisEngine:
    family: ClassVar[str] = "recon"
    slug: ClassVar[str] = "whois"
    name: ClassVar[str] = "WHOIS / RDAP"
    description: ClassVar[str] = (
        "Récupération passive des informations d'enregistrement d'un domaine "
        "via RDAP (le successeur JSON du WHOIS) : registrar, titulaire (si "
        "public), dates de création/expiration/mise à jour, serveurs de noms "
        "et codes de statut. Données issues du registre, jamais de la cible."
    )
    version: ClassVar[str] = "1.0.0"
    target_types: ClassVar[frozenset[TargetType]] = frozenset({TargetType.DOMAIN})
    output_schema: ClassVar[type[WhoisOutput]] = WhoisOutput
    tools: ClassVar[tuple[type[Tool], ...]] = (RdapTool,)
    requires_at_least: ClassVar[int] = 1
    timeout_seconds: ClassVar[float] = 30.0

    async def normalize(self, tool_results: list[ToolResult], target: TargetRef) -> EngineOutput:
        # Single-tool engine: the runner only calls normalize() when the tool
        # produced a ToolResult (it never raises), so tool_results is non-empty.
        tr = tool_results[0]
        n: dict[str, Any] = tr.normalized
        slug = tr.raw_sources[0].tool_slug if tr.raw_sources else RdapTool.slug

        data = WhoisOutput(
            target=target.value,
            available=bool(n.get("available", False)),
            privacy_protected=bool(n.get("privacy_protected", False)),
            registrar=n.get("registrar"),
            registrant=n.get("registrant"),
            created_at=n.get("created_at"),
            expires_at=n.get("expires_at"),
            updated_at=n.get("updated_at"),
            nameservers=list(n.get("nameservers") or []),
            status_codes=list(n.get("status_codes") or []),
            queried_at=datetime.now(UTC),
            source=slug,
            notes=list(tr.soft_errors),
        )
        per_tool_attribution: dict[str, list[str]] = {f"whois:{target.value}": [slug]}
        return EngineOutput(data=data, per_tool_attribution=per_tool_attribution)


__all__ = ["WhoisEngine"]
