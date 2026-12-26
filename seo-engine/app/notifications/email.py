"""SMTP transactional email notification sender."""

from __future__ import annotations

from email.message import EmailMessage
import smtplib

from app.core.config import settings


def send_email_notification(*, to_email: str, subject: str, html_body: str, text_body: str) -> str:
    """Send email via configured SMTP server; returns 'sent' or 'skipped_unconfigured'."""
    if not settings.SMTP_HOST or settings.SMTP_HOST == "smtp.example.com":
        return "skipped_unconfigured"

    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)
    return "sent"
