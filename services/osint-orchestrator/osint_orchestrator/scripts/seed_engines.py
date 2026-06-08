"""Populate `families` + `engines` tables from the SDK metadata.

Run via:
    uv run python -m osint_orchestrator.scripts.seed_engines

Idempotent: re-running upserts metadata. Wired into `make migrate` so a fresh
DB is immediately ready to accept scan requests.

Why not auto-discover at HTTP-time? The catalog endpoints (`GET /engines`)
serve hundreds of rows in production; a DB read is cheap, a registry walk
isn't. We also want the catalog to outlive a hot-reload of the SDK without
breaking the route schema cache.
"""

from __future__ import annotations

import asyncio

import structlog

from osint_common.engines.registry import discover_engines

from osint_orchestrator.db.session import SessionFactory
from osint_orchestrator.repositories.engines import EngineRepository, FamilyRepository

logger = structlog.get_logger(__name__)


# Family display metadata — keeps slugs short, names human, ships with FR copy
# inside the description (the SPA already speaks FR by default).
FAMILY_META: dict[str, tuple[str, str]] = {
    "recon": (
        "Reconnaissance passive",
        "Sources publiques techniques (DNS, certificats, archives) — aucun trafic vers la cible.",
    ),
    "socmint": (
        "SOCMINT",
        "Réseaux sociaux publics : profils, posts, métadonnées publiques.",
    ),
    "imint_geoint": (
        "IMINT / GEOINT",
        "Imagerie satellite + géolocalisation publique (OSM, etc.).",
    ),
    "sigint": (
        "SIGINT",
        "Signaux et protocoles publics (BGP, certificats CT, etc.).",
    ),
    "cti": (
        "CTI",
        "Cyber Threat Intel : flux IoC, fuites publiques, listes noires.",
    ),
}


async def seed() -> None:
    registry = discover_engines()
    if not registry:
        logger.warning("seed_engines_empty_registry")
        return

    async with SessionFactory() as session:
        fam_repo = FamilyRepository(session)
        eng_repo = EngineRepository(session)

        # Ensure every family referenced by an engine exists.
        family_slugs_seen: set[str] = set()
        for engine_cls in registry.values():
            family_slug: str = getattr(engine_cls, "family")
            family_slugs_seen.add(family_slug)

        for fam_slug in family_slugs_seen:
            name, desc = FAMILY_META.get(fam_slug, (fam_slug.title(), None))
            await fam_repo.upsert(slug=fam_slug, name=name, description=desc)

        # Upsert engines + their tool metadata.
        for engine_cls in registry.values():
            slug: str = getattr(engine_cls, "slug")
            family_slug: str = getattr(engine_cls, "family")
            name: str = getattr(engine_cls, "name")
            description: str | None = getattr(engine_cls, "description", None)
            version: str = getattr(engine_cls, "version", "1.0")
            target_types = [str(t) for t in getattr(engine_cls, "target_types", ())]

            tools_json: list[dict] = []
            for tool_cls in getattr(engine_cls, "tools", ()):
                # Required ClassVars
                tool_payload: dict[str, object] = {
                    "slug": getattr(tool_cls, "slug"),
                    "name": getattr(tool_cls, "name"),
                    "publisher": getattr(tool_cls, "publisher"),
                    "free": getattr(tool_cls, "free", True),
                    "passive": getattr(tool_cls, "passive", True),
                }
                # Optional catalogue metadata — fall through to None when
                # the tool doesn't expose it. The SPA renders "—" for nulls.
                for optional_field in (
                    "description",
                    "homepage_url",
                    "repository_url",
                    "license",
                    "maintenance_status",
                    "last_update",
                ):
                    tool_payload[optional_field] = getattr(tool_cls, optional_field, None)
                tools_json.append(tool_payload)

            output_schema = getattr(engine_cls, "output_schema", None)
            output_schema_json = (
                output_schema.model_json_schema() if output_schema is not None else {}
            )

            await eng_repo.upsert(
                slug=slug,
                family_slug=family_slug,
                name=name,
                description=description,
                version=version,
                target_types=target_types,
                output_schema_json=output_schema_json,
                tools_json=tools_json,
                passive_only=True,
            )
            logger.info("engine_upserted", slug=slug, tools=len(tools_json))

        await session.commit()
        logger.info("seed_engines_done", families=len(family_slugs_seen), engines=len(registry))


def main() -> None:
    asyncio.run(seed())


if __name__ == "__main__":
    main()
