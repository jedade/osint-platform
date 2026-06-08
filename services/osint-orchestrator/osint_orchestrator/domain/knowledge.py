"""Knowledge base — static, deterministic reference material.

Loaded ONCE at startup from `osint_orchestrator/knowledge/*.yaml`. Used by:
- ReportService (injects relevant entries into the LLM context)
- ChatService (same — gives the LLM something authoritative to cite)

Why static + deterministic?
- We never have to wonder "did the LLM make this up?" — references with
  `ref_id` are FROM the knowledge base, full stop.
- New references = a PR with a YAML diff. Auditable, reviewable.
- No network call at runtime, no rate-limit risk.

Matching strategy (cheap and explicit):
- Each entry declares what it applies to: `txt_kinds` (spf|dmarc|...) and/or
  `record_types` (A|CAA|...). A DnsOutput is scanned; entries whose triggers
  fire are emitted with their relevant `signals` (one per matched condition).
- The matched set is small (5-10 entries) — no scoring, no ranking, the LLM
  decides what to cite.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog
import yaml

logger = structlog.get_logger(__name__)

_KNOWLEDGE_DIR = Path(__file__).parent.parent / "knowledge"


@dataclass(slots=True)
class KnowledgeRef:
    title: str
    url: str
    publisher: str
    framework: str  # 'standard' | 'bcp' | 'guideline' | 'vendor'


@dataclass(slots=True)
class KnowledgeSignal:
    id: str
    severity: str  # 'ok' | 'medium' | 'high' | 'critical'
    note_fr: str
    note_en: str
    when: dict[str, Any]


@dataclass(slots=True)
class KnowledgeEntry:
    id: str
    title: str
    short_fr: str
    short_en: str
    applies_to: dict[str, Any]
    signals: list[KnowledgeSignal] = field(default_factory=list)
    refs: list[KnowledgeRef] = field(default_factory=list)


@dataclass(slots=True)
class MatchedKnowledge:
    """One knowledge entry + which of its signals fired for THIS scan."""

    entry: KnowledgeEntry
    triggered_signals: list[KnowledgeSignal] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Loader — called once at app startup
# ---------------------------------------------------------------------------
_CACHE: dict[str, KnowledgeEntry] | None = None


def load_knowledge() -> dict[str, KnowledgeEntry]:
    """Read every *.yaml under the knowledge dir. Idempotent + cached."""
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    out: dict[str, KnowledgeEntry] = {}
    if not _KNOWLEDGE_DIR.exists():
        logger.warning("knowledge_dir_missing", path=str(_KNOWLEDGE_DIR))
        _CACHE = out
        return out
    for path in sorted(_KNOWLEDGE_DIR.glob("*.yaml")):
        try:
            with path.open("r", encoding="utf-8") as f:
                raw = yaml.safe_load(f)
        except yaml.YAMLError as e:
            logger.error("knowledge_yaml_invalid", path=path.name, error=str(e))
            continue
        entry = _parse_entry(raw)
        if entry.id in out:
            logger.warning("knowledge_duplicate_id", id=entry.id, path=path.name)
        out[entry.id] = entry
    logger.info("knowledge_loaded", count=len(out))
    _CACHE = out
    return out


def _parse_entry(raw: dict[str, Any]) -> KnowledgeEntry:
    signals = [
        KnowledgeSignal(
            id=s["id"],
            severity=s.get("severity", "info"),
            note_fr=s.get("note_fr", ""),
            note_en=s.get("note_en", ""),
            when=s.get("when", {}),
        )
        for s in (raw.get("signals") or [])
    ]
    refs = [
        KnowledgeRef(
            title=r["title"],
            url=r["url"],
            publisher=r.get("publisher", ""),
            framework=r.get("framework", "standard"),
        )
        for r in (raw.get("refs") or [])
    ]
    return KnowledgeEntry(
        id=raw["id"],
        title=raw.get("title", raw["id"]),
        short_fr=raw.get("short_fr", ""),
        short_en=raw.get("short_en", ""),
        applies_to=raw.get("applies_to", {}) or {},
        signals=signals,
        refs=refs,
    )


# ---------------------------------------------------------------------------
# Matcher — applied per scan to the (DNS-shaped) normalized output
# ---------------------------------------------------------------------------
def match_for_dns(dns_output: dict[str, Any] | None) -> list[MatchedKnowledge]:
    """Pure function: given a DnsOutput dict, return relevant entries with
    triggered signals filled in.

    Anti-magic: each condition type is explicit. No regex, no eval.
    """
    if not dns_output:
        return []
    entries = load_knowledge()
    records: list[dict[str, Any]] = dns_output.get("records") or []
    txt_analysis: list[dict[str, Any]] = dns_output.get("txt_analysis") or []
    record_types = {str(r.get("type")) for r in records if r.get("type")}

    matched: list[MatchedKnowledge] = []
    for entry in entries.values():
        applies_txt: list[str] = entry.applies_to.get("txt_kinds", []) or []
        applies_rec: list[str] = entry.applies_to.get("record_types", []) or []
        # Does this entry apply at all?
        relevant = False
        if applies_txt and any(t.get("kind") in applies_txt for t in txt_analysis):
            relevant = True
        if applies_rec and any(rt in record_types for rt in applies_rec):
            relevant = True
        # Some entries (ns_resilience, caa) want to fire even when their type
        # is ABSENT — we still consider them "relevant" so signals can run.
        if not relevant and applies_rec:
            # Check signals for "absent" conditions explicitly
            for sig in entry.signals:
                if "record_type_absent" in sig.when:
                    relevant = True
                    break
        if not relevant:
            continue

        triggered: list[KnowledgeSignal] = []
        for sig in entry.signals:
            if _signal_fires(sig.when, records, txt_analysis, record_types):
                triggered.append(sig)
        matched.append(MatchedKnowledge(entry=entry, triggered_signals=triggered))
    return matched


def _signal_fires(
    when: dict[str, Any],
    records: list[dict[str, Any]],
    txt_analysis: list[dict[str, Any]],
    record_types: set[str],
) -> bool:
    """Evaluate a `when:` block. Each key is a distinct predicate type."""
    # txt_kind: matches if any txt entry of that kind exists AND (if extra
    # `parsed_*` is provided) the parsed content matches.
    txt_kind = when.get("txt_kind")
    if txt_kind is not None:
        candidates = [t for t in txt_analysis if t.get("kind") == txt_kind]
        if not candidates:
            return False
        # Sub-conditions on `parsed`
        parsed_eq = when.get("parsed_eq")  # {key: expected_value}
        if parsed_eq:
            ok = any(
                all(
                    str((t.get("parsed") or {}).get(k, "")).lower() == str(v).lower()
                    for k, v in parsed_eq.items()
                )
                for t in candidates
            )
            if not ok:
                return False
        parsed_endswith = when.get("parsed_endswith")  # {key: suffix}
        if parsed_endswith:
            ok = any(
                all(
                    str((t.get("parsed") or {}).get(k, "")).lower().endswith(str(v).lower())
                    for k, v in parsed_endswith.items()
                )
                for t in candidates
            )
            if not ok:
                return False
        parsed_endswith_any = when.get("parsed_endswith_any")  # {key: [s1, s2]}
        if parsed_endswith_any:
            ok = any(
                all(
                    any(
                        str((t.get("parsed") or {}).get(k, "")).lower().endswith(sfx.lower())
                        for sfx in suffixes
                    )
                    for k, suffixes in parsed_endswith_any.items()
                )
                for t in candidates
            )
            if not ok:
                return False
        parsed_missing = when.get("parsed_missing")  # list of keys absent or empty
        if parsed_missing:
            ok = any(
                all(not (t.get("parsed") or {}).get(k) for k in parsed_missing) for t in candidates
            )
            if not ok:
                return False
        parsed_length_gt = when.get("parsed_length_gt")  # {key: int}
        if parsed_length_gt:
            ok = any(
                all(
                    isinstance((t.get("parsed") or {}).get(k), list)
                    and len((t.get("parsed") or {}).get(k, [])) > n
                    for k, n in parsed_length_gt.items()
                )
                for t in candidates
            )
            if not ok:
                return False
        return True

    # Record-presence predicates
    if "record_type_present" in when:
        return when["record_type_present"] in record_types
    if "record_type_absent" in when:
        return when["record_type_absent"] not in record_types
    if "record_type_count_lt" in when:
        spec = when["record_type_count_lt"]
        count = sum(1 for r in records if r.get("type") == spec["type"])
        return count < spec["lt"]
    if "record_type_count_gte" in when:
        spec = when["record_type_count_gte"]
        count = sum(1 for r in records if r.get("type") == spec["type"])
        return count >= spec["gte"]

    return False
