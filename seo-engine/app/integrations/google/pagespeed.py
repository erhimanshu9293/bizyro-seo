"""Google PageSpeed Insights API client."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException, status
import httpx

from app.core.config import settings
from app.crawler.spider import validate_safe_url

PSI_API_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"


class PageSpeedClient:
    def __init__(self, api_key: Optional[str] = None) -> None:
        self.api_key = api_key or getattr(settings, "PAGESPEED_INSIGHTS_API_KEY", "")

    def analyze_url(self, url: str, *, strategy: str = "mobile") -> dict[str, Any]:
        safe_url = validate_safe_url(url)
        params: dict[str, str] = {"url": safe_url, "strategy": strategy}
        if self.api_key:
            params["key"] = self.api_key

        with httpx.Client(timeout=30.0) as http:
            resp = http.get(PSI_API_URL, params=params)
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"PageSpeed Insights API error ({resp.status_code})",
            )
        data = resp.json()
        lh = data.get("lighthouseResult", {})
        perf_score = lh.get("categories", {}).get("performance", {}).get("score")
        audits = lh.get("audits", {})
        return {
            "url": safe_url,
            "strategy": strategy,
            "performance_score": round(perf_score * 100, 1) if isinstance(perf_score, (int, float)) else None,
            "lcp_ms": audits.get("largest-contentful-paint", {}).get("numericValue"),
            "cls": audits.get("cumulative-layout-shift", {}).get("numericValue"),
            "inp_ms": audits.get("interaction-to-next-paint", {}).get("numericValue"),
        }
