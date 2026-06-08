"""Integration: audit-log hash chain stays consistent + RULES block tampering."""

from __future__ import annotations

from uuid import uuid4

import pytest
from iam_service.db.session import SessionFactory, engine
from iam_service.domain.audit_service import AuditService
from iam_service.repositories.audit_logs import AuditLogRepository, compute_current_hash
from sqlalchemy import text

pytestmark = pytest.mark.integration


async def test_chain_is_built_correctly() -> None:
    org_id = uuid4()
    actor = uuid4()
    async with SessionFactory() as session:
        svc = AuditService(AuditLogRepository(session))
        for i in range(3):
            await svc.record(
                action="org.updated",
                organization_id=org_id,
                actor_user_id=actor,
                target_type="org",
                target_id=str(org_id),
                metadata={"i": i},
            )
        await session.commit()

    async with engine.begin() as conn:
        rows = (
            await conn.execute(
                text("""
                SELECT previous_hash, current_hash, action, metadata, actor_type, severity, created_at
                FROM audit_logs
                WHERE organization_id = :o
                ORDER BY id
            """),
                {"o": str(org_id)},
            )
        ).fetchall()
    assert len(rows) == 3
    # Each entry's previous_hash must match the prior entry's current_hash.
    prev = None
    for prev_hash, current_hash, *_ in rows:
        assert prev_hash == prev
        assert current_hash and len(current_hash) == 64
        prev = current_hash


async def test_postgres_rules_block_update_and_delete() -> None:
    org_id = uuid4()
    async with SessionFactory() as session:
        await AuditService(AuditLogRepository(session)).record(
            action="org.created",
            organization_id=org_id,
            actor_user_id=None,
            actor_type="system",
            target_type="org",
            target_id=str(org_id),
        )
        await session.commit()

    # Attempt UPDATE — the rule rewrites this to no-op.
    async with engine.begin() as conn:
        (
            await conn.execute(
                text("SELECT current_hash FROM audit_logs WHERE organization_id = :o LIMIT 1"),
                {"o": str(org_id)},
            )
        ).scalar_one()
        await conn.execute(
            text("UPDATE audit_logs SET action = 'tampered' WHERE organization_id = :o"),
            {"o": str(org_id)},
        )
        after_update = (
            await conn.execute(
                text("SELECT action FROM audit_logs WHERE organization_id = :o LIMIT 1"),
                {"o": str(org_id)},
            )
        ).scalar_one()
    assert after_update != "tampered"

    # Attempt DELETE — same: rule no-ops.
    async with engine.begin() as conn:
        await conn.execute(
            text("DELETE FROM audit_logs WHERE organization_id = :o"), {"o": str(org_id)}
        )
        still = (
            await conn.execute(
                text("SELECT COUNT(*) FROM audit_logs WHERE organization_id = :o"),
                {"o": str(org_id)},
            )
        ).scalar_one()
    assert still == 1


async def test_compute_current_hash_matches_storage() -> None:
    """The helper used by repos must match what we'd recompute from row contents."""
    org_id = uuid4()
    async with SessionFactory() as session:
        await AuditService(AuditLogRepository(session)).record(
            action="user.deleted",
            organization_id=org_id,
            actor_user_id=None,
            actor_type="system",
            target_type="user",
            target_id="abc",
            metadata={"reason": "test"},
            severity="warning",
        )
        await session.commit()

    async with engine.begin() as conn:
        row = (
            await conn.execute(
                text("""
            SELECT previous_hash, current_hash, organization_id, actor_user_id,
                   actor_type, action, target_type, target_id, metadata, severity, created_at
            FROM audit_logs WHERE organization_id = :o LIMIT 1
        """),
                {"o": str(org_id)},
            )
        ).first()
    assert row is not None
    prev_h, expected_h, org, actor, atype, action, ttype, tid, meta, sev, created = row

    from uuid import UUID

    recomputed = compute_current_hash(
        previous_hash=prev_h,
        organization_id=UUID(str(org)) if org else None,
        actor_user_id=UUID(str(actor)) if actor else None,
        actor_type=atype,
        action=action,
        target_type=ttype,
        target_id=tid,
        metadata=meta,
        severity=sev,
        created_at_iso=created.isoformat(),
    )
    assert recomputed == expected_h
