"""Email sending via aiosmtplib + Jinja2 (no fastapi-mail).

Templates live in `templates/<name>.<locale>.html`. Unknown locale falls back
to `fr`. We use aiosmtplib directly — fastapi-mail is broken under Pydantic v2.
"""

from __future__ import annotations

from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import aiosmtplib
import structlog
from jinja2 import Environment, FileSystemLoader, select_autoescape

from iam_service.config import Settings
from iam_service.domain.policy_versions import DEFAULT_LOCALE, normalize_locale

logger = structlog.get_logger(__name__)
TEMPLATE_DIR = Path(__file__).parent / "templates"


_SUBJECTS = {
    "policy_code": {
        "fr": "Code de signature — charte de sécurité",
        "en": "Signature code — security charter",
    },
    "policy_signed": {
        "fr": "Charte signée — confirmation",
        "en": "Charter signed — confirmation",
    },
    "invitation": {
        "fr": "Vous êtes invité·e à rejoindre {org}",
        "en": "You're invited to join {org}",
    },
    "deletion_requested": {
        "fr": "Suppression de compte demandée",
        "en": "Account deletion requested",
    },
}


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
        except Exception as e:
            logger.error("email_send_failed", subject=subject, to=_mask(to), error=str(e))

    async def send_template(
        self,
        *,
        template_name: str,
        to: str,
        locale: str,
        subject_vars: dict[str, str] | None = None,
        context: dict[str, Any],
    ) -> None:
        loc = normalize_locale(locale)
        subject_template = (
            _SUBJECTS.get(template_name, {}).get(loc) or _SUBJECTS[template_name][DEFAULT_LOCALE]
        )
        subject = subject_template.format(**(subject_vars or {}))
        tpl = self.jinja.get_template(f"{template_name}.{loc}.html")
        body = tpl.render(**context, public_api_url=self.settings.PUBLIC_API_URL, locale=loc)
        await self._send(to=to, subject=subject, html=body)

    # ---- convenience methods ----
    async def send_policy_otp(
        self, *, to: str, locale: str, code: str, org_name: str, ip: str | None
    ) -> None:
        await self.send_template(
            template_name="policy_code",
            to=to,
            locale=locale,
            context={"code": code, "org_name": org_name, "ip": ip or "—"},
        )

    async def send_policy_signed(
        self, *, to: str, locale: str, org_name: str, policy_version: str, signed_at: str
    ) -> None:
        await self.send_template(
            template_name="policy_signed",
            to=to,
            locale=locale,
            context={
                "org_name": org_name,
                "policy_version": policy_version,
                "signed_at": signed_at,
            },
        )

    async def send_invitation(
        self, *, to: str, locale: str, org_name: str, inviter_name: str, accept_url: str
    ) -> None:
        await self.send_template(
            template_name="invitation",
            to=to,
            locale=locale,
            subject_vars={"org": org_name},
            context={"org_name": org_name, "inviter_name": inviter_name, "accept_url": accept_url},
        )

    async def send_deletion_requested(
        self, *, to: str, locale: str, full_name: str, grace_until: str
    ) -> None:
        await self.send_template(
            template_name="deletion_requested",
            to=to,
            locale=locale,
            context={"full_name": full_name, "grace_until": grace_until},
        )


def _mask(email: str) -> str:
    if "@" not in email:
        return "[INVALID]"
    local, domain = email.rsplit("@", 1)
    return f"{local[:2]}***@{domain}"
