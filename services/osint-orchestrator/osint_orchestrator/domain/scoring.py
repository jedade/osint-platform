"""Deterministic security scoring — turns knowledge signals into a 0-100 score.

Why deterministic + transparent?
- Compliance/audit: every point lost has a named signal_id behind it. Lawyers,
  auditors, and the user all see the exact rubric.
- No LLM = no drift between scans. Re-running tomorrow without infra changes
  gives the same score.
- Versioned (`RUBRIC_VERSION`): if the rules change, the old score stays
  valid for old scans (we never recompute history).

Rubric v1 (DNS-only, since `recon.dns` is the only engine today):

  start: 100
  for each triggered signal in `match_for_dns()`:
    severity=critical  -> -25
    severity=high      -> -15
    severity=medium    -> -8
    severity=ok        -> 0 (just confirms a good practice, no penalty/bonus)
  cap to [0, 100]

Categories — each knowledge entry maps to ONE category. The per-category
score is computed the same way but only from that category's penalties.
The user sees: mail XX/100, dns YY/100, tls ZZ/100, total OVERALL/100.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from osint_orchestrator.domain.knowledge import MatchedKnowledge

RUBRIC_VERSION = "v1"

# severity → penalty deduction
_PENALTY: dict[str, int] = {
    "critical": 25,
    "high": 15,
    "medium": 8,
    "ok": 0,
    "info": 0,
}

# knowledge topic → category. Stays explicit so a topic moving to another
# bucket later is a one-line change here, not a search-and-replace.
_TOPIC_CATEGORY: dict[str, str] = {
    "dmarc": "mail",
    "spf": "mail",
    "dkim": "mail",
    "mta_sts": "mail",
    "ns_resilience": "dns",
    "caa": "tls",
}
_DEFAULT_CATEGORY = "other"

# Order matters for UI display
CATEGORIES: tuple[str, ...] = ("mail", "dns", "tls", "other")


@dataclass(slots=True)
class Penalty:
    signal_id: str  # e.g. "dmarc.p_none"
    topic: str  # e.g. "dmarc"
    category: str  # e.g. "mail"
    severity: str
    penalty: int
    note_fr: str
    note_en: str


@dataclass(slots=True)
class CategoryScore:
    category: str
    score: int  # 0..100
    penalties: list[Penalty] = field(default_factory=list)


@dataclass(slots=True)
class ScanScoreResult:
    total: int
    grade: str  # 'A+' | 'A' | 'B' | 'C' | 'D' | 'F'
    categories: list[CategoryScore]
    all_penalties: list[Penalty]
    rubric_version: str = RUBRIC_VERSION

    def breakdown_dict(self) -> dict:
        """JSON-serialisable shape persisted in `scan_scores.breakdown_json`."""
        return {
            c.category: {
                "score": c.score,
                "penalty_count": len(c.penalties),
            }
            for c in self.categories
        }

    def penalties_dict(self) -> list[dict]:
        return [
            {
                "signal_id": p.signal_id,
                "topic": p.topic,
                "category": p.category,
                "severity": p.severity,
                "penalty": p.penalty,
                "note_fr": p.note_fr,
                "note_en": p.note_en,
            }
            for p in self.all_penalties
        ]


def _grade(total: int) -> str:
    if total >= 95:
        return "A+"
    if total >= 85:
        return "A"
    if total >= 75:
        return "B"
    if total >= 60:
        return "C"
    if total >= 40:
        return "D"
    return "F"


def compute_score(matched: list[MatchedKnowledge]) -> ScanScoreResult:
    """Pure function: matched signals → ScanScoreResult.

    Idempotent: re-running with the same input gives the same output. No
    DB, no clock, no randomness.
    """
    # Bucket penalties by category.
    per_cat: dict[str, list[Penalty]] = {c: [] for c in CATEGORIES}
    all_penalties: list[Penalty] = []
    for mk in matched:
        topic = mk.entry.id
        category = _TOPIC_CATEGORY.get(topic, _DEFAULT_CATEGORY)
        for sig in mk.triggered_signals:
            penalty_pts = _PENALTY.get(sig.severity, 0)
            if penalty_pts == 0:
                continue  # 'ok' / 'info' signals are documentation only
            p = Penalty(
                signal_id=f"{topic}.{sig.id}",
                topic=topic,
                category=category,
                severity=sig.severity,
                penalty=penalty_pts,
                note_fr=sig.note_fr,
                note_en=sig.note_en,
            )
            per_cat[category].append(p)
            all_penalties.append(p)

    # Per-category scores: start at 100, subtract penalties, floor at 0.
    categories: list[CategoryScore] = []
    for cat in CATEGORIES:
        penalties = per_cat[cat]
        score = max(0, 100 - sum(p.penalty for p in penalties))
        categories.append(CategoryScore(category=cat, score=score, penalties=penalties))

    # Total = same formula globally (NOT a category average — a critical
    # mail signal should hurt the total, not get diluted by perfect TLS).
    total = max(0, 100 - sum(p.penalty for p in all_penalties))
    return ScanScoreResult(
        total=total,
        grade=_grade(total),
        categories=categories,
        all_penalties=all_penalties,
    )
