"""XML sitemap (<urlset> and <sitemapindex>) discovery and parsing."""

from __future__ import annotations

from typing import Callable, Optional
import xml.etree.ElementTree as ET

import httpx

from app.crawler.spider import validate_safe_url

MAX_SITEMAP_URLS = 500


def parse_sitemap_xml(xml_text: str) -> tuple[list[str], list[str]]:
    """Parse sitemap XML into (page_urls, child_sitemap_urls)."""
    try:
        root = ET.fromstring(xml_text.strip())
    except ET.ParseError:
        return [], []

    tag = root.tag.lower()
    page_urls: list[str] = []
    child_sitemaps: list[str] = []

    if tag.endswith("sitemapindex"):
        for sm in root:
            if sm.tag.lower().endswith("sitemap"):
                for child in sm:
                    if child.tag.lower().endswith("loc") and child.text:
                        child_sitemaps.append(child.text.strip())
    elif tag.endswith("urlset"):
        for url_el in root:
            if url_el.tag.lower().endswith("url"):
                for child in url_el:
                    if child.tag.lower().endswith("loc") and child.text:
                        page_urls.append(child.text.strip())

    return page_urls[:MAX_SITEMAP_URLS], child_sitemaps[:50]


def fetch_and_expand_sitemaps(
    sitemap_urls: list[str],
    *,
    fetch_fn: Optional[Callable[[str], Optional[str]]] = None,
    max_sitemaps: int = 10,
) -> list[str]:
    """Fetch sitemaps (including nested sitemapindex) safely and return unique page URLs."""
    discovered: list[str] = []
    seen_pages: set[str] = set()
    visited_sitemaps: set[str] = set()
    queue = list(sitemap_urls)

    def _default_fetch(url: str) -> Optional[str]:
        validate_safe_url(url)
        with httpx.Client(timeout=10.0, follow_redirects=False) as http:
            resp = http.get(url)
        return resp.text if resp.status_code == 200 else None

    fetcher = fetch_fn or _default_fetch

    while queue and len(visited_sitemaps) < max_sitemaps and len(discovered) < MAX_SITEMAP_URLS:
        sm_url = queue.pop(0)
        if sm_url in visited_sitemaps:
            continue
        visited_sitemaps.add(sm_url)

        try:
            validate_safe_url(sm_url)
            xml_text = fetcher(sm_url)
        except Exception:
            continue

        if not xml_text:
            continue

        pages, children = parse_sitemap_xml(xml_text)
        for p in pages:
            if p not in seen_pages and len(discovered) < MAX_SITEMAP_URLS:
                seen_pages.add(p)
                discovered.append(p)
        for c in children:
            if c not in visited_sitemaps:
                queue.append(c)

    return discovered
