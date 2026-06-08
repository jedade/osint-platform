"""Password reset endpoints — anti-enumeration: request always returns 200."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status

from auth_service.config import Settings
from auth_service.deps import (
    SettingsDep,
    client_ip,
    get_email_sender,
    get_password_reset_service,
    get_rate_limiter,
    user_agent,
)
from auth_service.domain.password_reset_service import PasswordResetService
from auth_service.domain.rate_limiter import RateLimiter
from auth_service.dtos.password import (
    PasswordResetConfirmRequest,
    PasswordResetRequestRequest,
)
from auth_service.dtos.responses import SimpleMessage
from auth_service.email.sender import EmailSender

router = APIRouter(prefix="/auth/password", tags=["Authentication"])


@router.post(
    "/reset/request",
    response_model=SimpleMessage,
    summary="Request a password reset email",
    description="""
Sends a password reset link if the email exists and is verified.

**Always returns 200**, regardless of whether the email is registered
(anti-enumeration). Do NOT rely on this response to detect account existence.

Rate limited to 3 per hour per email.
    """,
)
async def request_reset(
    payload: PasswordResetRequestRequest,
    request: Request,
    bg: BackgroundTasks,
    settings: SettingsDep,
    service: Annotated[PasswordResetService, Depends(get_password_reset_service)],
    email_sender: Annotated[EmailSender, Depends(get_email_sender)],
    rate_limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> SimpleMessage:
    ip = client_ip(request)
    ua = user_agent(request)
    # Rate limit per email even before doing the lookup (sized to be friendly)
    await rate_limiter.check_and_increment(
        key=f"reset:email:{payload.email.lower()}",
        limit=3,
        window_seconds=3600,
    )

    token = await service.request_reset(email=payload.email, ip=ip, user_agent=ua)
    await request.state.db.commit()
    if token is not None:
        bg.add_task(email_sender.send_password_reset, to=payload.email, token=token)
    return SimpleMessage(message="If the email exists, a reset link has been sent.")


@router.post(
    "/reset/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Set a new password using a reset token",
)
async def confirm_reset(
    payload: PasswordResetConfirmRequest,
    request: Request,
    service: Annotated[PasswordResetService, Depends(get_password_reset_service)],
) -> None:
    await service.confirm_reset(
        token=payload.token,
        new_password=payload.new_password.get_secret_value(),
    )
    await request.state.db.commit()
