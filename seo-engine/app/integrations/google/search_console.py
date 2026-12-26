"""Google Search Console API client."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional
from urllib.parse import quote

from fastapi import HTTPException, status
import httpx

GSC_API_BASE = "https://searchconsole.googleapis.com/webmasters/v3"


class SearchConsoleClient:
    def __init__(self, access_token: str) -> None:
        self.headers = {"Authorization": f"Bearer {access_token}"}

    def query_search_analytics(
        self,
        *,
        site_url: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        row_limit: int = 25,
    ) -> dict[str, Any]:
        end = end_date or date.today()
        start = start_date or (end - timedelta(days=28))
        encoded_site = quote(site_url, safe="")
        url = f"{GSC_API_BASE}/sites/{encoded_site}/searchAnalytics/query"

        with httpx.Client(timeout=15.0) as http:
            resp = http.post(
                url,
                headers=self.headers,
                json={
                    "startDate": start.isoformat(),
                    "endDate": end.isoformat(),
                    "dimensions": ["query"],
                    "rowLimit": row_limit,
                },
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Google Search Console API error ({resp.status_code})",
            )
        data = resp.json()
        rows = data.get("rows", [])
        total_clicks = sum(int(r.get("clicks", 0)) for r in rows)
        total_impressions = sum(int(r.get("impressions", 0)) for r in rows)
        avg_pos = (
            round(sum(float(r.get("position", 0.0)) for r in rows) / len(rows), 2)
            if rows
            else None
        )
        return {
            "site_url": site_url,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "clicks": total_clicks,
            "impressions": total_impressions,
            "avg_position": avg_pos,
            "rows": rows,
        }
