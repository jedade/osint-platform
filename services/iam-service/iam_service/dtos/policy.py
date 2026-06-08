"""Policy signing + onboarding DTOs."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PolicyStatusDTO(BaseModel):
    """Where the org stands w.r.t. the current charter version."""

    model_config = ConfigDict(extra="forbid")

    organization_id: UUID
    current_policy_version: str
    signed: bool
    signed_at: datetime | None = None
    signed_version: str | None = None
    signed_locale: str | None = None
    signed_via: Literal["code", "signature"] | None = None
    signed_by_user_id: UUID | None = None
    needs_resign: bool = False  # true when signed_version != current


class PolicySignRequestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    locale: Literal["fr", "en"] = "fr"


class PolicySignRequestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_id: UUID
    expires_in: int
    method: Literal["code"] = "code"
    message: str = "A 6-digit code has been emailed. Confirm with /policy/sign/confirm."


class PolicySignConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(..., min_length=4, max_length=12, pattern=r"^[0-9]+$")


class PolicySignInlineRequest(BaseModel):
    """Alternative: user signs by typing the org name verbatim."""

    model_config = ConfigDict(extra="forbid")
    typed_organization_name: str = Field(..., min_length=1, max_length=120)
    locale: Literal["fr", "en"] = "fr"


class OnboardingStateDTO(BaseModel):
    """High-level onboarding progress for the SPA's stepper."""

    model_config = ConfigDict(extra="forbid")
    organization_id: UUID
    account_created: bool = True  # by definition — we wouldn't have a session otherwise
    plan_chosen: bool
    plan_chosen_at: datetime | None = None
    policy_signed: bool
    policy_signed_at: datetime | None = None
    tour_completed: bool
    tour_completed_at: datetime | None = None
    completed: bool


class OnboardingCompleteStepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: Literal["plan", "tour"]
