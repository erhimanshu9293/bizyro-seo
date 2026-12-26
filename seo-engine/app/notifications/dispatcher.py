"""Notification dispatcher with persistent delivery tracking in MySQL."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.operations import Notification
from app.notifications.email import send_email_notification
from app.notifications.whatsapp import send_msggo_whatsapp


def dispatch_report_notifications(
    db: Session,
    *,
    agency_id: int,
    client_id: Optional[int],
    recipient_email: Optional[str],
    recipient_whatsapp: Optional[str],
    subject: str,
    text_body: str,
    html_body: str,
    metadata: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Deliver report via Email and Msggo WhatsApp and record Notification rows."""
    results: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    if recipient_email:
        try:
            status_str = send_email_notification(
                to_email=recipient_email,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
            )
        except Exception as exc:
            status_str = "failed"
            metadata = {**(metadata or {}), "email_error": str(exc)}

        notif = Notification(
            agency_id=agency_id,
            client_id=client_id,
            channel="email",
            recipient=recipient_email,
            status=status_str,
            payload_json={"subject": subject, **(metadata or {})},
            sent_at=now if status_str == "sent" else None,
        )
        db.add(notif)
        results.append({"channel": "email", "recipient": recipient_email, "status": status_str})

    wa_target = recipient_whatsapp or (settings.OWNER_WHATSAPP_TO if client_id is None else None)
    if wa_target:
        try:
            wa_status = send_msggo_whatsapp(to_number=wa_target, message=text_body)
        except Exception as exc:
            wa_status = "failed"
            metadata = {**(metadata or {}), "whatsapp_error": str(exc)}

        wa_notif = Notification(
            agency_id=agency_id,
            client_id=client_id,
            channel="whatsapp",
            recipient=wa_target,
            status=wa_status,
            payload_json={"subject": subject, **(metadata or {})},
            sent_at=now if wa_status == "sent" else None,
        )
        db.add(wa_notif)
        results.append({"channel": "whatsapp", "recipient": wa_target, "status": wa_status})

    db.commit()
    return results
