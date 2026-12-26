"""Site-wide SEO analyzer: cross-page duplicates, orphan pages, scoring, and prioritization."""

from __future__ import annotations

import hashlib
from typing import Any

from app.seo_engine.on_page import analyze_page_on_page
from app.seo_engine.technical import analyze_page_technical

SEVERITY_WEIGHTS = {"high": 12.0, "medium": 6.0, "low": 2.0}
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def prioritize_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort issues by severity (high -> medium -> low) then code."""
    return sorted(
        issues,
        key=lambda item: (SEVERITY_ORDER.get(item.get("severity", "low"), 3), item.get("code", "")),
    )


def compute_seo_score(issues: list[dict[str, Any]]) -> float:
    """Compute documented 0-100 health score using severity-weighted deductions."""
    penalty = sum(SEVERITY_WEIGHTS.get(i.get("severity", "low"), 2.0) for i in issues)
    return round(max(0.0, 100.0 - penalty), 2)


def analyze_site_crawl(
    *,
    pages: list[dict[str, Any]],
    page_signals: dict[str, dict[str, Any]],
    sitemap_urls: list[str],
    incoming_links: dict[str, int],
    start_url: str,
    robots_txt_found: bool,
) -> dict[str, Any]:
    """Run technical, on-page, duplicate, and orphan-page analysis across crawled pages."""
    issues: list[dict[str, Any]] = []
    if not robots_txt_found:
        issues.append({"code": "MISSING_ROBOTS_TXT", "severity": "medium", "message": "robots.txt not found (HTTP 200)."})
    if not sitemap_urls:
        issues.append({"code": "MISSING_SITEMAP", "severity": "medium", "message": "No XML sitemap URLs discovered."})

    seen_titles: dict[str, str] = {}
    seen_hashes: dict[str, str] = {}
    broken_links: list[dict[str, Any]] = []
    crawled_urls: set[str] = set()

    for page in pages:
        p_url = page["url"]
        crawled_urls.add(p_url.rstrip("/"))
        status_code = page.get("status_code")

        if page.get("blocked_by_robots"):
            issues.append({"code": "BLOCKED_BY_ROBOTS", "severity": "high", "url": p_url, "message": f"{p_url} disallowed by robots.txt."})
            continue

        if status_code is None or status_code == 0 or status_code >= 400:
            broken_links.append({"url": p_url, "status_code": status_code})
            issues.append({
                "code": "BROKEN_PAGE_OR_LINK",
                "severity": "high",
                "url": p_url,
                "message": f"Broken URL {p_url} returned status {status_code}.",
            })
            continue

        signals = page_signals.get(p_url, {})
        issues.extend(analyze_page_technical(p_url, signals, page))
        issues.extend(analyze_page_on_page(p_url, signals))

        title = signals.get("title")
        if title:
            if title in seen_titles:
                issues.append({
                    "code": "DUPLICATE_TITLE",
                    "severity": "medium",
                    "url": p_url,
                    "message": f"Duplicate <title> '{title}' also used on {seen_titles[title]}.",
                })
            else:
                seen_titles[title] = p_url

        html = page.get("html", "")
        if html:
            c_hash = hashlib.sha256(html.encode("utf-8", errors="ignore")).hexdigest()
            if c_hash in seen_hashes:
                issues.append({
                    "code": "DUPLICATE_CONTENT",
                    "severity": "medium",
                    "url": p_url,
                    "message": f"Duplicate HTML content matching {seen_hashes[c_hash]}.",
                })
            else:
                seen_hashes[c_hash] = p_url

    # Orphan-page analysis within crawl coverage:
    # A URL listed in sitemap_urls (excluding start_url) that has 0 incoming internal links
    orphan_pages: list[str] = []
    start_norm = start_url.rstrip("/")
    for sm_url in sitemap_urls:
        norm = sm_url.rstrip("/")
        if norm != start_norm and incoming_links.get(norm, 0) == 0:
            orphan_pages.append(sm_url)
            issues.append({
                "code": "ORPHAN_PAGE",
                "severity": "medium",
                "url": sm_url,
                "message": f"Orphan page {sm_url} found in sitemap with 0 incoming internal links.",
            })

    prioritized = prioritize_issues(issues)
    score = compute_seo_score(prioritized)
    return {
        "score": score,
        "issues": prioritized,
        "broken_links": broken_links,
        "orphan_pages": orphan_pages,
        "crawl_coverage": {
            "crawled_pages": len(pages),
            "sitemap_urls_count": len(sitemap_urls),
            "orphan_pages_count": len(orphan_pages),
        },
    }
