"""SMTP email sender for iam-service (aiosmtplib + Jinja2 per-locale templates)."""

from iam_service.email.sender import EmailSender

__all__ = ["EmailSender"]
