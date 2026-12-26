"""SEO reporting endpoints (Morning Plan, Owner Consolidated, and Client Daily)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.models.client import Website
from app.models.operations import Report
from app.reporting.aggregator import aggregate_client_daily_report
from app.scheduler.orchestration import get_ist_today

router = APIRouter()


class GenerateReportRequest(BaseModel):
    """Payload for generating an individual client website report."""

    client_id: int
    website_id: int
    run_date: str


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: GenerateReportRequest,
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Generate and persist a real client daily SEO report for the given run date."""
    client = get_authorized_client(db, tenant, payload.client_id)
    website = db.execute(
        select(Website).where(
            Website.id == payload.website_id,
            Website.client_id == client.id,
            Website.agency_id == tenant.agency_id,
            Website.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if website is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")

    try:
        target_date = date.fromisoformat(payload.run_date)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid run_date format; expected YYYY-MM-DD",
        )

    report_payload = aggregate_client_daily_report(
        db, client_id=client.id, run_date=target_date
    )
    record = Report(
        agency_id=tenant.agency_id,
        client_id=client.id,
        report_type="client_daily",
        report_date=target_date,
        payload_json=report_payload,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {
        "status": "generated",
        "reportId": record.id,
        "clientId": client.id,
        "websiteId": website.id,
        "runDate": target_date.isoformat(),
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "report": report_payload,
    }


@router.get("/agencies/daily")
def get_agency_daily_reports(
    run_date: Optional[date] = Query(default=None),
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Return Morning Work Plan and 6:00 PM IST Owner Consolidated reports for the agency."""
    target = run_date or get_ist_today()
    rows = db.execute(
        select(Report).where(
            Report.agency_id == tenant.agency_id,
            Report.client_id.is_(None),
            Report.report_date == target,
        )
    ).scalars().all()
    return {
        "run_date": target.isoformat(),
        "reports": [
            {"id": r.id, "report_type": r.report_type, "payload": r.payload_json}
            for r in rows
        ],
    }


@router.get("/clients/{client_id}/daily")
def get_client_daily_reports(
    client_id: int,
    run_date: Optional[date] = Query(default=None),
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Return a client's isolated 6:00 PM IST daily report."""
    get_authorized_client(db, tenant, client_id)
    target = run_date or get_ist_today()
    rows = db.execute(
        select(Report).where(
            Report.agency_id == tenant.agency_id,
            Report.client_id == client_id,
            Report.report_date == target,
        )
    ).scalars().all()
    return {
        "client_id": client_id,
        "run_date": target.isoformat(),
        "reports": [
            {"id": r.id, "report_type": r.report_type, "payload": r.payload_json}
            for r in rows
        ],
    }
