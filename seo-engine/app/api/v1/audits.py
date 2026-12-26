"""Technical SEO website audit endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.crawler.audit_runner import run_technical_site_audit
from app.models.client import Website
from app.models.seo_data import AuditResult

router = APIRouter()


class RunAuditRequest(BaseModel):
    url: Optional[str] = None
    max_pages: int = 10
    use_js_rendering: bool = False


@router.post("/websites/{website_id}/run", status_code=status.HTTP_201_CREATED)
def run_website_audit(
    website_id: int,
    payload: RunAuditRequest = RunAuditRequest(),
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Run an SSRF-safe technical SEO crawl & inspection and persist AuditResult."""
    website = db.execute(
        select(Website).where(
            Website.id == website_id,
            Website.agency_id == tenant.agency_id,
            Website.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if website is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")

    get_authorized_client(db, tenant, website.client_id)
    target_url = payload.url or f"https://{website.domain}"
    audit = run_technical_site_audit(
        target_url,
        max_pages=min(max(payload.max_pages, 1), 25),
        use_js_rendering=payload.use_js_rendering,
    )

    record = AuditResult(
        client_id=website.client_id,
        website_id=website.id,
        overall_score=audit["score"],
        issues_count=len(audit["issues"]),
        findings_json=audit,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"audit_id": record.id, **audit}


@router.get("/websites/{website_id}/latest")
def get_latest_website_audit(
    website_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Return the most recent persisted audit report for a website."""
    website = db.execute(
        select(Website).where(
            Website.id == website_id,
            Website.agency_id == tenant.agency_id,
            Website.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if website is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")

    get_authorized_client(db, tenant, website.client_id)
    latest = db.execute(
        select(AuditResult)
        .where(AuditResult.website_id == website.id, AuditResult.client_id == website.client_id)
        .order_by(AuditResult.id.desc())
    ).scalar_one_or_none()
    if latest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No audits found")

    return {
        "audit_id": latest.id,
        "website_id": latest.website_id,
        "overall_score": latest.overall_score,
        "issues_count": latest.issues_count,
        "findings": latest.findings_json,
        "created_at": latest.created_at.isoformat(),
    }
