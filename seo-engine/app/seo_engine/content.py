"""Content Intelligence Engine: Research -> Strategy -> Brief -> Draft -> Review -> Approval."""

from __future__ import annotations

from datetime import date, timedelta
import re
from typing import Any, Optional

from bs4 import BeautifulSoup

from app.seo_engine.keywords import cluster_keywords


def discover_content_opportunities(keyword_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Derive prioritized content opportunities from Milestone 6 keyword clusters."""
    clusters = cluster_keywords(keyword_items)
    opportunities: list[dict[str, Any]] = []
    for cl in clusters:
        unmapped = [k for k in cl["keywords"] if not k.get("target_url")]
        if not unmapped:
            continue
        content_type = (
            "service_page"
            if cl["intent"] == "transactional"
            else "landing_page"
            if cl["intent"] == "commercial"
            else "article"
        )
        opportunities.append({
            "topic": cl["topic"],
            "intent": cl["intent"],
            "content_type": content_type,
            "target_keywords": [k["term"] for k in unmapped],
            "priority": "high" if cl["intent"] in ("transactional", "commercial") else "medium",
        })
    return opportunities


def build_editorial_calendar(
    opportunities: list[dict[str, Any]],
    *,
    start_date: Optional[date] = None,
    cadence_days: int = 3,
) -> list[dict[str, Any]]:
    """Generate a scheduled editorial calendar from content opportunities."""
    anchor = start_date or date.today()
    calendar: list[dict[str, Any]] = []
    for idx, opp in enumerate(opportunities):
        publish_target = anchor + timedelta(days=idx * cadence_days)
        calendar.append({
            "slot": idx + 1,
            "scheduled_date": publish_target.isoformat(),
            "topic": opp["topic"],
            "content_type": opp["content_type"],
            "intent": opp["intent"],
            "primary_keyword": opp["target_keywords"][0] if opp["target_keywords"] else opp["topic"],
        })
    return calendar


def generate_content_brief(
    *,
    topic: str,
    primary_keyword: str,
    content_type: str,
    intent: str,
    secondary_keywords: Optional[list[str]] = None,
    internal_link_targets: Optional[list[dict[str, str]]] = None,
) -> dict[str, Any]:
    """Generate a structured SEO + AEO content brief."""
    sec = secondary_keywords or []
    faqs = generate_aeo_faqs(topic=topic, primary_keyword=primary_keyword)
    target_words = 1200 if content_type == "article" else 800
    return {
        "topic": topic,
        "content_type": content_type,
        "intent": intent,
        "primary_keyword": primary_keyword,
        "secondary_keywords": sec,
        "recommended_title": f"{primary_keyword.title()} – Complete Guide"
        if content_type == "article"
        else f"{primary_keyword.title()} | Trusted Solutions",
        "recommended_h1": primary_keyword.title(),
        "outline": [
            f"Direct Answer & Overview of {primary_keyword}",
            f"Key Benefits and Considerations for {topic}",
            "Step-by-Step Process / Comparison",
            "Frequently Asked Questions (AEO)",
        ],
        "target_word_count": target_words,
        "aeo_faqs": faqs,
        "internal_link_recommendations": internal_link_targets or [],
    }


def generate_aeo_faqs(*, topic: str, primary_keyword: str) -> list[dict[str, str]]:
    """Generate AEO-ready question & direct-answer scaffolds."""
    return [
        {
            "question": f"What is {primary_keyword}?",
            "answer_guideline": f"Provide a concise 40–60 word factual definition of {primary_keyword} in plain language.",
        },
        {
            "question": f"How does {topic} work?",
            "answer_guideline": f"Summarize the key steps involved in {topic} using structured bullet points.",
        },
        {
            "question": f"What should you look for when choosing {primary_keyword}?",
            "answer_guideline": "List verifiable evaluation criteria without unsubstantiated claims.",
        },
    ]


def draft_content_from_brief(
    brief: dict[str, Any],
    *,
    llm_draft_fn: Optional[Any] = None,
) -> dict[str, Any]:
    """Draft article, service-page, or landing-page copy from a structured brief."""
    if llm_draft_fn is not None:
        return llm_draft_fn(brief)

    primary = brief["primary_keyword"]
    sections = [
        f"# {brief['recommended_h1']}",
        "",
        f"## Overview of {primary}",
        f"This {brief['content_type'].replace('_', ' ')} explains {primary} clearly and accurately for readers with {brief['intent']} intent.",
        "",
    ]
    for heading in brief.get("outline", []):
        sections.append(f"## {heading}")
        sections.append(f"Detailed, user-focused guidance covering {heading.lower()} for {brief['topic']}.")
        sections.append("")

    sections.append("## Frequently Asked Questions")
    for faq in brief.get("aeo_faqs", []):
        sections.append(f"### {faq['question']}")
        sections.append(faq["answer_guideline"])
        sections.append("")

    if brief.get("internal_link_recommendations"):
        sections.append("## Related Resources")
        for link in brief["internal_link_recommendations"]:
            sections.append(f"- [{link['anchor']}]({link['url']})")

    body = "\n".join(sections).strip()
    return {
        "title": brief["recommended_title"],
        "content_type": brief["content_type"],
        "body": body,
        "status": "draft",
    }


def analyze_competitor_content_structure(html: str, url: str) -> dict[str, Any]:
    """Analyze a competitor page's headings, word count, FAQs, and schema structure."""
    soup = BeautifulSoup(html, "lxml")
    headings = {
        tag: [h.get_text(strip=True) for h in soup.find_all(tag)]
        for tag in ("h1", "h2", "h3")
    }
    text = soup.get_text(" ", strip=True)
    words = len(text.split()) if text else 0
    has_faq = any("faq" in h.lower() or "question" in h.lower() for h in headings["h2"] + headings["h3"])
    schema_count = len(soup.find_all("script", attrs={"type": "application/ld+json"}))

    return {
        "url": url,
        "word_count": words,
        "headings": headings,
        "has_faq_section": has_faq,
        "schema_json_ld_count": schema_count,
    }


def recommend_internal_links(
    *,
    body_text: str,
    existing_mappings: list[dict[str, Optional[str]]],
    current_url: Optional[str] = None,
) -> list[dict[str, str]]:
    """Suggest internal links where existing mapped keywords appear in the draft."""
    low = body_text.lower()
    recs: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for m in existing_mappings:
        term = (m.get("term") or "").strip()
        url = (m.get("target_url") or "").strip()
        if not term or not url or url == current_url or url in seen_urls:
            continue
        if term.lower() in low:
            seen_urls.add(url)
            recs.append({"anchor": term, "url": url})
    return recs


def run_content_quality_and_factual_checks(
    *,
    title: str,
    body: str,
    existing_bodies: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Check readability/length, originality (overlap), and unverified factual/guarantee claims."""
    words = body.split()
    word_count = len(words)
    issues: list[dict[str, str]] = []

    if word_count < 150:
        issues.append({
            "code": "LOW_WORD_COUNT",
            "severity": "medium",
            "message": f"Draft has only {word_count} words; expand with substantive detail.",
        })

    # Originality / overlap check against existing content
    draft_trigrams = set(zip(words, words[1:], words[2:])) if len(words) >= 3 else set()
    max_overlap = 0.0
    for other in existing_bodies or []:
        other_words = other.split()
        other_trigrams = set(zip(other_words, other_words[1:], other_words[2:])) if len(other_words) >= 3 else set()
        if draft_trigrams and other_trigrams:
            overlap = len(draft_trigrams & other_trigrams) / len(draft_trigrams)
            max_overlap = max(max_overlap, overlap)

    if max_overlap > 0.35:
        issues.append({
            "code": "HIGH_CONTENT_OVERLAP",
            "severity": "high",
            "message": f"Draft shares {round(max_overlap * 100, 1)}% 3-gram overlap with existing content.",
        })

    # Factual & compliance check: flag guaranteed-ranking claims or uncited percentages
    if re.search(r"\b(guarantee[ds]? #1|guaranteed ranking|100% guaranteed)\b", body, re.IGNORECASE):
        issues.append({
            "code": "UNVERIFIED_GUARANTEE_CLAIM",
            "severity": "high",
            "message": "Content contains prohibited ranking guarantee claim.",
        })

    numeric_claims = re.findall(r"\b\d+(?:\.\d+)?%", body)
    if numeric_claims:
        issues.append({
            "code": "NUMERIC_CLAIMS_REQUIRE_CITATION",
            "severity": "low",
            "message": f"Verify source citations for numeric claims: {', '.join(numeric_claims[:5])}.",
        })

    return {
        "word_count": word_count,
        "max_overlap_ratio": round(max_overlap, 3),
        "issues": issues,
        "passed": not any(i["severity"] == "high" for i in issues),
    }


def detect_stale_content_for_refresh(
    items: list[dict[str, Any]],
    *,
    stale_days: int = 90,
) -> list[dict[str, Any]]:
    """Identify content items older than stale_days or with thin word counts for refresh."""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    recommendations: list[dict[str, Any]] = []
    for item in items:
        created = item.get("created_at")
        body = item.get("body") or ""
        words = len(body.split())
        reasons: list[str] = []

        if words < 300:
            reasons.append(f"thin_content ({words} words)")
        if isinstance(created, datetime):
            c_dt = created if created.tzinfo else created.replace(tzinfo=timezone.utc)
            age_days = (now - c_dt).days
            if age_days >= stale_days:
                reasons.append(f"stale_age ({age_days} days)")

        if reasons:
            recommendations.append({
                "content_id": item["id"],
                "title": item["title"],
                "reasons": reasons,
                "recommended_action": "refresh_and_expand_with_aeo_faqs",
            })
    return recommendations
