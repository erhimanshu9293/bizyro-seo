"""Technical SEO checks: HTTPS, redirects, canonicals, indexing, and structured data."""

from __future__ import annotations

from typing import Any


def analyze_page_technical(page_url: str, signals: dict[str, Any], page_meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Evaluate technical SEO signals for a single crawled page."""
    issues: list[dict[str, Any]] = []

    if page_url.startswith("http://"):
        issues.append({
            "code": "INSECURE_HTTP",
            "severity": "high",
            "url": page_url,
            "message": f"Page {page_url} is served over HTTP instead of HTTPS.",
        })

    redirect_chain = page_meta.get("redirect_chain", [])
    if len(redirect_chain) > 1:
        issues.append({
            "code": "REDIRECT_CHAIN",
            "severity": "medium",
            "url": page_url,
            "message": f"Redirect chain of {len(redirect_chain)} hops detected for {page_url}.",
        })
    if page_meta.get("redirect_loop"):
        issues.append({
            "code": "REDIRECT_LOOP",
            "severity": "high",
            "url": page_url,
            "message": f"Redirect loop detected at {page_url}.",
        })

    # Canonical & Indexing
    canonical = signals.get("canonical_url")
    if not canonical:
        issues.append({
            "code": "MISSING_CANONICAL",
            "severity": "medium",
            "url": page_url,
            "message": f"Missing canonical link tag on {page_url}.",
        })
    elif canonical.rstrip("/") != page_url.rstrip("/"):
        issues.append({
            "code": "NON_SELF_CANONICAL",
            "severity": "low",
            "url": page_url,
            "message": f"Canonical on {page_url} points to {canonical}.",
        })

    meta_robots = (signals.get("meta_robots") or "").lower()
    x_robots = (page_meta.get("x_robots_tag") or "").lower()
    if "noindex" in meta_robots:
        issues.append({
            "code": "META_NOINDEX",
            "severity": "high",
            "url": page_url,
            "message": f"Meta robots 'noindex' found on {page_url}.",
        })
    if "noindex" in x_robots:
        issues.append({
            "code": "X_ROBOTS_NOINDEX",
            "severity": "high",
            "url": page_url,
            "message": f"X-Robots-Tag 'noindex' header found on {page_url}.",
        })

    # Structured data
    if signals.get("schema_invalid_count", 0) > 0:
        issues.append({
            "code": "INVALID_JSON_LD",
            "severity": "high",
            "url": page_url,
            "message": f"Invalid JSON-LD structured data block(s) on {page_url}.",
        })
    elif signals.get("schema_json_ld_count", 0) == 0:
        issues.append({
            "code": "MISSING_STRUCTURED_DATA",
            "severity": "low",
            "url": page_url,
            "message": f"No JSON-LD structured data found on {page_url}.",
        })

    return issues
