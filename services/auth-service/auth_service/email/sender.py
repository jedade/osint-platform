"""Email sending via aiosmtplib + Jinja2 (no fastapi-mail).

We use aiosmtplib directly because fastapi-mail is poorly maintained and
ships broken under Pydantic v2 (unimported `SecretStr` in its ConnectionConfig).

In dev: MailHog captures messages at http://localhost:8025 (no auth, no TLS).
In prod: configure SMTP_USERNAME/PASSWORD/SMTP_TLS through env.
"""

from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import aiosmtplib
import structlog
from jinja2 import Environment, FileSystemLoader, select_autoescape

from auth_service.config import Settings

logger = structlog.get_logger(__name__)
TEMPLATE_DIR = Path(__file__).parent / "templates"


@dataclass(slots=True)
class EmailSender:
    settings: Settings
    jinja: Environment

    @classmethod
    def create(cls, settings: Settings) -> EmailSender:
        env = Environment(
            loader=FileSystemLoader(str(TEMPLATE_DIR)),
            autoescape=select_autoescape(["html", "txt"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        return cls(settings=settings, jinja=env)

    async def _send(self, *, to: str, subject: str, html: str) -> None:
        msg = EmailMessage()
        msg["From"] = f"{self.settings.SMTP_FROM_NAME} <{self.settings.SMTP_FROM_EMAIL}>"
        msg["To"] = to
        msg["Subject"] = subject
        # Plain-text fallback first (RFC), HTML alternative second.
        msg.set_content("This message requires an HTML-capable client.")
        msg.add_alternative(html, subtype="html")

        try:
            await aiosmtplib.send(
                msg,
                hostname=self.settings.SMTP_HOST,
                port=self.settings.SMTP_PORT,
                username=self.settings.SMTP_USERNAME or None,
                password=self.settings.SMTP_PASSWORD or None,
                start_tls=self.settings.SMTP_TLS,
                validate_certs=self.settings.SMTP_TLS,
                timeout=10,
            )
        except Exception as e:  # noqa: BLE001 — email failures must NOT break the request
            # Log the failure (subject only, never the body). The underlying
            # action is already persisted; retries can be triggered separately.
            logger.error("email_send_failed", subject=subject, to=_mask(to), error=str(e))

    async def send_template(
        self,
        *,
        template_name: str,
        to: str,
        subject: str,
        context: dict[str, Any],
    ) -> None:
        template = self.jinja.get_template(f"{template_name}.html")
        html = template.render(
            **context,
            subject=subject,
            public_api_url=self.settings.PUBLIC_API_URL,
            public_url=self.settings.PUBLIC_API_URL,
        )
        await self._send(to=to, subject=subject, html=html)

    async def send_verification(
        self,
        *,
        to: str,
        token: str,
        full_name: str | None = None,
        lang: str = "fr",
    ) -> None:
        # IMPORTANT: link points to the SPA (NOT directly to the API). The SPA
        # has a /verify-email route that calls POST /api/v1/auth/verify-email
        # on mount. Linking to the API directly would (a) render raw JSON in
        # the user's browser, (b) be auto-consumed by email-client link
        # prefetchers (Gmail, Outlook) before the human ever clicks.
        link = f"{self.settings.PUBLIC_API_URL}/verify-email?token={token}"
        subject = "Verify your OSINTIA email" if lang == "en" else "Activez votre compte OSINTIA"
        await self.send_template(
            template_name="verify_email",
            to=to,
            subject=subject,
            context={"link": link, "full_name": full_name or "", "lang": lang},
        )

    async def send_welcome(
        self,
        *,
        to: str,
        full_name: str | None = None,
        lang: str = "fr",
    ) -> None:
        login_url = f"{self.settings.PUBLIC_API_URL}/login"
        subject = (
            "Welcome to OSINTIA — your account is active"
            if lang == "en"
            else "Bienvenue dans OSINTIA — votre compte est activé"
        )
        await self.send_template(
            template_name="welcome",
            to=to,
            subject=subject,
            context={"login_url": login_url, "full_name": full_name or "", "lang": lang},
        )

    async def send_mfa_code(
        self,
        *,
        to: str,
        code: str,
        ip: str | None,
        user_agent: str | None,
        lang: str = "fr",
    ) -> None:
        subject = "Your OSINTIA verification code" if lang == "en" else "Votre code OSINTIA"
        await self.send_template(
            template_name="mfa_code",
            to=to,
            subject=subject,
            context={
                "code": code,
                "ip": ip or "unknown",
                "user_agent": user_agent or "unknown",
                "lang": lang,
            },
        )

    async def send_password_reset(
        self,
        *,
        to: str,
        token: str,
        full_name: str | None = None,
        lang: str = "fr",
    ) -> None:
        link = f"{self.settings.PUBLIC_API_URL}/reset-password?token={token}"
        subject = "Reset your OSINTIA password" if lang == "en" else "Réinitialiser votre mot de passe OSINTIA"
        await self.send_template(
            template_name="password_reset",
            to=to,
            subject=subject,
            context={"link": link, "full_name": full_name or "", "lang": lang},
        )


def _mask(email: str) -> str:
    """Tiny PII-scrub for log lines — full email shouldn't appear in stdout."""
    if "@" not in email:
        return "[INVALID]"
    local, domain = email.rsplit("@", 1)
    return f"{local[:2]}***@{domain}"
