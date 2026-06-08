"""Deterministic fallback report — built from knowledge signals + score.

Produces BOTH a manager view and a technical-by-engine view, matching the
shape the LLM produces (so the SPA renders identically whether the report
came from the LLM or the fallback).

When every LLM provider in the router chain fails (rate-limited, invalid
schema, no API key set), we still want the user to see SOMETHING useful.
This module builds the report from the same data the LLM would have seen,
without any network call.

Properties:
- 100 % offline — no API key, no rate limit, no provider drift
- Cites real knowledge_refs so the citation chips still work
- Honest provenance: persisted with `provider='fallback'`
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from osint_orchestrator.db.models import ScanRun
from osint_orchestrator.domain.knowledge import MatchedKnowledge
from osint_orchestrator.domain.scoring import ScanScoreResult

FALLBACK_PROVIDER = "fallback"
FALLBACK_MODEL = "knowledge-only-v2"
FALLBACK_PROMPT_VERSION = "fallback.v2"


@dataclass(slots=True)
class FallbackBody:
    """Same shape as the LLM-produced report so the persistence path is
    identical (the citations parser still works, the SPA renders the same).

    - body_md         = technical view (sections per engine)
    - exec_summary_md = manager view (plain language, no jargon)
    - citations       = ready for upsert
    """

    body_md: str
    exec_summary_md: str
    citations: list[dict]


_SEVERITY_LABEL_FR = {
    "critical": "🟥 critique",
    "high": "🟧 élevé",
    "medium": "🟨 moyen",
    "ok": "🟩 OK",
    "info": "ℹ️ info",
}

_SEVERITY_BUSINESS_FR = {
    "critical": "risque immédiat",
    "high": "vulnérabilité importante",
    "medium": "à corriger sous 30 j",
    "ok": "conforme",
    "info": "information",
}


def build_fallback_report(
    *,
    target_value: str,
    knowledge: list[MatchedKnowledge],
    score: ScanScoreResult,
    runs: list[ScanRun] | None = None,
) -> FallbackBody:
    """Compose two markdown views from triggered knowledge signals.

    `runs` is optional. When provided, the technical body groups findings
    by engine_slug. Without it, we fall back to grouping by knowledge topic.
    """
    triggered = [
        (mk, sig)
        for mk in knowledge
        for sig in mk.triggered_signals
        if sig.severity in {"critical", "high", "medium"}
    ]
    sev_order = {"critical": 3, "high": 2, "medium": 1}
    triggered.sort(key=lambda x: (-sev_order.get(x[1].severity, 0), x[0].entry.id))

    citations: list[dict] = []
    seen_markers: set[str] = set()

    def cite_for_topic(topic_id: str) -> str:
        entry = next((mk.entry for mk in knowledge if mk.entry.id == topic_id), None)
        if entry is None or not entry.refs:
            return ""
        markers = []
        for j, ref in enumerate(entry.refs, start=1):
            marker = f"ref_{entry.id}_{j}"
            markers.append(f"[^{marker}]")
            if marker not in seen_markers:
                seen_markers.add(marker)
                citations.append(
                    {
                        "marker": marker,
                        "source_type": "knowledge",
                        "source_id": marker,
                        "label": f"{ref.publisher} — {ref.title}",
                        "url": ref.url,
                    }
                )
        return " ".join(markers[:2])

    # ---- Manager view (exec_summary_md) ----
    exec_md = _build_manager_view(target_value, score, triggered)

    # ---- Technical view (body_md), grouped by engine ----
    body_md = _build_technical_view(
        target_value=target_value,
        score=score,
        triggered=triggered,
        runs=runs or [],
        cite_for_topic=cite_for_topic,
    )

    return FallbackBody(
        body_md=body_md,
        exec_summary_md=exec_md,
        citations=citations,
    )


def _build_manager_view(
    target_value: str,
    score: ScanScoreResult,
    triggered: list[tuple[MatchedKnowledge, Any]],
) -> str:
    """Plain-language summary for a non-technical reader.

    Counts severities and rephrases them as business impact, no protocol names.
    """
    crit = sum(1 for _, s in triggered if s.severity == "critical")
    high = sum(1 for _, s in triggered if s.severity == "high")
    med = sum(1 for _, s in triggered if s.severity == "medium")

    if score.total >= 85:
        tldr = (
            f"**TL;DR** — Posture globalement saine sur **{target_value}** "
            f"(score {score.total}/100, grade {score.grade}). "
            f"{med + high + crit} point(s) d'amélioration recensé(s)."
        )
    elif score.total >= 60:
        tldr = (
            f"**TL;DR** — Posture moyenne sur **{target_value}** "
            f"(score {score.total}/100, grade {score.grade}). "
            f"Des correctifs ciblés permettront de monter rapidement."
        )
    else:
        tldr = (
            f"**TL;DR** — Posture à durcir en priorité sur **{target_value}** "
            f"(score {score.total}/100, grade {score.grade}). "
            f"Plusieurs signaux exigent une action rapide."
        )

    lines: list[str] = [tldr, "", "**Impact business**"]
    if not triggered:
        lines.append("- Aucune anomalie significative détectée.")
    else:
        # Pick top 3-4 most severe to summarise, business-language only.
        for mk, sig in triggered[:4]:
            biz = _SEVERITY_BUSINESS_FR.get(sig.severity, sig.severity)
            human = _humanise_signal(mk.entry.id, sig.id)
            lines.append(f"- {human} ({biz}).")

    lines.append("")
    lines.append("**À demander à l'équipe**")
    if not triggered:
        lines.append("- Maintenir la configuration actuelle et planifier un re-scan trimestriel.")
    else:
        # Group asks by category to avoid 5 lines about DMARC.
        seen_actions: set[str] = set()
        for mk, _sig in triggered[:5]:
            ask = _exec_ask(mk.entry.id)
            if ask in seen_actions:
                continue
            seen_actions.add(ask)
            lines.append(f"- {ask}")
    return "\n".join(lines)


def _build_technical_view(
    *,
    target_value: str,
    score: ScanScoreResult,
    triggered: list[tuple[MatchedKnowledge, Any]],
    runs: list[ScanRun],
    cite_for_topic: Any,
) -> str:
    """Per-engine technical breakdown — same shape as the LLM produces."""

    # Determine which engines actually contributed data
    done_engines = sorted({r.engine_slug for r in runs if r.status == "done"}) if runs else ["dns"]

    # Knowledge topics → engine_slug mapping (currently everything is DNS;
    # this stays explicit so adding subdomains/ssl_chain later is a 1-line patch).
    TOPIC_TO_ENGINE: dict[str, str] = {  # noqa: N806 — constante locale (mapping figé)
        "dmarc": "dns",
        "spf": "dns",
        "dkim": "dns",
        "mta_sts": "dns",
        "caa": "dns",
        "ns_resilience": "dns",
    }

    # Group triggered signals by engine
    by_engine: dict[str, list[tuple[MatchedKnowledge, Any]]] = defaultdict(list)
    for mk, sig in triggered:
        engine = TOPIC_TO_ENGINE.get(mk.entry.id, "dns")
        by_engine[engine].append((mk, sig))

    lines: list[str] = []
    lines.append(
        f"_Rapport technique pour **{target_value}** — score {score.total}/100 "
        f"({score.grade}). Vue par moteur, chaque constat est sourcé._",
    )
    lines.append("")

    if not done_engines:
        lines.append("Aucun moteur n'a retourné de données exploitables.")
        return "\n".join(lines)

    for engine_slug in done_engines:
        engine_label = _engine_display_name(engine_slug)
        engine_triggered = by_engine.get(engine_slug, [])
        lines.append(f"## {engine_label}")
        lines.append("")
        if not engine_triggered:
            lines.append(
                "Aucun signal d'alerte sur ce moteur — configuration conforme aux bonnes pratiques de base."
            )
            lines.append("")
            continue

        lines.append("**Problèmes détectés**")
        for mk, sig in engine_triggered:
            sev = _SEVERITY_LABEL_FR.get(sig.severity, sig.severity)
            note = sig.note_fr or sig.note_en or sig.id
            cite = cite_for_topic(mk.entry.id)
            lines.append(f"- {sev} — {note} {cite}".rstrip())

        lines.append("")
        lines.append("**À corriger**")
        seen_actions: set[str] = set()
        for mk, sig in engine_triggered:
            action = _action_for_signal(mk.entry.id, sig.id)
            if action in seen_actions:
                continue
            seen_actions.add(action)
            cite = cite_for_topic(mk.entry.id)
            lines.append(f"- {action} {cite}".rstrip())
        lines.append("")

    # Final recap
    top_3 = triggered[:3]
    if top_3:
        lines.append("## Synthèse technique")
        lines.append("Top 3 des correctifs prioritaires :")
        for mk, sig in top_3:
            action = _action_for_signal(mk.entry.id, sig.id)
            lines.append(f"1. {action}")
        # Markdown lists with `1.` auto-number; using `1.` for all keeps it simple.
    lines.append("")
    lines.append(
        "_Rapport généré sans appel LLM (fallback déterministe). "
        "Cliquez sur **Régénérer** pour obtenir la narration IA enrichie._",
    )
    return "\n".join(lines)


# ---- Phrasing tables — extend as new signals ship -------------------------


def _engine_display_name(slug: str) -> str:
    return {"dns": "DNS Records (recon.dns)"}.get(slug, slug)


def _humanise_signal(topic_id: str, signal_id: str) -> str:
    """Business-language one-liner for the manager view."""
    table: dict[tuple[str, str], str] = {
        (
            "dmarc",
            "p_none",
        ): "Les serveurs de mail externes acceptent les emails frauduleux usurpant votre domaine",
        (
            "dmarc",
            "no_rua",
        ): "Pas de visibilité sur les tentatives d'usurpation d'identité par email",
        ("spf", "all_plus"): "N'importe qui peut envoyer du mail au nom de votre domaine",
        ("spf", "all_tilde"): "Politique d'envoi mail non-strictement appliquée",
        (
            "caa",
            "missing",
        ): "N'importe quelle autorité de certification peut émettre un certificat pour votre domaine",
        (
            "ns_resilience",
            "single_ns",
        ): "Votre site devient injoignable si votre opérateur DNS principal tombe",
    }
    return table.get((topic_id, signal_id), f"Signal {topic_id}.{signal_id} relevé")


def _exec_ask(topic_id: str) -> str:
    """High-level ask for the manager view (no protocol name spam)."""
    table: dict[str, str] = {
        "dmarc": "Durcir la politique anti-usurpation email (DMARC vers `quarantine` ou `reject`).",
        "spf": "Lister précisément les serveurs autorisés à envoyer du mail.",
        "dkim": "Confirmer que les emails sortants sont signés cryptographiquement.",
        "mta_sts": "Vérifier le chiffrement du courrier entrant.",
        "caa": "Restreindre les autorités de certification autorisées sur le domaine.",
        "ns_resilience": "Ajouter un second hébergeur DNS pour éliminer le point unique de panne.",
    }
    return table.get(topic_id, f"Examiner la configuration {topic_id}.")


def _action_for_signal(topic_id: str, signal_id: str) -> str:
    """Concrete remediation for the technical view."""
    table: dict[tuple[str, str], str] = {
        (
            "dmarc",
            "p_none",
        ): "Faire passer DMARC de `p=none` à `p=quarantine` puis `p=reject` sous 30 jours.",
        (
            "dmarc",
            "no_rua",
        ): "Ajouter `rua=mailto:dmarc@votre-domaine` pour recevoir les rapports agrégés.",
        ("spf", "all_plus"): "Remplacer `+all`/`?all` par `-all` ou `~all` immédiatement.",
        (
            "spf",
            "all_tilde",
        ): "Durcir SPF en remplaçant `~all` par `-all` une fois la liste d'envoyeurs stabilisée.",
        ("spf", "too_many_includes"): "Réduire le nombre de lookups SPF (limite RFC 7208 = 10).",
        (
            "caa",
            "missing",
        ): "Publier un enregistrement CAA listant les CA autorisées + `iodef` de notification.",
        (
            "ns_resilience",
            "single_ns",
        ): "Ajouter au moins un NS secondaire chez un opérateur distinct.",
        ("mta_sts", "present"): "Vérifier que la policy HTTPS associée est en `mode=enforce`.",
    }
    return table.get((topic_id, signal_id), f"Corriger le signal `{topic_id}.{signal_id}`.")
