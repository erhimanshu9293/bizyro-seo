"""Keyword & Market Intelligence API endpoints (intelligence & recommendations only)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.models.client import Website
from app.models.seo_data import Competitor, Keyword
from app.seo_engine.keywords import (
    analyze_competitor_keyword_gaps,
    classify_search_intent,
    cluster_keywords,
    detect_keyword_cannibalization,
    expand_seed_keywords,
    score_keyword_opportunity,
)

router = APIRouter()


class ProviderKeywordMetric(BaseModel):
    term: str
    search_volume: Optional[int] = None
    difficulty: Optional[float] = None
    data_source: str = "external_provider"


class DiscoverKeywordsRequest(BaseModel):
    seeds: list[str]
    locations: list[str] = Field(default_factory=list)
    provider_metrics: list[ProviderKeywordMetric] = Field(default_factory=list)
    persist: bool = True


class MapKeywordRequest(BaseModel):
    term: str
    target_url: str


class CompetitorGapRequest(BaseModel):
    competitor_keywords: dict[str, list[str]]
    competitor_type: str = "organic"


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


@router.post("/websites/{website_id}/discover", status_code=status.HTTP_201_CREATED)
def discover_website_keywords(
    website_id: int,
    payload: DiscoverKeywordsRequest,
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Discover, classify, cluster, and score keywords without fabricating volume/difficulty."""
    website = _get_authorized_website(db, tenant, website_id)
    discovered = expand_seed_keywords(payload.seeds, locations=payload.locations)

    provider_map = {
        " ".join(m.term.lower().split()): m for m in payload.provider_metrics
    }

    existing_terms = {
        k.term.lower(): k
        for k in db.execute(
            select(Keyword).where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
        ).scalars().all()
    }

    enriched: list[dict] = []
    for item in discovered:
        prov = provider_map.get(item["term"])
        vol = prov.search_volume if prov else None
        diff = prov.difficulty if prov else None
        source = prov.data_source if prov else item["data_source"]

        existing = existing_terms.get(item["term"])
        has_target = bool(existing and existing.target_url)
        scoring = score_keyword_opportunity(
            intent=item["intent"],
            has_target_page=has_target,
            search_volume=vol,
            difficulty=diff,
        )

        record_dict = {
            "term": item["term"],
            "intent": item["intent"],
            "search_volume": vol,
            "difficulty": diff,
            "data_source": source,
            "metrics_verified": scoring["metrics_verified"],
            "opportunity_score": scoring["opportunity_score"],
            "target_url": existing.target_url if existing else None,
        }
        enriched.append(record_dict)

        if payload.persist and existing is None:
            db.add(
                Keyword(
                    client_id=website.client_id,
                    website_id=website.id,
                    term=item["term"],
                    intent=item["intent"],
                    search_volume=vol,
                    difficulty=diff,
                )
            )

    if payload.persist:
        db.commit()

    clusters = cluster_keywords(enriched)
    return {
        "website_id": website.id,
        "keywords_count": len(enriched),
        "keywords": enriched,
        "clusters": clusters,
    }


@router.post("/websites/{website_id}/map")
def map_keyword_to_page(
    website_id: int,
    payload: MapKeywordRequest,
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Map a keyword to a target URL and check for cannibalization."""
    website = _get_authorized_website(db, tenant, website_id)
    norm_term = " ".join(payload.term.lower().split())

    kw = Keyword(
        client_id=website.client_id,
        website_id=website.id,
        term=norm_term,
        intent=classify_search_intent(norm_term),
        target_url=payload.target_url.strip(),
    )
    db.add(kw)
    db.commit()

    all_kws = db.execute(
        select(Keyword).where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
    ).scalars().all()
    cannibalization = detect_keyword_cannibalization(
        [{"term": k.term, "target_url": k.target_url} for k in all_kws]
    )
    return {
        "mapped": {"id": kw.id, "term": kw.term, "target_url": kw.target_url},
        "cannibalization_warnings": cannibalization,
    }


@router.get("/websites/{website_id}")
def list_website_keywords(
    website_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """List tracked keywords and topic clusters for a website."""
    website = _get_authorized_website(db, tenant, website_id)
    rows = db.execute(
        select(Keyword)
        .where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
        .order_by(Keyword.id)
    ).scalars().all()
    items = [
        {
            "id": r.id,
            "term": r.term,
            "intent": r.intent,
            "search_volume": r.search_volume,
            "difficulty": r.difficulty,
            "target_url": r.target_url,
        }
        for r in rows
    ]
    return {
        "website_id": website.id,
        "keywords": items,
        "clusters": cluster_keywords(items),
        "cannibalization_warnings": detect_keyword_cannibalization(items),
    }


@router.post("/websites/{website_id}/competitors/gaps")
def analyze_website_competitor_gaps(
    website_id: int,
    payload: CompetitorGapRequest,
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Persist competitor domains and return prioritized keyword & content gap opportunities."""
    website = _get_authorized_website(db, tenant, website_id)

    existing_comp_domains = {
        c.domain.lower()
        for c in db.execute(
            select(Competitor).where(Competitor.website_id == website.id, Competitor.client_id == website.client_id)
        ).scalars().all()
    }
    for domain in payload.competitor_keywords:
        clean_dom = domain.lower().strip()
        if clean_dom and clean_dom not in existing_comp_domains:
            db.add(
                Competitor(
                    client_id=website.client_id,
                    website_id=website.id,
                    domain=clean_dom,
                    competitor_type=payload.competitor_type,
                )
            )
    db.commit()

    client_terms = {
        k.term.lower()
        for k in db.execute(
            select(Keyword).where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
        ).scalars().all()
    }
    gaps = analyze_competitor_keyword_gaps(
        client_terms=client_terms,
        competitor_terms_by_domain=payload.competitor_keywords,
    )
    return {
        "website_id": website.id,
        "gaps_count": len(gaps),
        "gaps": gaps,
    }
