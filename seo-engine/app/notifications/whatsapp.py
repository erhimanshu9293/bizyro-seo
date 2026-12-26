"""Msggo WhatsApp API notification sender."""

from __future__ import annotations

import httpx

from app.core.config import settings


def send_msggo_whatsapp(*, to_number: str, message: str) -> str:
    """Send WhatsApp message via Msggo API; returns 'sent' or 'skipped_unconfigured'."""
    if not settings.MSGGO_API_URL or not settings.MSGGO_API_KEY or not to_number:
        return "skipped_unconfigured"

    with httpx.Client(timeout=15.0) as http:
        resp = http.post(
            settings.MSGGO_API_URL,
            headers={"Authorization": f"Bearer {settings.MSGGO_API_KEY}"},
            json={"to": to_number, "message": message},
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"Msggo WhatsApp API error ({resp.status_code})")
    return "sent"
