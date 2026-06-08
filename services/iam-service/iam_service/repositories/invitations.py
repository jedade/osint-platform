"""Invitations storage."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_service.db.models import Invitation


class InvitationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        organization_id: UUID,
        email: str,
        role_id: UUID,
        invited_by: UUID,
        token_hash: str,
        ttl_hours: int = 168,
    ) -> Invitation:
        row = Invitation(
            id=uuid4(),
            organization_id=organization_id,
            email=email,
            role_id=role_id,
            invited_by_user_id=invited_by,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=ttl_hours),
            status="pending",
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def get_pending_by_token(self, token_hash: str) -> Invitation | None:
        stmt = select(Invitation).where(
            Invitation.token_hash == token_hash, Invitation.status == "pending"
        )
        return (await self._s.execute(stmt)).scalar_one_or_none()

    async def get(self, invitation_id: UUID) -> Invitation | None:
        return await self._s.get(Invitation, invitation_id)

    async def list_for_org(self, organization_id: UUID, *, status: str | None = None) -> list[Invitation]:
        stmt = select(Invitation).where(Invitation.organization_id == organization_id)
        if status is not None:
            stmt = stmt.where(Invitation.status == status)
        stmt = stmt.order_by(Invitation.created_at.desc())
        return list((await self._s.execute(stmt)).scalars().all())

    async def list_pending_for_email(self, email: str) -> list[Invitation]:
        """Pending, non-expired invitations addressed to a given email.

        Used at user-registration time to detect "this person is being onboarded
        via an invitation" and skip the personal-org creation accordingly.
        """
        now = datetime.now(timezone.utc)
        stmt = (
            select(Invitation)
            .where(
                Invitation.email == email.lower().strip(),
                Invitation.status == "pending",
                Invitation.expires_at > now,
            )
            .order_by(Invitation.created_at.desc())
        )
        return list((await self._s.execute(stmt)).scalars().all())

    async def mark_accepted(self, invitation_id: UUID) -> None:
        row = await self.get(invitation_id)
        if row is not None:
            row.status = "accepted"
            row.accepted_at = datetime.now(timezone.utc)

    async def mark_revoked(self, invitation_id: UUID) -> None:
        row = await self.get(invitation_id)
        if row is not None:
            row.status = "revoked"
            row.revoked_at = datetime.now(timezone.utc)
