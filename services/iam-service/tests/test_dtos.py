"""DTO validation tests — strict mode + mass-assignment guards (API3)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from iam_service.dtos.organization import OrganizationCreateRequest, OrganizationUpdateRequest
from iam_service.dtos.user import UserUpdateRequest


def test_user_update_rejects_is_platform_admin() -> None:
    # API3 — mass assignment: even if the client tries to elevate, schema rejects.
    with pytest.raises(ValidationError):
        UserUpdateRequest(full_name="A", is_platform_admin=True)  # type: ignore[call-arg]


def test_user_update_rejects_status() -> None:
    with pytest.raises(ValidationError):
        UserUpdateRequest(full_name="A", status="deleted")  # type: ignore[call-arg]


def test_org_update_rejects_plan() -> None:
    with pytest.raises(ValidationError):
        OrganizationUpdateRequest(plan="enterprise")  # type: ignore[call-arg]


def test_org_create_rejects_plan() -> None:
    with pytest.raises(ValidationError):
        OrganizationCreateRequest(name="X", plan="enterprise")  # type: ignore[call-arg]


def test_org_create_country_strict_length() -> None:
    with pytest.raises(ValidationError):
        OrganizationCreateRequest(name="X", country="FRA")  # ISO alpha-2 only
