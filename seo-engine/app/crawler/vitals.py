"""Core Web Vitals collector wrapping PageSpeed Insights."""

from __future__ import annotations

from typing import Any, Optional

from app.integrations.google.pagespeed import PageSpeedClient


def collect_core_web_vitals(url: str, *, strategy: str = "mobile", api_key: Optional[str] = None) -> dict[str, Any]:
    """Fetch Core Web Vitals for a public URL via Google PageSpeed Insights."""
    return PageSpeedClient(api_key=api_key).analyze_url(url, strategy=strategy)
