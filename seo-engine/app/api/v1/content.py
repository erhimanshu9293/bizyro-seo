"""Content Intelligence Engine API: Research -> Strategy -> Brief -> Draft -> Review -> Approval."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.crawler.spider import validate_safe_url
from app.models.client import Website
from app.models.governance import ApprovalRequest
from app.models.seo_data import ContentItem, Keyword
from app.seo_engine.content import (
    analyze_competitor_content_structure,
    build_editorial_calendar,
    detect_stale_content_for_refresh,
    discover_content_opportunities,
    draft_content_from_brief,
    generate_content_brief,
    recommend_internal_links,
    run_content_quality_and_factual_checks,
)

router = APIRouter()


def _get_authorized_website(db: Session, tenant: TenantContext, website_id: int) -> Website:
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
    return website


class CalendarRequest(BaseModel):
    start_date: Optional[date] = None
    cadence_days: int = 3


class BriefRequest(BaseModel):
    topic: str
    primary_keyword: str
    content_type: str = "article"  # article | service_page | landing_page
    intent: str = "informational"
    secondary_keywords: list[str] = Field(default_factory=list)


class DraftRequest(BaseModel):
    brief: dict[str, Any]
    target_url: Optional[str] = None


class CompetitorStructureRequest(BaseModel):
    url: str
    html: Optional[str] = None


@router.get("/websites/{website_id}/opportunities")
def get_content_opportunities(
    website_id: int,
    tenant: TenantContext = Depends(require_permission("content:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Discover content opportunities from Milestone 6 keyword clusters."""
    website = _get_authorized_website(db, tenant, website_id)
    rows = db.execute(
        select(Keyword).where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
    ).scalars().all()
    items = [
        {"term": r.term, "intent": r.intent, "target_url": r.target_url}
        for r in rows
    ]
    opportunities = discover_content_opportunities(items)
    return {"website_id": website.id, "opportunities": opportunities}


@router.post("/websites/{website_id}/calendar")
def create_editorial_calendar(
    website_id: int,
    payload: CalendarRequest = CalendarRequest(),
    tenant: TenantContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Generate an editorial calendar from unmapped keyword clusters."""
    website = _get_authorized_website(db, tenant, website_id)
    rows = db.execute(
        select(Keyword).where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
    ).scalars().all()
    opportunities = discover_content_opportunities(
        [{"term": r.term, "intent": r.intent, "target_url": r.target_url} for r in rows]
    )
    calendar = build_editorial_calendar(
        opportunities,
        start_date=payload.start_date,
        cadence_days=max(1, payload.cadence_days),
    )
    return {"website_id": website.id, "calendar": calendar}


@router.post("/websites/{website_id}/brief")
def create_content_brief(
    website_id: int,
    payload: BriefRequest,
    tenant: TenantContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Generate an SEO + AEO content brief with internal link suggestions."""
    website = _get_authorized_website(db, tenant, website_id)
    mapped_rows = db.execute(
        select(Keyword).where(
            Keyword.website_id == website.id,
            Keyword.client_id == website.client_id,
            Keyword.target_url.is_not(None),
        )
    ).scalars().all()
    link_targets = [
        {"anchor": r.term, "url": r.target_url}
        for r in mapped_rows[:5]
        if r.target_url
    ]
    return generate_content_brief(
        topic=payload.topic,
        primary_keyword=payload.primary_keyword,
        content_type=payload.content_type,
        intent=payload.intent,
        secondary_keywords=payload.secondary_keywords,
        internal_link_targets=link_targets,
    )


@router.post("/websites/{website_id}/draft", status_code=status.HTTP_201_CREATED)
def create_content_draft(
    website_id: int,
    payload: DraftRequest,
    tenant: TenantContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Draft content from a brief and persist it with status='draft'."""
    website = _get_authorized_website(db, tenant, website_id)
    drafted = draft_content_from_brief(payload.brief)
    item = ContentItem(
        client_id=website.client_id,
        website_id=website.id,
        content_type=drafted["content_type"],
        title=drafted["title"],
        target_url=payload.target_url,
        status="draft",
        body=drafted["body"],
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "content_id": item.id,
        "title": item.title,
        "content_type": item.content_type,
        "status": item.status,
        "body": item.body,
    }


@router.post("/websites/{website_id}/analyze-competitor")
def analyze_competitor_structure(
    website_id: int,
    payload: CompetitorStructureRequest,
    tenant: TenantContext = Depends(require_permission("content:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Analyze competitor page structure (headings, word count, FAQs, schema)."""
    _get_authorized_website(db, tenant, website_id)
    validate_safe_url(payload.url)
    html = payload.html
    if html is None:
        with httpx.Client(timeout=10.0, follow_redirects=False) as http:
            resp = http.get(payload.url)
        if resp.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to fetch competitor page")
        html = resp.text
    return analyze_competitor_content_structure(html, payload.url)


@router.post("/{content_id}/review")
def review_content_draft(
    content_id: int,
    tenant: TenantContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Run quality, originality, factual, and internal linking checks on a draft."""
    item = db.get(ContentItem, content_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")
    get_authorized_client(db, tenant, item.client_id)

    other_bodies = [
        r.body
        for r in db.execute(
            select(ContentItem).where(
                ContentItem.website_id == item.website_id,
                ContentItem.id != item.id,
                ContentItem.body.is_not(None),
            )
        ).scalars().all()
        if r.body
    ]
    mapped_kws = db.execute(
        select(Keyword).where(
            Keyword.website_id == item.website_id,
            Keyword.target_url.is_not(None),
        )
    ).scalars().all()

    quality = run_content_quality_and_factual_checks(
        title=item.title,
        body=item.body or "",
        existing_bodies=other_bodies,
    )
    internal_links = recommend_internal_links(
        body_text=item.body or "",
        existing_mappings=[{"term": k.term, "target_url": k.target_url} for k in mapped_kws],
        current_url=item.target_url,
    )

    if quality["passed"]:
        item.status = "in_review"
        db.commit()

    return {
        "content_id": item.id,
        "status": item.status,
        "quality_check": quality,
        "internal_link_recommendations": internal_links,
    }


@router.post("/{content_id}/submit-approval", status_code=status.HTTP_201_CREATED)
def submit_content_for_approval(
    content_id: int,
    tenant: TenantContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Create a pending human approval request before publishing content."""
    item = db.get(ContentItem, content_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Content item not found")
    get_authorized_client(db, tenant, item.client_id)

    approval = ApprovalRequest(
        client_id=item.client_id,
        website_id=item.website_id,
        action_type="publish_content",
        target_url=item.target_url or f"content:{item.id}",
        proposed_payload={"content_id": item.id, "title": item.title, "content_type": item.content_type},
        status="pending",
    )
    db.add(approval)
    item.status = "pending_approval"
    db.commit()
    db.refresh(approval)
    return {
        "content_id": item.id,
        "content_status": item.status,
        "approval_id": approval.id,
        "approval_status": approval.status,
    }


@router.get("/websites/{website_id}/freshness")
def get_content_freshness_recommendations(
    website_id: int,
    stale_days: int = 90,
    tenant: TenantContext = Depends(require_permission("content:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Identify stale or thin content items needing updates."""
    website = _get_authorized_website(db, tenant, website_id)
    rows = db.execute(
        select(ContentItem).where(ContentItem.website_id == website.id, ContentItem.client_id == website.client_id)
    ).scalars().all()
    recs = detect_stale_content_for_refresh(
        [{"id": r.id, "title": r.title, "body": r.body, "created_at": r.created_at} for r in rows],
        stale_days=stale_days,
    )
    return {"website_id": website.id, "refresh_recommendations": recs}
