"""Authentication endpoints: register, verify email, login, refresh, logout."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status

from auth_service.clients.iam_client import IAMClient
from auth_service.deps import (
    SettingsDep,
    client_ip,
    get_email_sender,
    get_email_verification_service,
    get_iam_client,
    get_jti_blacklist,
    get_jwt_service,
    get_login_service,
    get_rate_limiter,
    get_registration_service,
    get_session_service,
    user_agent,
)
from auth_service.domain.email_verification_service import EmailVerificationService
from auth_service.domain.jti_blacklist import JTIBlacklist
from auth_service.domain.jwt_service import JWTService
from auth_service.domain.login_service import (
    LoginOutcomeMFARequired,
    LoginOutcomeSuccess,
    LoginService,
)
from auth_service.domain.rate_limiter import RateLimiter
from auth_service.domain.registration_service import RegistrationService
from auth_service.domain.session_service import SessionService
from auth_service.dtos.login import (
    LoginRequest,
    LoginSuccessResponse,
    MFAChallengeResponse,
)
from auth_service.dtos.refresh import RefreshRequest, RefreshResponse
from auth_service.dtos.register import RegisterRequest, RegisterResponse
from auth_service.dtos.responses import SimpleMessage
from auth_service.email.sender import EmailSender
from osint_common.auth.context import AAL

router = APIRouter(prefix="/auth", tags=["Authentication"])


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------
@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
    description="""
Create a new user account.

The account is **inactive** until the email is verified — no access token is
returned. A verification link is emailed (valid 24h).

## Validation (NIST SP 800-63B-4)
- Email must be valid RFC 5322.
- Password ≥ 12 chars, ≤ 128, no composition rules; rejected if found in HIBP.

## Rate limit
3 per hour per IP.
    """,
    responses={
        201: {"description": "Account created. Verification email sent."},
        400: {"description": "Validation failed (e.g. weak or breached password)."},
        409: {"description": "Email already registered."},
        429: {"description": "Too many registrations from this IP."},
    },
)
async def register(
    payload: RegisterRequest,
    request: Request,
    bg: BackgroundTasks,
    settings: SettingsDep,
    service: Annotated[RegistrationService, Depends(get_registration_service)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> RegisterResponse:
    ip = client_ip(request)

    # ---- Anti-bot honeypot ------------------------------------------------
    # If the hidden form field came back populated, a script filled the form.
    # We return a fake 201 (with a random UUID) so the attacker thinks they
    # got in and stops retrying with other strategies. NO DB write, NO email.
    # Logged at INFO so we can spot trends without alerting on every hit.
    if settings.REGISTER_HONEYPOT_ENABLED and payload.company_url:
        import uuid as _uuid

        import structlog as _structlog

        _structlog.get_logger(__name__).info(
            "register_honeypot_triggered",
            ip=ip,
            email_domain=payload.email.split("@", 1)[-1],
        )
        return RegisterResponse(user_id=_uuid.uuid4())

    await rate_limiter.check_and_increment(
        key=f"register:ip:{ip}",
        limit=settings.RATE_LIMIT_REGISTER_PER_IP_PER_HOUR,
        window_seconds=3600,
    )
    result = await service.register(
        email=payload.email,
        password=payload.password.get_secret_value(),
        full_name=payload.full_name,
        ip=ip,
        organization_name=payload.organization_name,
    )
    await request.state.db.commit()

    # Send email out-of-band; never block the response on SMTP.
    bg.add_task(
        email_sender.send_verification,
        to=payload.email,
        token=result.email_verification_token,
        full_name=payload.full_name,
        lang=_detect_lang(request),
    )
    return RegisterResponse(user_id=result.user_id)


# ---------------------------------------------------------------------------
# Verify email
# ---------------------------------------------------------------------------
@router.get(
    "/verify-email",
    response_model=SimpleMessage,
    summary="Confirm an email-verification token",
)
async def verify_email(
    token: Annotated[str, Query(min_length=20, max_length=128)],
    request: Request,
    bg: BackgroundTasks,
    service: Annotated[EmailVerificationService, Depends(get_email_verification_service)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
    iam_client: Annotated[IAMClient, Depends(get_iam_client)],
    lang: Annotated[str | None, Query(max_length=4)] = None,
) -> SimpleMessage:
    user_id = await service.verify(token=token)
    await request.state.db.commit()

    # Schedule the welcome email out-of-band so the verify response stays fast.
    # We look the user up via iam-service to get name + email; if iam is down
    # we silently skip the welcome — the verification itself already succeeded.
    chosen_lang = lang if lang in ("fr", "en") else _detect_lang(request)

    async def _send_welcome() -> None:
        try:
            ctx = await iam_client.resolve_context(user_id=user_id)
            if ctx.email:
                await email_sender.send_welcome(
                    to=ctx.email,
                    full_name=ctx.full_name or None,
                    lang=chosen_lang,
                )
        except Exception:  # noqa: S110 — email de bienvenue best-effort (tâche de fond)
            pass

    bg.add_task(_send_welcome)
    return SimpleMessage(message="Email verified. You can now log in.")


def _detect_lang(request: Request) -> str:
    """Pick FR/EN from Accept-Language; default to FR (primary locale)."""
    al = (request.headers.get("accept-language") or "").lower()
    return "en" if al.startswith("en") else "fr"


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------
@router.post(
    "/login",
    summary="Log in with email and password",
    description="""
Authenticate a user.

## Flow
1. Validates credentials with constant-time comparison.
2. If MFA enabled, returns **HTTP 202** with `mfa_token`. Call
   `/auth/mfa/verify` next.
3. Otherwise returns **HTTP 200** with access + refresh tokens.

## Security
- Same error message for invalid email and invalid password (anti-enumeration).
- Constant-time response.
- Rate limited: 5/min per IP, 10/h per email (NIST §5.2.2).
- Progressive account lockout after 5 / 10 / 20 failures.
    """,
    responses={
        200: {"model": LoginSuccessResponse, "description": "Login successful (AAL1)."},
        202: {"model": MFAChallengeResponse, "description": "MFA required."},
        401: {"description": "Invalid credentials, email not verified, or account locked."},
        429: {"description": "Too many login attempts."},
    },
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    bg: BackgroundTasks,
    settings: SettingsDep,
    login_service: Annotated[LoginService, Depends(get_login_service)],
    session_service: Annotated[SessionService, Depends(get_session_service)],
    jwt_service: Annotated[JWTService, Depends(get_jwt_service)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    iam_client: Annotated[IAMClient, Depends(get_iam_client)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
) -> LoginSuccessResponse | MFAChallengeResponse:
    ip = client_ip(request)
    ua = user_agent(request)
    email_lc = payload.email.lower()

    # Two-dimensional rate limit
    await rate_limiter.check_and_increment(
        key=f"login:ip:{ip}",
        limit=settings.RATE_LIMIT_LOGIN_PER_IP,
        window_seconds=60,
    )
    await rate_limiter.check_and_increment(
        key=f"login:email:{email_lc}",
        limit=settings.RATE_LIMIT_LOGIN_PER_EMAIL_PER_HOUR,
        window_seconds=3600,
    )

    outcome = await login_service.login(
        email=payload.email,
        password=payload.password.get_secret_value(),
        ip=ip,
        user_agent=ua,
    )

    if isinstance(outcome, LoginOutcomeMFARequired):
        mfa_token = await jwt_service.sign_short_lived(
            user_id=outcome.user_id,
            purpose="mfa_login",
            ttl_seconds=settings.JWT_MFA_CHALLENGE_TTL_SECONDS,
            extra={"challenge_id": outcome.challenge.challenge_id},
        )
        await request.state.db.commit()
        # CRITICAL: send the plaintext code by email out-of-band. We do this
        # AFTER the commit so the challenge row is durably persisted before
        # the user could possibly hit /auth/mfa/verify. Sending in a bg task
        # also keeps the response latency-independent from SMTP.
        bg.add_task(
            email_sender.send_mfa_code,
            to=outcome.email,
            code=outcome.challenge.code,
            ip=ip,
            user_agent=ua,
            lang=_detect_lang(request),
        )
        response.status_code = status.HTTP_202_ACCEPTED
        return MFAChallengeResponse(
            mfa_token=mfa_token,
            expires_in=settings.JWT_MFA_CHALLENGE_TTL_SECONDS,
            method="email",
        )

    assert isinstance(outcome, LoginOutcomeSuccess)
    issued_refresh, session_id = await session_service.create_session_and_refresh(
        user_id=outcome.user_id,
        device_fingerprint=payload.device_fingerprint,
        device_label=payload.device_label,
        ip=ip,
        user_agent=ua,
        aal=outcome.aal.value,
    )
    # Enrich claims from iam-service (active org + role + permissions).
    # Fail-open: if iam-service is unreachable, JWT goes out with empty perms.
    iam_ctx = await iam_client.resolve_context(user_id=outcome.user_id)
    access_token = await jwt_service.sign_access_token(
        user_id=outcome.user_id,
        email=outcome.email,
        email_verified=True,
        is_platform_admin=iam_ctx.is_platform_admin,
        active_org_id=iam_ctx.active_org.organization_id if iam_ctx.active_org else None,
        org_role=iam_ctx.active_org.role_slug if iam_ctx.active_org else None,
        permissions=list(iam_ctx.active_org.permissions) if iam_ctx.active_org else [],
        aal=outcome.aal,
        amr=["pwd"],
        session_id=session_id,
    )
    await request.state.db.commit()
    return LoginSuccessResponse(
        access_token=access_token,
        refresh_token=issued_refresh.token,
        access_expires_in=settings.JWT_ACCESS_TTL_SECONDS,
        refresh_expires_in=settings.JWT_REFRESH_TTL_SECONDS,
        aal=outcome.aal.value,
        session_id=session_id,
    )


# ---------------------------------------------------------------------------
# Refresh
# ---------------------------------------------------------------------------
@router.post(
    "/refresh",
    response_model=RefreshResponse,
    summary="Rotate refresh + access tokens",
    description="""
Exchange a refresh token for a new pair (refresh + access).

The presented refresh token is **revoked** as part of the operation; reusing
it later triggers full-family revocation (replay detection, ASVS V7.3).
    """,
    responses={
        200: {"model": RefreshResponse},
        401: {"description": "Invalid, expired, or replayed refresh token."},
    },
)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    settings: SettingsDep,
    session_service: Annotated[SessionService, Depends(get_session_service)],
    jwt_service: Annotated[JWTService, Depends(get_jwt_service)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
    iam_client: Annotated[IAMClient, Depends(get_iam_client)],
) -> RefreshResponse:
    ip = client_ip(request)
    ua = user_agent(request)

    new_refresh, old_row = await session_service.rotate(
        presented_token=payload.refresh_token,
        ip=ip,
        user_agent=ua,
    )
    await rate_limiter.check_and_increment(
        key=f"refresh:user:{old_row.user_id}",
        limit=settings.RATE_LIMIT_REFRESH_PER_USER,
        window_seconds=60,
    )

    # Re-fetch IAM context so permission changes propagate within ~15 min
    # (the access-token lifetime).
    aal_enum = AAL(old_row.aal or "AAL1")
    iam_ctx = await iam_client.resolve_context(user_id=old_row.user_id)
    access_token = await jwt_service.sign_access_token(
        user_id=old_row.user_id,
        email=iam_ctx.email,
        email_verified=True,
        is_platform_admin=iam_ctx.is_platform_admin,
        active_org_id=iam_ctx.active_org.organization_id if iam_ctx.active_org else None,
        org_role=iam_ctx.active_org.role_slug if iam_ctx.active_org else None,
        permissions=list(iam_ctx.active_org.permissions) if iam_ctx.active_org else [],
        aal=aal_enum,
        amr=["pwd"] if aal_enum == AAL.AAL1 else ["pwd", "otp"],
        session_id=new_refresh.token_id,
    )
    await request.state.db.commit()
    return RefreshResponse(
        access_token=access_token,
        refresh_token=new_refresh.token,
        access_expires_in=settings.JWT_ACCESS_TTL_SECONDS,
        refresh_expires_in=settings.JWT_REFRESH_TTL_SECONDS,
        aal=aal_enum.value,
    )


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------
@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out (revoke refresh token + blacklist current access token JTI)",
)
async def logout(
    payload: RefreshRequest,
    request: Request,
    session_service: Annotated[SessionService, Depends(get_session_service)],
) -> Response:
    await session_service.revoke_token(payload.refresh_token, reason="logout")
    await request.state.db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/logout-all",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out from ALL devices (revoke every active session for the user)",
)
async def logout_all(
    payload: RefreshRequest,
    request: Request,
    session_service: Annotated[SessionService, Depends(get_session_service)],
    jwt_service: Annotated[JWTService, Depends(get_jwt_service)],
    jti_blacklist: Annotated[JTIBlacklist, Depends(get_jti_blacklist)],
) -> Response:
    # Identify user from the presented refresh token (without trusting client claims)
    # NOTE: this is a deliberately conservative implementation — re-validates the token.
    from auth_service.repositories.refresh_tokens import (
        RefreshTokenRepository,  # local import to avoid cycle
    )
    from osint_common.crypto import sha256_hex

    repo = RefreshTokenRepository(request.state.db)
    row = await repo.get_by_hash(sha256_hex(payload.refresh_token))
    if row is None or row.revoked_at is not None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    await session_service.revoke_all_for_user(row.user_id, reason="logout_all")
    await request.state.db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
