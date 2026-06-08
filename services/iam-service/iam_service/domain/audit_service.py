"""Audit service — thin wrapper exposing only `record(...)` to callers.

Domain services use this; they never touch the audit repo directly. That way
every audit insert goes through one chokepoint, and any future change to the
hash chain or PII rules is enforced uniformly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from iam_service.repositories.audit_logs import AuditLogRepository


@dataclass(slots=True)
class AuditService:
    repo: AuditLogRepository

    async def record(
        self,
        *,
        action: str,
        organization_id: UUID | None,
        actor_user_id: UUID | None,
        actor_type: str = "user",
        target_type: str | None = None,
        target_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        ip: str | None = None,
        user_agent: str | None = None,
        severity: str = "info",
    ) -> None:
        await self.repo.append(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            actor_type=actor_type,
            action=action,
            target_type=target_type,
            target_id=target_id,
            metadata=metadata or {},
            ip=ip,
            user_agent=user_agent,
            severity=severity,
        )
