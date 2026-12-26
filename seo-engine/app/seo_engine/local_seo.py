"""Local SEO & Google Business Profile (GBP) read-only audit engine."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException, status
import httpx

from app.crawler.parser import parse_html_seo_signals
from app.crawler.spider import SsrfBlockedError, _fetch_with_safe_redirects, validate_safe_url
from app.seo_engine.keywords import expand_seed_keywords

GBP_INFO_API = "https://mybusinessbusinessinformation.googleapis.com/v1"


class GoogleBusinessProfileClient:
    """Read-only Google Business Profile API client."""

    def __init__(self, access_token: str) -> None:
        self.headers = {"Authorization": f"Bearer {access_token}"}

    def get_location(self, location_name: str) -> dict[str, Any]:
        url = f"{GBP_INFO_API}/{location_name}"
        params = {
            "readMask": "name,title,categories,websiteUri,phoneNumbers,profile,regularHours,serviceItems"
        }
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(url, params=params, headers=self.headers)
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Google Business Profile API error ({resp.status_code})",
            )
        return resp.json()


def draft_review_reply(*, business_name: str, reviewer_name: str, star_rating: int) -> str:
    """Draft a polite, read-only review reply (never auto-sent without authorization)."""
    if star_rating >= 4:
        return (
            f"Thank you, {reviewer_name}, for your positive feedback! "
            f"The team at {business_name} appreciates your trust and looks forward to supporting you."
        )
    return (
        f"Thank you for sharing your feedback, {reviewer_name}. "
        f"At {business_name}, we take your experience seriously and invite you to contact our team directly so we can assist."
    )


def run_local_seo_audit(
    *,
    business_name: str,
    website_url: str,
    gbp_profile: Optional[dict[str, Any]] = None,
    reviews: Optional[list[dict[str, Any]]] = None,
    city_or_region: Optional[str] = None,
    gbp_data_source: str = "website_and_profile_snapshot",
    fetch_live_website: bool = True,
) -> dict[str, Any]:
    """Perform a read-only Local SEO & GBP audit evaluating profile, reviews, local keywords, and site consistency."""
    safe_url = validate_safe_url(website_url)
    profile = gbp_profile or {}
    review_list = reviews or []

    # 1. Website consistency check
    website_signals: dict[str, Any] = {}
    website_html = ""
    website_reachable = False
    if fetch_live_website:
        try:
            with httpx.Client(timeout=10.0, follow_redirects=False) as http:
                fetched = _fetch_with_safe_redirects(http, safe_url, "BizyroSEOBot/1.0")
                if fetched["status_code"] == 200 and fetched["html"]:
                    website_reachable = True
                    website_html = fetched["html"]
                    website_signals = parse_html_seo_signals(website_html, safe_url)
        except (SsrfBlockedError, httpx.HTTPError):
            website_reachable = False

    low_html = website_html.lower()
    brand_on_site = business_name.lower() in low_html if website_html else False
    phone = profile.get("phone")
    phone_on_site = (phone in website_html) if (phone and website_html) else None
    has_local_schema = any(
        t.lower() in ("localbusiness", "organization", "professionalservice")
        for t in website_signals.get("schema_types", [])
    )

    # 2. GBP profile optimization & categories/services
    primary_category = profile.get("primary_category")
    secondary_categories = profile.get("secondary_categories", [])
    services = profile.get("services", [])
    description = profile.get("description") or ""
    hours = profile.get("hours")

    recommendations: list[dict[str, str]] = []
    if not primary_category:
        recommendations.append({"priority": "high", "area": "categories", "action": "Set a specific primary Google Business Profile category."})
    if len(secondary_categories) < 2:
        recommendations.append({"priority": "medium", "area": "categories", "action": "Add relevant secondary GBP categories matching core services."})
    if len(services) < 3:
        recommendations.append({"priority": "medium", "area": "services", "action": "Populate structured GBP service items with descriptions."})
    if len(description) < 150:
        recommendations.append({"priority": "medium", "area": "profile", "action": "Expand GBP business description (150–750 chars) with core services and service area."})
    if not hours:
        recommendations.append({"priority": "medium", "area": "profile", "action": "Verify business operating hours and holiday schedules on GBP."})
    if website_reachable and not brand_on_site:
        recommendations.append({"priority": "high", "area": "website_consistency", "action": f"Ensure exact business name '{business_name}' appears clearly on {safe_url}."})
    if website_reachable and not has_local_schema:
        recommendations.append({"priority": "medium", "area": "schema", "action": "Add LocalBusiness / Organization JSON-LD schema with NAP details on the website."})

    # 3. Reviews analysis & read-only reply drafts
    unanswered = [r for r in review_list if not r.get("reply")]
    reply_drafts = [
        {
            "reviewer_name": r.get("author", "Customer"),
            "rating": r.get("rating", 5),
            "draft_reply": draft_review_reply(
                business_name=business_name,
                reviewer_name=r.get("author", "Customer"),
                star_rating=int(r.get("rating", 5)),
            ),
            "auto_sent": False,
        }
        for r in unanswered[:10]
    ]
    if unanswered:
        recommendations.append({
            "priority": "medium",
            "area": "reviews",
            "action": f"Review and approve {len(unanswered)} drafted GBP review replies.",
        })

    # 4. Local keywords (zero fabricated volume)
    seed_services = services[:3] if services else [primary_category or business_name]
    local_keywords = expand_seed_keywords(
        seed_services,
        locations=[city_or_region] if city_or_region else [],
        max_results=12,
    )

    return {
        "mode": "read_only_audit",
        "gbp_data_source": gbp_data_source,
        "business_name": business_name,
        "website_url": safe_url,
        "website_consistency": {
            "reachable": website_reachable,
            "brand_name_found_on_site": brand_on_site,
            "phone_found_on_site": phone_on_site,
            "has_local_or_org_schema": has_local_schema,
            "title": website_signals.get("title"),
        },
        "profile_audit": {
            "primary_category": primary_category,
            "secondary_categories_count": len(secondary_categories),
            "services_count": len(services),
            "description_length": len(description),
            "has_hours": bool(hours),
        },
        "reviews_audit": {
            "total_reviews": len(review_list),
            "unanswered_count": len(unanswered),
            "reply_drafts": reply_drafts,
        },
        "local_keywords": local_keywords,
        "recommendations": recommendations,
    }
