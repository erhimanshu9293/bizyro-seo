"""Google Analytics 4 (GA4) Data API client."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
import httpx

GA4_API_BASE = "https://analyticsdata.googleapis.com/v1beta"


class Ga4Client:
    def __init__(self, access_token: str) -> None:
        self.headers = {"Authorization": f"Bearer {access_token}"}

    def run_traffic_report(
        self,
        *,
        property_id: str,
        start_date: str = "28daysAgo",
        end_date: str = "today",
    ) -> dict[str, Any]:
        url = f"{GA4_API_BASE}/properties/{property_id}:runReport"
        with httpx.Client(timeout=15.0) as http:
            resp = http.post(
                url,
                headers=self.headers,
                json={
                    "dateRanges": [{"startDate": start_date, "endDate": end_date}],
                    "metrics": [
                        {"name": "sessions"},
                        {"name": "totalUsers"},
                        {"name": "conversions"},
                    ],
                },
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"GA4 Data API error ({resp.status_code})",
            )
        return {"property_id": property_id, "report": resp.json()}
