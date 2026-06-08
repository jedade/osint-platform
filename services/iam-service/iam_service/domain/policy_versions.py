"""Versioned policy texts.

A new policy version requires every active organization to re-sign. Bump
`CURRENT_POLICY_VERSION` whenever the policy content materially changes.

Bénin-specific references:
- RGPD (UE 2016/679) — Art. 6 (lawfulness), Art. 7 (consent), Art. 17 (erasure)
- Loi n°2017-20 portant Code du numérique en République du Bénin
  - Art. 269+ — signature électronique simple (OTP par email accepté)
  - Art. 391+ — protection des données personnelles
- PSSIE — Politique de Sécurité des Systèmes d'Information de l'État (Bénin)
- eIDAS UE 910/2014 (équivalence reconnue par le Code du numérique)
"""

from __future__ import annotations

CURRENT_POLICY_VERSION = "2026-05-26.v1"

# Supported locales for the policy email + signed record.
SUPPORTED_LOCALES = ("fr", "en")
DEFAULT_LOCALE = "fr"


def normalize_locale(locale: str | None) -> str:
    if not locale:
        return DEFAULT_LOCALE
    base = locale.lower().split("-", 1)[0]
    if base in SUPPORTED_LOCALES:
        return base
    return DEFAULT_LOCALE
