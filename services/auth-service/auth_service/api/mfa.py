"""MFA endpoints — Phase 1 supports email OOB."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, Request

from osint_common.auth.context import AAL
from osint_common.errors import AuthenticationError

from auth_service.clients.iam_client import IAMClient
from auth_service.config import Settings
from auth_service.deps import (
    SettingsDep,
    client_ip,
    get_iam_client,
    get_jwt_service,
    get_login_service,
    get_mfa_service,
    get_rate_limiter,
    get_session_service,
    user_agent,
)
from auth_service.domain.jwt_service import JWTService
from auth_service.domain.login_service import LoginService
from auth_service.domain.mfa_service import MFAService
from auth_service.domain.rate_limiter import RateLimiter
from auth_service.domain.session_service import SessionService
from auth_service.dtos.login import LoginSuccessResponse
from auth_service.dtos.mfa import MFAVerifyRequest

router = APIRouter(prefix="/auth/mfa", tags=["Authentication"])


@router.post(
    "/verify",
    response_model=LoginSuccessResponse,
    summary="Verify the MFA code emailed during login",
)
async def verify_mfa(
    payload: MFAVerifyRequest,
    request: Request,
    settings: SettingsDep,
    jwt_service: Annotated[JWTService, Depends(get_jwt_service)],
    mfa_service: Annotated[MFAService, Depends(get_mfa_service)],
    login_service: Annotated[LoginService, Depends(get_login_service)],
    session_service: Annotated[SessionService, Depends(get_session_service)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    iam_client: Annotated[IAMClient, Depends(get_iam_client)],
) -> LoginSuccessResponse:
    # Validate the mfa_token first (RS256, purpose='mfa_login')
    try:
        claims = await jwt_service.validate(
            payload.mfa_token,
            expected_audience=f"{settings.JWT_AUDIENCE}:mfa_login",
        )
    except AuthenticationError:
        raise
    except jwt.PyJWTError as e:
        raise AuthenticationError("invalid mfa token") from e

    user_id = UUID(claims["sub"])
    challenge_id = UUID(claims["challenge_id"])

    await rate_limiter.check_and_increment(
        key=f"mfa_verify:user:{user_id}",
        limit=settings.RATE_LIMIT_MFA_VERIFY_PER_10MIN,
        window_seconds=600,
    )

    ip = client_ip(request)
    ua = user_agent(request)

    await mfa_service.verify(challenge_id=challenge_id, presented_code=payload.code)
    creds = await login_service.confirm_mfa(user_id=user_id, ip=ip, user_agent=ua)

    issued_refresh, session_id = await session_service.create_session_and_refresh(
        user_id=user_id,
        device_fingerprint=None,
        device_label=None,
        ip=ip,
        user_agent=ua,
        aal=AAL.AAL2.value,
    )
    iam_ctx = await iam_client.resolve_context(user_id=user_id)
    access_token = await jwt_service.sign_access_token(
        user_id=user_id,
        email=creds.email,
        email_verified=True,
        is_platform_admin=iam_ctx.is_platform_admin,
        active_org_id=iam_ctx.active_org.organization_id if iam_ctx.active_org else None,
        org_role=iam_ctx.active_org.role_slug if iam_ctx.active_org else None,
        permissions=list(iam_ctx.active_org.permissions) if iam_ctx.active_org else [],
        aal=AAL.AAL2,
        amr=["pwd", "otp"],
        session_id=session_id,
    )
    await request.state.db.commit()
    return LoginSuccessResponse(
        access_token=access_token,
        refresh_token=issued_refresh.token,
        access_expires_in=settings.JWT_ACCESS_TTL_SECONDS,
        refresh_expires_in=settings.JWT_REFRESH_TTL_SECONDS,
        aal=AAL.AAL2.value,
        session_id=session_id,
    )
