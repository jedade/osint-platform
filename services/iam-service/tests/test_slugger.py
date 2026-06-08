"""Slug generation tests."""

from __future__ import annotations

from iam_service.domain.slugger import make_slug, with_suffix


def test_basic_slug() -> None:
    assert make_slug("Acme Security") == "acme-security"


def test_slug_strips_accents() -> None:
    assert make_slug("Réseau Sécurité") == "reseau-securite"


def test_empty_falls_back() -> None:
    slug = make_slug("")
    assert slug.startswith("org-")


def test_with_suffix_keeps_length_under_max() -> None:
    long = "a" * 200
    out = with_suffix(make_slug(long))
    assert len(out) <= 80
