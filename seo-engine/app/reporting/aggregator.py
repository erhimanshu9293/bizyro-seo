"""Aggregates real daily SEO/AEO/GEO work per client and consolidated for the agency owner."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.client import Client, Website
from app.models.operations import WorkflowTask
from app.models.workflow import WorkflowRun


def _normalize_reported_status(raw_status: str) -> str:
    """Never report unfinished tasks (queued/running) as completed."""
    if raw_status in ("queued", "running", "pending"):
        return "pending"
    if raw_status == "failed":
        return "failed"
    if raw_status == "completed":
        return "completed"
    return "pending"


def aggregate_morning_work_plan(db: Session, *, agency_id: int, run_date: date) -> dict[str, Any]:
    """Build the 10:00 AM IST work plan report showing which clients/websites will be worked on."""
    rows = db.execute(
        select(Website, Client)
        .join(Client, Website.client_id == Client.id)
        .where(
            Client.agency_id == agency_id,
            Client.is_active.is_(True),
            Client.deleted_at.is_(None),
            Website.is_active.is_(True),
            Website.deleted_at.is_(None),
        )
        .order_by(Client.id, Website.id)
    ).all()

    items = [
        {
            "client_id": client.id,
            "client_name": client.name,
            "website_id": site.id,
            "domain": site.domain,
            "planned_engines": ["SEO", "AEO", "GEO", "Local SEO"],
        }
        for site, client in rows
    ]
    return {
        "report_type": "morning_plan",
        "agency_id": agency_id,
        "run_date": run_date.isoformat(),
        "total_websites": len(items),
        "work_plan": items,
    }


def aggregate_client_daily_report(
    db: Session, *, client_id: int, run_date: date
) -> dict[str, Any]:
    """Build an individual client's 6:00 PM IST daily report (strictly scoped to client_id)."""
    client = db.get(Client, client_id)
    websites = db.execute(
        select(Website).where(
            Website.client_id == client_id,
            Website.is_active.is_(True),
            Website.deleted_at.is_(None),
        )
    ).scalars().all()

    runs = db.execute(
        select(WorkflowRun).where(
            WorkflowRun.client_id == client_id,
            WorkflowRun.run_date == run_date,
        )
    ).scalars().all()
    run_by_site = {r.website_id: r for r in runs}

    site_reports: list[dict[str, Any]] = []
    completed = pending = failed = 0

    for site in websites:
        run = run_by_site.get(site.id)
        status = _normalize_reported_status(run.status) if run else "pending"
        if status == "completed":
            completed += 1
        elif status == "failed":
            failed += 1
        else:
            pending += 1

        tasks_summary: list[dict[str, Any]] = []
        if run:
            tasks = db.execute(
                select(WorkflowTask).where(WorkflowTask.workflow_run_id == run.id)
            ).scalars().all()
            tasks_summary = [
                {"agent_name": t.agent_name, "status": t.status, "error": t.error_message}
                for t in tasks
            ]

        site_reports.append({
            "website_id": site.id,
            "domain": site.domain,
            "status": status,
            "last_error": run.last_error if run else None,
            "tasks": tasks_summary,
        })

    return {
        "report_type": "client_daily",
        "client_id": client_id,
        "client_name": client.name if client else f"Client {client_id}",
        "client_email": client.email if client else None,
        "run_date": run_date.isoformat(),
        "summary": {
            "total_websites": len(site_reports),
            "completed": completed,
            "pending": pending,
            "failed": failed,
        },
        "websites": site_reports,
    }


def aggregate_owner_daily_report(
    db: Session, *, agency_id: int, run_date: date
) -> dict[str, Any]:
    """Build the consolidated 6:00 PM IST agency owner report across all active clients."""
    clients = db.execute(
        select(Client)
        .where(
            Client.agency_id == agency_id,
            Client.is_active.is_(True),
            Client.deleted_at.is_(None),
        )
        .order_by(Client.id)
    ).scalars().all()

    client_reports = [
        aggregate_client_daily_report(db, client_id=c.id, run_date=run_date) for c in clients
    ]
    return {
        "report_type": "owner_daily",
        "agency_id": agency_id,
        "run_date": run_date.isoformat(),
        "totals": {
            "clients": len(client_reports),
            "websites": sum(r["summary"]["total_websites"] for r in client_reports),
            "completed": sum(r["summary"]["completed"] for r in client_reports),
            "pending": sum(r["summary"]["pending"] for r in client_reports),
            "failed": sum(r["summary"]["failed"] for r in client_reports),
        },
        "clients": client_reports,
    }
