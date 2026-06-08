"""Audit logs — append-only with hash chain (ASVS V16.3).

The Postgres RULES on `audit_logs` (created in the initial migration) discard
any UPDATE / DELETE silently, so this repository can ONLY insert. Even with
direct SQL access, tampering is impossible without dropping the rule (which
itself shows up in WAL).
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import AuditLog


def compute_current_hash(
    *,
    previous_hash: str | None,
    organization_id: UUID | None,
    actor_user_id: UUID | None,
    actor_type: str,
    action: str,
    target_type: str | None,
    target_id: str | None,
    metadata: dict[str, Any],
    severity: str,
    created_at_iso: str,
) -> str:
    """SHA-256(previous_hash || canonical(event))."""
    payload = {
        "previous_hash": previous_hash,
        "organization_id": str(organization_id) if organization_id else None,
        "actor_user_id": str(actor_user_id) if actor_user_id else None,
        "actor_type": actor_type,
        "action": action,
        "target_type": target_type,
        "target_id": target_id,
        "metadata": metadata,
        "severity": severity,
        "created_at": created_at_iso,
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


class AuditLogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def latest_hash_for_org(self, organization_id: UUID | None) -> str | None:
        stmt = (
            select(AuditLog.current_hash)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.id.desc())
            .limit(1)
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def append(
        self,
        *,
        organization_id: UUID | None,
        actor_user_id: UUID | None,
        actor_type: str,
        action: str,
        target_type: str | None,
        target_id: str | None,
        metadata: dict[str, Any] | None = None,
        ip: str | None = None,
        user_agent: str | None = None,
        severity: str = "info",
    ) -> AuditLog:
        metadata = metadata or {}
        previous = await self.latest_hash_for_org(organization_id)
        now = datetime.now(UTC)
        current = compute_current_hash(
            previous_hash=previous,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            actor_type=actor_type,
            action=action,
            target_type=target_type,
            target_id=target_id,
            metadata=metadata,
            severity=severity,
            created_at_iso=now.isoformat(),
        )
        row = AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            actor_type=actor_type,
            action=action,
            target_type=target_type,
            target_id=target_id,
            metadata_=metadata,
            ip_address=ip,
            user_agent=user_agent,
            severity=severity,
            previous_hash=previous,
            current_hash=current,
            created_at=now,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def list_for_org(
        self, organization_id: UUID, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[AuditLog], int]:
        from sqlalchemy import func

        total_stmt = (
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.organization_id == organization_id)
        )
        total = int((await self._s.execute(total_stmt)).scalar_one())
        stmt = (
            select(AuditLog)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self._s.execute(stmt)).scalars().all())
        return items, total
