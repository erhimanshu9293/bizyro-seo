"""Answer Engine Optimization (AEO) API endpoints."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.aeo_engine.engine import (
    compute_answer_readiness_score,
    discover_questions,
    evaluate_entity_clarity,
    generate_evidence_based_answer,
    recommend_aeo_schema,
)
from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.models.client import Client, Website
from app.models.operations import AuditSnapshot
from app.models.seo_data import AeoMetric, AuditResult, ContentItem, Keyword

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


class EvidenceSourceInput(BaseModel):
    url: str
    title: str = ""
    text: str


class AeoAnalyzeRequest(BaseModel):
    brand_name: Optional[str] = None
    evidence_sources: list[EvidenceSourceInput] = Field(default_factory=list)


class SourceMonitorRequest(BaseModel):
    source_url: str
    mention_context: str
    status: str = "verified"


@router.post("/websites/{website_id}/analyze", status_code=status.HTTP_201_CREATED)
def analyze_website_aeo(
    website_id: int,
    payload: AeoAnalyzeRequest = AeoAnalyzeRequest(),
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Run full AEO analysis with strict evidence traceability and persist AeoMetric."""
    website = _get_authorized_website(db, tenant, website_id)
    client = db.get(Client, website.client_id)
    brand_name = payload.brand_name or (client.name if client else website.domain)

    keywords = [
        k.term
        for k in db.execute(
            select(Keyword).where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
        ).scalars().all()
    ]
    content_rows = db.execute(
        select(ContentItem).where(ContentItem.website_id == website.id, ContentItem.client_id == website.client_id)
    ).scalars().all()

    sources: list[dict[str, str]] = [
        {"url": s.url, "title": s.title, "text": s.text} for s in payload.evidence_sources
    ]
    for c in content_rows:
        if c.body:
            sources.append({
                "url": c.target_url or f"https://{website.domain}/content/{c.id}",
                "title": c.title,
                "text": c.body,
            })

    content_texts = [s["text"] for s in sources]
    questions = discover_questions(keywords=keywords, content_texts=content_texts)

    answers = [
        generate_evidence_based_answer(question=q["question"], evidence_sources=sources)
        for q in questions
    ]
    answered_verified = [a for a in answers if a["evidence_status"] == "verified_from_source"]

    latest_audit = db.execute(
        select(AuditResult)
        .where(AuditResult.website_id == website.id, AuditResult.client_id == website.client_id)
        .order_by(AuditResult.id.desc())
    ).scalar_one_or_none()
    schema_types: list[str] = []
    if latest_audit and isinstance(latest_audit.findings_json, dict):
        schema_types = latest_audit.findings_json.get("signals", {}).get("schema_types", [])

    entity = evaluate_entity_clarity(
        brand_name=brand_name,
        domain=website.domain,
        page_texts=content_texts,
        schema_types=schema_types,
    )
    schemas = recommend_aeo_schema(
        brand_name=brand_name,
        site_url=f"https://{website.domain}",
        verified_qa_pairs=answered_verified,
    )
    readiness = compute_answer_readiness_score(
        total_questions=len(questions),
        answered_with_evidence=len(answered_verified),
        entity_clarity_score=entity["entity_clarity_score"],
        has_faq_schema=schemas["faq_schema"] is not None,
    )

    metric = AeoMetric(
        client_id=website.client_id,
        website_id=website.id,
        metric_date=date.today(),
        featured_snippets=None,  # Never fabricated without external SERP provider
        qa_coverage_score=readiness["answer_readiness_score"],
        methodology=readiness["score_type"],
    )
    db.add(metric)
    db.commit()
    db.refresh(metric)

    return {
        "aeo_metric_id": metric.id,
        "website_id": website.id,
        "questions": questions,
        "answers": answers,
        "entity_clarity": entity,
        "schema_recommendations": schemas,
        "answer_readiness": readiness,
    }


@router.get("/websites/{website_id}/metrics")
def list_aeo_metrics(
    website_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Return persisted AEO readiness metrics for a website."""
    website = _get_authorized_website(db, tenant, website_id)
    rows = db.execute(
        select(AeoMetric)
        .where(AeoMetric.website_id == website.id, AeoMetric.client_id == website.client_id)
        .order_by(AeoMetric.id.desc())
    ).scalars().all()
    return {
        "website_id": website.id,
        "metrics": [
            {
                "id": r.id,
                "metric_date": r.metric_date.isoformat(),
                "qa_coverage_score": r.qa_coverage_score,
                "methodology": r.methodology,
            }
            for r in rows
        ],
    }


@router.post("/websites/{website_id}/sources", status_code=status.HTTP_201_CREATED)
def record_aeo_source_mention(
    website_id: int,
    payload: SourceMonitorRequest,
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Record an eligible external reference or brand mention for AEO source monitoring."""
    website = _get_authorized_website(db, tenant, website_id)
    snap = AuditSnapshot(
        client_id=website.client_id,
        website_id=website.id,
        snapshot_type="aeo_source_monitor",
        data_json={
            "source_url": payload.source_url,
            "mention_context": payload.mention_context,
            "status": payload.status,
        },
    )
    db.add(snap)
    db.commit()
    db.refresh(snap)
    return {"id": snap.id, **snap.data_json}


@router.get("/websites/{website_id}/sources")
def list_aeo_sources(
    website_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """List tracked external references and brand mentions for a website."""
    website = _get_authorized_website(db, tenant, website_id)
    rows = db.execute(
        select(AuditSnapshot).where(
            AuditSnapshot.website_id == website.id,
            AuditSnapshot.client_id == website.client_id,
            AuditSnapshot.snapshot_type == "aeo_source_monitor",
        )
    ).scalars().all()
    return {
        "website_id": website.id,
        "sources": [{"id": r.id, **r.data_json} for r in rows],
    }
