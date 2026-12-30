"""Background Celery tasks for 6:30 PM IST owner & client report generation and delivery."""

from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.agency import Agency
from app.models.client import Client
from app.models.operations import Report
from app.notifications.dispatcher import dispatch_report_notifications
from app.reporting.aggregator import (
    aggregate_client_daily_report,
    aggregate_owner_daily_report,
)
from app.reporting.generator import (
    render_daily_summary_html,
    render_daily_summary_text,
)
from app.scheduler.celery_app import celery_app
from app.scheduler.orchestration import get_ist_today


def generate_and_dispatch_630pm_reports(db: Session, *, run_date: Optional[date] = None) -> dict:
    """6:30 PM IST: generate and send consolidated owner report and isolated client reports."""
    target_date = run_date or get_ist_today()
    agencies = db.execute(select(Agency).where(Agency.is_active.is_(True))).scalars().all()

    owner_reports_count = 0
    client_reports_count = 0

    for agency in agencies:
        owner_report = aggregate_owner_daily_report(db, agency_id=agency.id, run_date=target_date)
        db.add(
            Report(
                agency_id=agency.id,
                client_id=None,
                report_type="owner_daily",
                report_date=target_date,
                payload_json=owner_report,
            )
        )
        db.commit()

        dispatch_report_notifications(
            db,
            agency_id=agency.id,
            client_id=None,
            recipient_email=agency.owner_email,
            recipient_whatsapp=None,
            subject=f"Bizyro AI 6:30 PM IST Owner Report ({target_date.isoformat()})",
            text_body=render_daily_summary_text(owner_report),
            html_body=render_daily_summary_html(owner_report),
        )
        owner_reports_count += 1

        clients = db.execute(
            select(Client).where(
                Client.agency_id == agency.id,
                Client.is_active.is_(True),
                Client.deleted_at.is_(None),
            )
        ).scalars().all()

        for client in clients:
            c_report = aggregate_client_daily_report(db, client_id=client.id, run_date=target_date)
            db.add(
                Report(
                    agency_id=agency.id,
                    client_id=client.id,
                    report_type="client_daily",
                    report_date=target_date,
                    payload_json=c_report,
                )
            )
            db.commit()

            dispatch_report_notifications(
                db,
                agency_id=agency.id,
                client_id=client.id,
                recipient_email=client.email,
                recipient_whatsapp=None,
                subject=f"Your Daily SEO Report – {client.name} ({target_date.isoformat()})",
                text_body=render_daily_summary_text(c_report),
                html_body=render_daily_summary_html(c_report),
            )
            client_reports_count += 1

    return {
        "run_date": target_date.isoformat(),
        "owner_reports": owner_reports_count,
        "client_reports": client_reports_count,
    }


@celery_app.task(name="app.scheduler.tasks.report_tasks.send_daily_reports")
def send_daily_reports() -> dict:
    """6:30 PM IST Celery Beat task: generate & dispatch consolidated owner and client reports."""
    with SessionLocal() as db:
        return generate_and_dispatch_630pm_reports(db)
