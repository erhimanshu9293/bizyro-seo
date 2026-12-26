"""HTML/DOM parser for extracting technical SEO metadata, headings, links, and schema."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup


def parse_html_seo_signals(html: str, page_url: str) -> dict[str, Any]:
    """Extract structured technical SEO signals from HTML."""
    soup = BeautifulSoup(html, "lxml")
    page_host = urlparse(page_url).netloc.lower()

    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else None

    desc_tag = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "description"})
    meta_description = desc_tag.get("content", "").strip() if desc_tag else None

    robots_tag = soup.find("meta", attrs={"name": lambda v: v and v.lower() == "robots"})
    meta_robots = robots_tag.get("content", "").strip() if robots_tag else None

    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in [x.lower() for x in (v if isinstance(v, list) else [v])]})
    canonical_url = canonical_tag.get("href", "").strip() if canonical_tag else None

    h1_tags = [h.get_text(strip=True) for h in soup.find_all("h1")]
    images = soup.find_all("img")
    images_missing_alt = sum(1 for img in images if not (img.get("alt") or "").strip())

    json_ld_blocks = soup.find_all("script", attrs={"type": "application/ld+json"})
    schema_types: list[str] = []
    schema_invalid_count = 0
    for block in json_ld_blocks:
        raw_json = (block.string or block.get_text() or "").strip()
        if not raw_json:
            schema_invalid_count += 1
            continue
        try:
            parsed_ld = json.loads(raw_json)
            if isinstance(parsed_ld, dict) and "@type" in parsed_ld:
                schema_types.append(str(parsed_ld["@type"]))
            elif isinstance(parsed_ld, list):
                for item in parsed_ld:
                    if isinstance(item, dict) and "@type" in item:
                        schema_types.append(str(item["@type"]))
        except json.JSONDecodeError:
            schema_invalid_count += 1

    hreflang_links = [
        {"hreflang": link.get("hreflang"), "href": link.get("href")}
        for link in soup.find_all("link", attrs={"rel": lambda v: v and "alternate" in (v if isinstance(v, list) else [v])})
        if link.get("hreflang")
    ]
    og_title_tag = soup.find("meta", attrs={"property": "og:title"})
    og_desc_tag = soup.find("meta", attrs={"property": "og:description"})
    body_text = soup.get_text(" ", strip=True)

    internal_links = 0
    external_links = 0
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        parsed = urlparse(href)
        if not parsed.netloc or parsed.netloc.lower() == page_host:
            internal_links += 1
        else:
            external_links += 1

    return {
        "title": title,
        "title_length": len(title) if title else 0,
        "meta_description": meta_description,
        "meta_description_length": len(meta_description) if meta_description else 0,
        "meta_robots": meta_robots,
        "canonical_url": canonical_url,
        "h1_count": len(h1_tags),
        "images_total": len(images),
        "images_missing_alt": images_missing_alt,
        "schema_json_ld_count": len(json_ld_blocks),
        "schema_types": schema_types,
        "schema_invalid_count": schema_invalid_count,
        "hreflang_count": len(hreflang_links),
        "og_title": og_title_tag.get("content", "").strip() if og_title_tag else None,
        "og_description": og_desc_tag.get("content", "").strip() if og_desc_tag else None,
        "word_count": len(body_text.split()) if body_text else 0,
        "internal_links": internal_links,
        "external_links": external_links,
    }
