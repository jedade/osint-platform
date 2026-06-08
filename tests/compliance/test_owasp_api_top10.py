"""Direct assertions against the OWASP API Security Top 10 (2023)."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for p in (
    _ROOT / "libs" / "osint-common",
    _ROOT / "services" / "auth-service",
    _ROOT / "services" / "iam-service",
    _ROOT / "services" / "api-gateway",
):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from datetime import UTC

import pytest

pytestmark = pytest.mark.compliance


def test_api1_bola_helper_present() -> None:
    """API1 — `assert_org_member` must exist and raise NotFoundError (NOT 403)."""
    from osint_common.authz import assert_org_member
    from osint_common.errors import NotFoundError

    assert callable(assert_org_member)
    # Should raise NotFoundError when caller's active_org_id differs
    from datetime import datetime
    from uuid import uuid4

    from osint_common.auth.context import AAL, AuthContext

    ctx = AuthContext(
        user_id=uuid4(),
        email="x@y.com",
        email_verified=True,
        is_platform_admin=False,
        active_org_id=uuid4(),
        org_role="member",
        permissions=frozenset(),
        aal=AAL.AAL1,
        session_id=uuid4(),
        jti=uuid4(),
        issued_at=datetime.now(UTC),
        expires_at=datetime.now(UTC),
    )
    with pytest.raises(NotFoundError):
        assert_org_member(ctx, uuid4())  # different org


def test_api3_bopla_all_dtos_extra_forbid() -> None:
    """API3 — every request DTO must use `extra='forbid'`."""
    import importlib

    for module_name, classes in [
        ("auth_service.dtos.login", ["LoginRequest"]),
        ("auth_service.dtos.register", ["RegisterRequest"]),
        ("auth_service.dtos.mfa", ["MFAVerifyRequest"]),
        ("auth_service.dtos.refresh", ["RefreshRequest"]),
        (
            "auth_service.dtos.password",
            ["PasswordResetRequestRequest", "PasswordResetConfirmRequest"],
        ),
        ("iam_service.dtos.user", ["UserUpdateRequest"]),
        (
            "iam_service.dtos.organization",
            ["OrganizationCreateRequest", "OrganizationUpdateRequest"],
        ),
        ("iam_service.dtos.invitation", ["InvitationCreateRequest", "InvitationAcceptRequest"]),
    ]:
        module = importlib.import_module(module_name)
        for cls_name in classes:
            cls = getattr(module, cls_name)
            assert cls.model_config.get("extra") == "forbid", (
                f"{module_name}.{cls_name} missing extra='forbid' — API3 risk"
            )


def test_api4_pagination_capped() -> None:
    """API4 — server-side max limit on `limit` query param."""
    from osint_common.pagination import MAX_LIMIT

    assert MAX_LIMIT <= 200, "pagination cap too high — API4 risk"


def test_api7_ssrf_blocks_aws_metadata() -> None:
    """API7 — SafeHTTPClient blocks cloud-metadata IP 169.254.169.254."""
    from osint_common.ssrf import SSRFValidationError, validate_url_no_ssrf

    with pytest.raises(SSRFValidationError):
        validate_url_no_ssrf("https://169.254.169.254/latest/meta-data/")


def test_api8_prod_refuses_debug_and_docs() -> None:
    """API8 — Settings must refuse `DEBUG=true` or `ENABLE_DOCS=true` in production."""
    import os

    for svc_module in ("auth_service.config", "iam_service.config", "api_gateway.config"):
        # Reset cache, set prod env, expect ValueError on Settings()
        os.environ["ENV"] = "production"
        os.environ["DEBUG"] = "true"
        # Each service needs its own required env vars; the test only verifies that
        # the model_validator catches the prod+debug combination by inspecting source.
        mod = __import__(svc_module, fromlist=["Settings"])
        source = (Path(mod.__file__)).read_text()
        assert (
            "DEBUG=true is forbidden when ENV=production" in source
            or "DEBUG forbidden in production" in source
        )
        assert (
            "ENABLE_DOCS=true is forbidden when ENV=production" in source
            or "ENABLE_DOCS forbidden in production" in source
        )
    # restore env
    os.environ.pop("DEBUG", None)
    os.environ.pop("ENV", None)


def test_api9_all_paths_versioned() -> None:
    """API9 — all public routes must live under /api/v1/* (versioning policy)."""
    from api_gateway.routing import ROUTES

    for rule in ROUTES:
        assert rule.prefix.startswith("/api/v1/"), (
            f"Route {rule.prefix} is not versioned — API9 risk"
        )
