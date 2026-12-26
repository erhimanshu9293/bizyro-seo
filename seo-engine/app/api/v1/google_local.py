"""Google APIs (GSC, GA4, PageSpeed) and Local SEO / GBP read-only audit endpoints."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.crawler.vitals import collect_core_web_vitals
from app.integrations.google.analytics import Ga4Client
from app.integrations.google.auth import get_google_access_token
from app.integrations.google.search_console import SearchConsoleClient
from app.models.client import Client, Website
from app.models.seo_data import AuditResult, SeoMetric
from app.seo_engine.local_seo import GoogleBusinessProfileClient, run_local_seo_audit

google_router = APIRouter()
local_seo_router = APIRouter()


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


class SyncGscRequest(BaseModel):
    site_url: Optional[str] = None
    row_limit: int = 25


class SyncGa4Request(BaseModel):
    property_id: str


class PageSpeedRequest(BaseModel):
    url: Optional[str] = None
    strategy: str = "mobile"


class LocalSeoAuditRequest(BaseModel):
    business_name: Optional[str] = None
    website_url: Optional[str] = None
    gbp_location_name: Optional[str] = None
    gbp_profile: dict[str, Any] = Field(default_factory=dict)
    reviews: list[dict[str, Any]] = Field(default_factory=list)
    city_or_region: Optional[str] = None
    fetch_live_website: bool = True


@google_router.post("/websites/{website_id}/sync-gsc", status_code=status.HTTP_201_CREATED)
def sync_google_search_console(
    website_id: int,
    payload: SyncGscRequest = SyncGscRequest(),
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Sync real Search Console metrics into SeoMetric."""
    website = _get_authorized_website(db, tenant, website_id)
    token = get_google_access_token(
        db,
        agency_id=tenant.agency_id,
        client_id=website.client_id,
        provider="google_search_console",
    )
    site_url = payload.site_url or f"https://{website.domain}/"
    gsc_data = SearchConsoleClient(token).query_search_analytics(
        site_url=site_url, row_limit=payload.row_limit
    )

    metric = SeoMetric(
        client_id=website.client_id,
        website_id=website.id,
        metric_date=date.today(),
        clicks=gsc_data["clicks"],
        impressions=gsc_data["impressions"],
        avg_position=gsc_data["avg_position"],
        raw_metrics=gsc_data,
    )
    db.add(metric)
    db.commit()
    db.refresh(metric)
    return {"seo_metric_id": metric.id, **gsc_data}


@google_router.post("/websites/{website_id}/sync-ga4")
def sync_google_analytics_4(
    website_id: int,
    payload: SyncGa4Request,
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Fetch real GA4 traffic & conversion metrics."""
    website = _get_authorized_website(db, tenant, website_id)
    token = get_google_access_token(
        db,
        agency_id=tenant.agency_id,
        client_id=website.client_id,
        provider="google_analytics_4",
    )
    return Ga4Client(token).run_traffic_report(property_id=payload.property_id)


@google_router.post("/websites/{website_id}/pagespeed")
def run_pagespeed_insights(
    website_id: int,
    payload: PageSpeedRequest = PageSpeedRequest(),
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Run PageSpeed Insights for Core Web Vitals."""
    website = _get_authorized_website(db, tenant, website_id)
    target = payload.url or f"https://{website.domain}"
    return collect_core_web_vitals(target, strategy=payload.strategy)


@local_seo_router.post("/websites/{website_id}/audit", status_code=status.HTTP_201_CREATED)
def run_gbp_local_seo_audit(
    website_id: int,
    payload: LocalSeoAuditRequest = LocalSeoAuditRequest(),
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Run a read-only Local SEO & Google Business Profile audit and persist AuditResult."""
    website = _get_authorized_website(db, tenant, website_id)
    client = db.get(Client, website.client_id)
    business_name = payload.business_name or (client.name if client else website.domain)
    target_url = payload.website_url or f"https://{website.domain}/"

    gbp_profile = dict(payload.gbp_profile)
    gbp_source = "website_and_profile_snapshot"

    if payload.gbp_location_name:
        token = get_google_access_token(
            db,
            agency_id=tenant.agency_id,
            client_id=website.client_id,
            provider="google_business_profile",
        )
        live_loc = GoogleBusinessProfileClient(token).get_location(payload.gbp_location_name)
        gbp_source = "live_gbp_api"
        cats = live_loc.get("categories", {})
        gbp_profile.setdefault("primary_category", cats.get("primaryCategory", {}).get("displayName"))
        gbp_profile.setdefault(
            "secondary_categories",
            [c.get("displayName") for c in cats.get("additionalCategories", []) if c.get("displayName")],
        )
        gbp_profile.setdefault("description", live_loc.get("profile", {}).get("description", ""))
        gbp_profile.setdefault("phone", live_loc.get("phoneNumbers", {}).get("primaryPhone"))
        gbp_profile.setdefault("hours", live_loc.get("regularHours"))
        gbp_profile.setdefault("services", [s.get("freeFormServiceItem", {}).get("label", {}).get("displayName") for s in live_loc.get("serviceItems", [])])

    audit = run_local_seo_audit(
        business_name=business_name,
        website_url=target_url,
        gbp_profile=gbp_profile,
        reviews=payload.reviews,
        city_or_region=payload.city_or_region,
        gbp_data_source=gbp_source,
        fetch_live_website=payload.fetch_live_website,
    )

    rec_count = len(audit["recommendations"])
    record = AuditResult(
        client_id=website.client_id,
        website_id=website.id,
        overall_score=max(0.0, 100.0 - rec_count * 10.0),
        issues_count=rec_count,
        findings_json=audit,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"audit_id": record.id, **audit}
