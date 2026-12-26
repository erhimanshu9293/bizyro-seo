"""Multi-page website intelligence audit runner."""

from __future__ import annotations

from typing import Any, Callable, Optional

from app.crawler.parser import parse_html_seo_signals
from app.crawler.spider import crawl_website
from app.seo_engine.analyzer import analyze_site_crawl


def run_technical_site_audit(
    url: str,
    *,
    max_pages: int = 10,
    use_js_rendering: bool = False,
    render_fn: Optional[Callable[[str], dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Crawl up to max_pages safely and produce a prioritized website audit report."""
    crawl = crawl_website(
        url,
        max_pages=max_pages,
        use_js_rendering=use_js_rendering,
        render_fn=render_fn,
    )

    page_signals: dict[str, dict[str, Any]] = {}
    page_reports: list[dict[str, Any]] = []

    for page in crawl["pages"]:
        p_url = page["url"]
        if page.get("blocked_by_robots"):
            page_reports.append({"url": p_url, "status_code": None, "blocked_by_robots": True})
        elif page.get("status_code") == 200 and page.get("html"):
            signals = parse_html_seo_signals(page["html"], p_url)
            page_signals[p_url] = signals
            page_reports.append({"url": p_url, "status_code": 200, "signals": signals})
        else:
            page_reports.append({"url": p_url, "status_code": page.get("status_code")})

    analysis = analyze_site_crawl(
        pages=crawl["pages"],
        page_signals=page_signals,
        sitemap_urls=crawl["sitemap_page_urls"],
        incoming_links=crawl["incoming_links"],
        start_url=crawl["start_url"],
        robots_txt_found=crawl["robots_txt_found"],
    )

    first_signals = page_reports[0].get("signals", {}) if page_reports else {}
    return {
        "url": crawl["start_url"],
        "pages_crawled": len(crawl["pages"]),
        "sitemaps_discovered": crawl["sitemaps_discovered"],
        "sitemap_page_urls": crawl["sitemap_page_urls"],
        "broken_links": analysis["broken_links"],
        "orphan_pages": analysis["orphan_pages"],
        "crawl_coverage": analysis["crawl_coverage"],
        "signals": first_signals,
        "pages": page_reports,
        "issues": analysis["issues"],
        "score": analysis["score"],
    }
