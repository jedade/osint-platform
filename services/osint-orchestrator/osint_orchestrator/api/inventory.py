"""Inventory endpoints — derived assets per target.

Reads only. Anything tenant-scoped goes through `assert_org_member`. We
list ALL org targets (not just those with scans) so the SPA shows untouched
targets with an empty-state instead of dropping them silently.

Multi-engine: this endpoint feeds Inventory + Graph + TargetDetail. It
aggregates every successful engine run from the latest scan. Adding a new
engine that contributes assets only requires registering a handler in
`domain/assets.py` — no change here.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from osint_common.authz import assert_org_member
from osint_common.errors import NotFoundError
from osint_orchestrator.db.models import ScanRun
from osint_orchestrator.deps import (
    AuthCtxDep,
    get_scans_repo,
    get_targets_repo,
)
from osint_orchestrator.domain.assets import (
    DerivedAssets,
    EngineRunPayload,
    derive_target_assets,
)
from osint_orchestrator.dtos.inventory import (
    AssetCnameDTO,
    AssetIPDTO,
    AssetMxDTO,
    AssetNsDTO,
    AssetSubdomainDTO,
    AssetTxtDTO,
    AssetWhoisDTO,
    InventoryDTO,
    TargetAssetsDTO,
)
from osint_orchestrator.repositories.scans import ScanRepository
from osint_orchestrator.repositories.targets import TargetRepository

org_router = APIRouter(prefix="/api/v1/orgs/{org_id}", tags=["Inventory"])
target_router = APIRouter(
    prefix="/api/v1/orgs/{org_id}/targets/{target_id}",
    tags=["Inventory"],
)


def _runs_to_payloads(runs: list[ScanRun]) -> list[EngineRunPayload]:
    """Map ORM rows to the lean dataclass the asset dispatcher expects."""
    return [
        EngineRunPayload(engine_slug=r.engine_slug, output=r.normalized_output_json) for r in runs
    ]


def _to_dto(derived: DerivedAssets) -> TargetAssetsDTO:
    return TargetAssetsDTO(
        target_id=derived.target_id,
        target_value=derived.target_value,
        target_type=derived.target_type,
        last_scan_id=derived.last_scan_id,
        last_scan_at=derived.last_scan_at,
        contributing_engines=list(derived.contributing_engines),
        ips=[AssetIPDTO(value=i.value, version=i.version, ttl=i.ttl) for i in derived.ips],
        mail_servers=[
            AssetMxDTO(value=m.value, priority=m.priority, raw=m.raw) for m in derived.mail_servers
        ],
        name_servers=[AssetNsDTO(value=n.value, ttl=n.ttl) for n in derived.name_servers],
        aliases=[AssetCnameDTO(value=c.value, ttl=c.ttl) for c in derived.aliases],
        txt_records=[
            AssetTxtDTO(kind=t.kind, raw=t.raw, parsed=t.parsed) for t in derived.txt_records
        ],
        subdomains=[
            AssetSubdomainDTO(value=s.value, sources=s.sources, wildcard=s.wildcard)
            for s in derived.subdomains
        ],
        whois=(
            AssetWhoisDTO(
                available=derived.whois.available,
                privacy_protected=derived.whois.privacy_protected,
                registrar=derived.whois.registrar,
                registrant=derived.whois.registrant,
                created_at=derived.whois.created_at,
                expires_at=derived.whois.expires_at,
                updated_at=derived.whois.updated_at,
                nameservers=derived.whois.nameservers,
                status_codes=derived.whois.status_codes,
            )
            if derived.whois is not None
            else None
        ),
    )


@org_router.get(
    "/inventory",
    response_model=InventoryDTO,
    summary="All targets with their derived assets (across engines)",
)
async def list_inventory(
    org_id: UUID,
    ctx: AuthCtxDep,
    targets_repo: Annotated[TargetRepository, Depends(get_targets_repo)],
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
) -> InventoryDTO:
    assert_org_member(ctx, org_id)
    targets = await targets_repo.list_for_org(org_id)
    if not targets:
        return InventoryDTO(targets=[])

    # Index latest completed scan + all its `done` runs by target_id.
    pairs = await scans_repo.latest_completed_per_target(org_id)
    by_target = {scan.target_id: (scan, runs) for scan, runs in pairs}

    out: list[TargetAssetsDTO] = []
    for tgt in targets:
        entry = by_target.get(tgt.id)
        if entry is None:
            # Target exists but has never been scanned (or never completed).
            derived = derive_target_assets(
                target_id=tgt.id,
                target_value=tgt.value,
                target_type=tgt.type,
                runs=[],
            )
        else:
            scan, runs = entry
            derived = derive_target_assets(
                target_id=tgt.id,
                target_value=tgt.value,
                target_type=tgt.type,
                runs=_runs_to_payloads(runs),
                last_scan_id=scan.id,
                last_scan_at=scan.finished_at,
            )
        out.append(_to_dto(derived))

    # Stable ordering: alphabetical by target value.
    out.sort(key=lambda t: t.target_value.lower())
    return InventoryDTO(targets=out)


@target_router.get(
    "/assets",
    response_model=TargetAssetsDTO,
    summary="Derived assets for one target (across engines)",
)
async def get_target_assets(
    org_id: UUID,
    target_id: UUID,
    ctx: AuthCtxDep,
    targets_repo: Annotated[TargetRepository, Depends(get_targets_repo)],
    scans_repo: Annotated[ScanRepository, Depends(get_scans_repo)],
) -> TargetAssetsDTO:
    assert_org_member(ctx, org_id)
    tgt = await targets_repo.get(target_id, org_id=org_id)
    if tgt is None:
        raise NotFoundError("target")

    pairs = await scans_repo.latest_completed_per_target(org_id)
    match = next(((s, r) for (s, r) in pairs if s.target_id == target_id), None)
    if match is None:
        derived = derive_target_assets(
            target_id=tgt.id,
            target_value=tgt.value,
            target_type=tgt.type,
            runs=[],
        )
    else:
        scan, runs = match
        derived = derive_target_assets(
            target_id=tgt.id,
            target_value=tgt.value,
            target_type=tgt.type,
            runs=_runs_to_payloads(runs),
            last_scan_id=scan.id,
            last_scan_at=scan.finished_at,
        )
    return _to_dto(derived)
