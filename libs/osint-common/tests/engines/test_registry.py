"""Registry discovery — make sure the DNS engine is found by package walk."""

from __future__ import annotations

from osint_common.engines.registry import discover_engines, discover_families


def test_discover_engines_finds_dns() -> None:
    engines = discover_engines()
    assert "dns" in engines, f"expected 'dns' in {list(engines)}"
    dns_cls = engines["dns"]
    assert dns_cls.family == "recon"
    assert "domain" in {t.value for t in dns_cls.target_types}


def test_discover_families_groups_dns_under_recon() -> None:
    families = discover_families()
    assert "recon" in families
    slugs = [cls.slug for cls in families["recon"]]
    assert "dns" in slugs
