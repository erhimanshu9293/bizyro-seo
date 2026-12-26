"""On-page SEO checks: title, meta description, headings, images, and thin content."""

from __future__ import annotations

from typing import Any

MIN_THIN_CONTENT_WORDS = 200


def analyze_page_on_page(page_url: str, signals: dict[str, Any]) -> list[dict[str, Any]]:
    """Evaluate on-page SEO signals for a single crawled page."""
    issues: list[dict[str, Any]] = []

    title_len = signals.get("title_length", 0)
    if not signals.get("title"):
        issues.append({"code": "MISSING_TITLE", "severity": "high", "url": page_url, "message": f"Missing <title> on {page_url}."})
    elif title_len < 15 or title_len > 65:
        issues.append({
            "code": "SUBOPTIMAL_TITLE_LENGTH",
            "severity": "low",
            "url": page_url,
            "message": f"Title length ({title_len} chars) outside 15–65 range on {page_url}.",
        })

    desc_len = signals.get("meta_description_length", 0)
    if not signals.get("meta_description"):
        issues.append({"code": "MISSING_META_DESCRIPTION", "severity": "medium", "url": page_url, "message": f"Missing meta description on {page_url}."})
    elif desc_len < 50 or desc_len > 160:
        issues.append({
            "code": "SUBOPTIMAL_META_DESCRIPTION_LENGTH",
            "severity": "low",
            "url": page_url,
            "message": f"Meta description ({desc_len} chars) outside 50–160 range on {page_url}.",
        })

    h1_count = signals.get("h1_count", 0)
    if h1_count == 0:
        issues.append({"code": "MISSING_H1", "severity": "medium", "url": page_url, "message": f"No <h1> heading on {page_url}."})
    elif h1_count > 1:
        issues.append({"code": "MULTIPLE_H1", "severity": "low", "url": page_url, "message": f"Found {h1_count} <h1> headings on {page_url}."})

    missing_alt = signals.get("images_missing_alt", 0)
    if missing_alt > 0:
        issues.append({
            "code": "IMAGES_MISSING_ALT",
            "severity": "low",
            "url": page_url,
            "message": f"{missing_alt} image(s) missing alt text on {page_url}.",
        })

    word_count = signals.get("word_count", 0)
    if word_count < MIN_THIN_CONTENT_WORDS:
        issues.append({
            "code": "THIN_CONTENT",
            "severity": "medium",
            "url": page_url,
            "message": f"Thin content ({word_count} words < {MIN_THIN_CONTENT_WORDS}) on {page_url}.",
        })

    return issues
