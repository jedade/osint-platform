"""Event envelope + canonical event type registry.

Event names use a `<aggregate>.<verb>` past-tense convention:
    user.registered, user.email_verified, user.deleted
    organization.created, organization.deleted
    role.assigned, role.revoked
    auth.login_succeeded, auth.login_failed, auth.mfa_succeeded
    invitation.sent, invitation.accepted, invitation.revoked
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class EventType(StrEnum):
    """Closed registry of event types. Adding one is a deliberate API change."""

    # User lifecycle
    USER_REGISTERED = "user.registered"
    USER_EMAIL_VERIFIED = "user.email_verified"
    USER_PASSWORD_CHANGED = "user.password_changed"
    USER_DELETED = "user.deleted"
    USER_LOCKED = "user.locked"
    USER_UNLOCKED = "user.unlocked"
    # Janitor: account never confirmed its email within UNVERIFIED_TTL_DAYS.
    # Auth-service deletes credentials; iam-service drops the matching user row
    # and any auto-created personal organization upon consuming this event.
    USER_PURGED_UNVERIFIED = "user.purged_unverified"

    # Auth events
    AUTH_LOGIN_SUCCEEDED = "auth.login_succeeded"
    AUTH_LOGIN_FAILED = "auth.login_failed"
    AUTH_MFA_SUCCEEDED = "auth.mfa_succeeded"
    AUTH_MFA_FAILED = "auth.mfa_failed"
    AUTH_TOKEN_REVOKED = "auth.token_revoked"
    AUTH_SESSION_TERMINATED = "auth.session_terminated"

    # Organization lifecycle
    ORGANIZATION_CREATED = "organization.created"
    ORGANIZATION_UPDATED = "organization.updated"
    ORGANIZATION_DELETED = "organization.deleted"

    # Membership / role
    MEMBERSHIP_GRANTED = "membership.granted"
    MEMBERSHIP_REVOKED = "membership.revoked"
    ROLE_ASSIGNED = "role.assigned"
    ROLE_REVOKED = "role.revoked"

    # Invitations
    INVITATION_SENT = "invitation.sent"
    INVITATION_ACCEPTED = "invitation.accepted"
    INVITATION_REVOKED = "invitation.revoked"


class EventEnvelope(BaseModel):
    """Canonical envelope around every event payload.

    `event_id` is the idempotency key for consumers.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: UUID = Field(default_factory=uuid4)
    event_type: EventType
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    producer_service: str
    aggregate_type: str       # e.g. "user", "organization"
    aggregate_id: str
    correlation_id: UUID | None = None
    schema_version: int = 1
    payload: dict[str, Any]
