"""Keyword & Market Intelligence Engine: discovery, intent, clustering, gaps, and scoring."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Optional

TRANSACTIONAL_SIGNALS = (
    "buy", "pricing", "price", "cost", "quote", "hire", "book", "order",
    "agency", "service", "services", "near me", "consultant", "demo",
)
COMMERCIAL_SIGNALS = (
    "best", "top", "review", "reviews", "vs", "versus", "compare",
    "comparison", "alternative", "alternatives", "software", "tool", "tools",
)
NAVIGATIONAL_SIGNALS = ("login", "sign in", "dashboard", "portal", "contact", "official")

LONG_TAIL_MODIFIERS = ("best", "how to", "pricing", "services", "for small business")


def classify_search_intent(term: str) -> str:
    """Classify a keyword into transactional, commercial, navigational, or informational."""
    low = f" {term.lower().strip()} "
    if any(f" {sig} " in low or sig in low for sig in TRANSACTIONAL_SIGNALS):
        return "transactional"
    if any(f" {sig} " in low or sig in low for sig in COMMERCIAL_SIGNALS):
        return "commercial"
    if any(f" {sig} " in low or sig in low for sig in NAVIGATIONAL_SIGNALS):
        return "navigational"
    return "informational"


def expand_seed_keywords(
    seeds: list[str],
    *,
    locations: Optional[list[str]] = None,
    max_results: int = 50,
) -> list[dict[str, Any]]:
    """Expand seed keywords into long-tail and local queries without fabricating metrics."""
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(term: str, source: str) -> None:
        norm = " ".join(term.lower().split())
        if not norm or norm in seen or len(results) >= max_results:
            return
        seen.add(norm)
        results.append({
            "term": norm,
            "intent": classify_search_intent(norm),
            "search_volume": None,  # Never fabricated without external provider
            "difficulty": None,
            "data_source": source,
        })

    for seed in seeds:
        clean = seed.strip()
        if not clean:
            continue
        _add(clean, "seed_input")
        for mod in LONG_TAIL_MODIFIERS:
            if mod == "for small business":
                _add(f"{clean} {mod}", "seed_expansion")
            else:
                _add(f"{mod} {clean}", "seed_expansion")
        for loc in locations or []:
            loc_clean = loc.strip()
            if loc_clean:
                _add(f"{clean} in {loc_clean}", "local_keyword_generator")
                _add(f"best {clean} {loc_clean}", "local_keyword_generator")

    return results


def score_keyword_opportunity(
    *,
    intent: str,
    has_target_page: bool,
    competitor_count: int = 0,
    search_volume: Optional[int] = None,
    difficulty: Optional[float] = None,
) -> dict[str, Any]:
    """Compute transparent 0-100 opportunity score based on intent, gap, and optional provider data."""
    intent_weights = {
        "transactional": 40.0,
        "commercial": 32.0,
        "informational": 20.0,
        "navigational": 10.0,
    }
    score = intent_weights.get(intent, 15.0)
    if not has_target_page:
        score += 25.0  # Unaddressed content/landing-page gap
    score += min(competitor_count * 10.0, 20.0)

    if search_volume is not None and search_volume > 0:
        score += min(search_volume / 500.0, 10.0)
    if difficulty is not None:
        score += max(0.0, (100.0 - difficulty) * 0.05)

    return {
        "opportunity_score": round(min(score, 100.0), 2),
        "metrics_verified": search_volume is not None or difficulty is not None,
    }


def cluster_keywords(keyword_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group keywords into topic & intent clusters with content-type recommendations."""
    clusters: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    stop_words = {
        "best", "top", "how", "to", "in", "for", "near", "me",
        "pricing", "services", "small", "business", "review", "vs",
    }

    for item in keyword_items:
        tokens = [t for t in item["term"].lower().split() if t not in stop_words]
        topic = " ".join(tokens[:2]) if tokens else item["term"].lower()
        intent = item.get("intent") or classify_search_intent(item["term"])
        clusters[(topic, intent)].append(item)

    output: list[dict[str, Any]] = []
    for (topic, intent), members in clusters.items():
        recommended_page_type = (
            "service_or_landing_page"
            if intent in ("transactional", "commercial")
            else "educational_blog_or_guide"
        )
        output.append({
            "topic": topic,
            "intent": intent,
            "recommended_page_type": recommended_page_type,
            "keywords_count": len(members),
            "keywords": members,
        })

    return sorted(output, key=lambda c: c["keywords_count"], reverse=True)


def analyze_competitor_keyword_gaps(
    *,
    client_terms: set[str],
    competitor_terms_by_domain: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Identify keywords targeted by competitors that the client does not yet cover."""
    client_norm = {t.lower().strip() for t in client_terms}
    gap_competitors: dict[str, list[str]] = defaultdict(list)

    for domain, terms in competitor_terms_by_domain.items():
        for term in terms:
            norm = " ".join(term.lower().split())
            if norm and norm not in client_norm:
                if domain not in gap_competitors[norm]:
                    gap_competitors[norm].append(domain)

    gaps: list[dict[str, Any]] = []
    for term, domains in gap_competitors.items():
        intent = classify_search_intent(term)
        scoring = score_keyword_opportunity(
            intent=intent,
            has_target_page=False,
            competitor_count=len(domains),
        )
        gaps.append({
            "term": term,
            "intent": intent,
            "competitors": domains,
            "competitor_count": len(domains),
            "opportunity_score": scoring["opportunity_score"],
            "recommended_action": (
                "create_landing_page"
                if intent in ("transactional", "commercial")
                else "create_blog_article"
            ),
            "data_source": "competitor_gap_analysis",
        })

    return sorted(gaps, key=lambda g: g["opportunity_score"], reverse=True)


def detect_keyword_cannibalization(
    mappings: list[dict[str, Optional[str]]],
) -> list[dict[str, Any]]:
    """Detect keywords mapped to multiple distinct target URLs on the same website."""
    urls_by_term: dict[str, set[str]] = defaultdict(set)
    for m in mappings:
        term = (m.get("term") or "").lower().strip()
        target_url = (m.get("target_url") or "").strip()
        if term and target_url:
            urls_by_term[term].add(target_url)

    return [
        {"term": term, "conflicting_urls": sorted(urls)}
        for term, urls in urls_by_term.items()
        if len(urls) > 1
    ]
