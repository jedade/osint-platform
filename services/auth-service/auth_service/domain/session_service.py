"""Refresh-token + session lifecycle.

Family-based rotation invariant (ASVS V7.3):
- A successful refresh: revokes the OLD token, creates a NEW one in the same
  family_id, links them via `replaced_by_id`.
- Replay detection: if a token already revoked is presented, we revoke the
  ENTIRE family — every refresh derived from the original login. The user must
  log in again.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from osint_common.crypto import sha256_hex
from osint_common.errors import AuthenticationError

from auth_service.config import Settings
from auth_service.db.models import RefreshToken
from auth_service.repositories.active_sessions import ActiveSessionRepository
from auth_service.repositories.refresh_tokens import RefreshTokenRepository


@dataclass(slots=True)
class IssuedRefresh:
    token: str            # raw token (only available right after issuance)
    token_id: UUID
    family_id: UUID
    expires_at: datetime


@dataclass(slots=True)
class SessionService:
    settings: Settings
    refresh_repo: RefreshTokenRepository
    session_repo: ActiveSessionRepository

    @staticmethod
    def _generate_token() -> str:
        # 32 bytes (256 bits) of entropy, URL-safe.
        return secrets.token_urlsafe(32)

    async def create_session_and_refresh(
        self,
        *,
        user_id: UUID,
        device_fingerprint: str | None,
        device_label: str | None,
        ip: str | None,
        user_agent: str | None,
        aal: str,
        family_id: UUID | None = None,
    ) -> tuple[IssuedRefresh, UUID]:
        """Issue a refresh token + open an active session. Returns (refresh, session_id)."""
        token = self._generate_token()
        token_hash = sha256_hex(token)
        refresh = await self.refresh_repo.create(
            user_id=user_id,
            token_hash=token_hash,
            family_id=family_id,
            ttl_seconds=self.settings.JWT_REFRESH_TTL_SECONDS,
            device_fingerprint=device_fingerprint,
            device_label=device_label,
            user_agent=user_agent,
            ip=ip,
            aal=aal,
        )
        session = await self.session_repo.create(
            user_id=user_id,
            refresh_token_id=refresh.id,
            device_fingerprint=device_fingerprint,
            device_label=device_label,
            ip=ip,
            user_agent=user_agent,
            aal=aal,
            idle_timeout_minutes=self.settings.SESSION_IDLE_TIMEOUT_MINUTES,
            absolute_timeout_hours=self.settings.SESSION_ABSOLUTE_TIMEOUT_HOURS,
        )
        return (
            IssuedRefresh(
                token=token,
                token_id=refresh.id,
                family_id=refresh.family_id,
                expires_at=refresh.expires_at,
            ),
            session.id,
        )

    async def rotate(
        self,
        *,
        presented_token: str,
        ip: str | None,
        user_agent: str | None,
    ) -> tuple[IssuedRefresh, RefreshToken]:
        """Validate + rotate the refresh token. Returns (new_refresh, old_row).

        Raises AuthenticationError on any anomaly (expired, revoked, unknown).
        On revoked-replay, the ENTIRE family is revoked before raising.
        """
        token_hash = sha256_hex(presented_token)
        row = await self.refresh_repo.get_by_hash(token_hash)
        if row is None:
            raise AuthenticationError("invalid refresh token")
        now = datetime.now(timezone.utc)

        if row.revoked_at is not None:
            # Replay detected — revoke the whole family (ASVS V7.3).
            await self.refresh_repo.revoke_family(row.family_id, reason="replay_detected")
            raise AuthenticationError("refresh token reused — session terminated")

        if row.expires_at < now:
            raise AuthenticationError("refresh token expired")

        # Issue a new token in the same family
        new_token = self._generate_token()
        new_hash = sha256_hex(new_token)
        new_row = await self.refresh_repo.create(
            user_id=row.user_id,
            token_hash=new_hash,
            family_id=row.family_id,
            ttl_seconds=self.settings.JWT_REFRESH_TTL_SECONDS,
            device_fingerprint=row.device_fingerprint,
            device_label=row.device_label,
            user_agent=user_agent or row.user_agent,
            ip=ip or row.ip_address,
            aal=row.aal or "AAL1",
        )
        # Revoke the old one, link via replaced_by_id
        await self.refresh_repo.revoke(row.id, reason="rotated", replaced_by_id=new_row.id)

        return (
            IssuedRefresh(
                token=new_token,
                token_id=new_row.id,
                family_id=new_row.family_id,
                expires_at=new_row.expires_at,
            ),
            row,
        )

    async def revoke_token(self, token: str, *, reason: str = "logout") -> None:
        row = await self.refresh_repo.get_by_hash(sha256_hex(token))
        if row is None:
            return
        await self.refresh_repo.revoke(row.id, reason=reason)
        await self.session_repo.delete_by_refresh_token(row.id)

    async def revoke_all_for_user(self, user_id: UUID, *, reason: str = "logout_all") -> int:
        await self.session_repo.delete_for_user(user_id)
        return await self.refresh_repo.revoke_all_for_user(user_id, reason=reason)
