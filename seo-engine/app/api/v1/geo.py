"""Generative Engine Optimization (GEO) API endpoints."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.geo_engine.engine import (
    TARGET_AI_PLATFORMS,
    evaluate_geo_visibility,
    identify_citation_opportunities,
    inspect_ai_crawler_accessibility,
)
from app.models.client import Client, Website
from app.models.seo_data import Competitor, GeoMetric, Keyword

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


class ObservationInput(BaseModel):
    platform: str
    query: str
    response_text: str = ""
    cited_urls: list[str] = Field(default_factory=list)


class GeoAnalyzeRequest(BaseModel):
    brand_name: Optional[str] = None
    robots_txt: str = ""
    query_set: list[str] = Field(default_factory=list)
    platforms: list[str] = Field(default_factory=lambda: list(TARGET_AI_PLATFORMS))
    recorded_observations: list[ObservationInput] = Field(default_factory=list)


@router.post("/websites/{website_id}/analyze", status_code=status.HTTP_201_CREATED)
def analyze_website_geo(
    website_id: int,
    payload: GeoAnalyzeRequest = GeoAnalyzeRequest(),
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Evaluate AI crawler access, repeatable query-set visibility, and citation opportunities."""
    website = _get_authorized_website(db, tenant, website_id)
    client = db.get(Client, website.client_id)
    brand_name = payload.brand_name or (client.name if client else website.domain)

    query_set = payload.query_set or [
        k.term
        for k in db.execute(
            select(Keyword).where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
        ).scalars().all()
    ]
    competitors = [
        c.domain
        for c in db.execute(
            select(Competitor).where(Competitor.website_id == website.id, Competitor.client_id == website.client_id)
        ).scalars().all()
    ]

    obs_dicts = [o.model_dump() for o in payload.recorded_observations]
    crawler_access = inspect_ai_crawler_accessibility(payload.robots_txt)

    today = date.today()
    platform_results: list[dict[str, Any]] = []
    for plat in payload.platforms:
        res = evaluate_geo_visibility(
            brand_name=brand_name,
            domain=website.domain,
            platform=plat,
            query_set=query_set,
            recorded_observations=obs_dicts,
            measurement_date=today,
        )
        platform_results.append(res)

        db.add(
            GeoMetric(
                client_id=website.client_id,
                website_id=website.id,
                metric_date=today,
                platform=res["platform"],
                visibility_score=res["visibility_score"],
                citations_count=res["citations_count"],
                methodology=res["methodology"],
            )
        )

    db.commit()

    citation_opps = identify_citation_opportunities(
        domain=website.domain,
        competitor_domains=competitors,
        recorded_observations=obs_dicts,
    )

    return {
        "website_id": website.id,
        "brand_name": brand_name,
        "measurement_date": today.isoformat(),
        "crawler_accessibility": crawler_access,
        "platform_visibility": platform_results,
        "citation_opportunities": citation_opps,
    }


@router.get("/websites/{website_id}/metrics")
def list_geo_metrics(
    website_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """List persisted GEO visibility metrics for a website."""
    website = _get_authorized_website(db, tenant, website_id)
    rows = db.execute(
        select(GeoMetric)
        .where(GeoMetric.website_id == website.id, GeoMetric.client_id == website.client_id)
        .order_by(GeoMetric.id.desc())
    ).scalars().all()
    return {
        "website_id": website.id,
        "metrics": [
            {
                "id": r.id,
                "metric_date": r.metric_date.isoformat(),
                "platform": r.platform,
                "visibility_score": r.visibility_score,
                "citations_count": r.citations_count,
                "methodology": r.methodology,
            }
            for r in rows
        ],
    }
