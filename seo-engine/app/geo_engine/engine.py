"""GEO Engine: repeatable query-set visibility, AI crawler access, and citation intelligence."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

TARGET_AI_PLATFORMS = ("chatgpt", "google_gemini", "perplexity", "microsoft_copilot")
AI_CRAWLERS = (
    "GPTBot",
    "OAI-SearchBot",
    "Google-Extended",
    "PerplexityBot",
    "ClaudeBot",
    "Bingbot",
)


def inspect_ai_crawler_accessibility(robots_txt: str) -> dict[str, Any]:
    """Parse robots.txt rules for major AI crawlers without claiming citation guarantees."""
    rules_by_agent: dict[str, list[str]] = {}
    current_agents: list[str] = []

    for raw_line in robots_txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = [p.strip() for p in line.split(":", 1)]
        low_key = key.lower()
        if low_key == "user-agent":
            current_agents = [val]
            rules_by_agent.setdefault(val, [])
        elif low_key == "disallow" and current_agents:
            for ag in current_agents:
                rules_by_agent.setdefault(ag, []).append(val)

    crawler_status: dict[str, str] = {}
    wildcard_disallows = rules_by_agent.get("*", [])
    for bot in AI_CRAWLERS:
        bot_disallows = rules_by_agent.get(bot)
        if bot_disallows is not None:
            crawler_status[bot] = "disallowed" if "/" in bot_disallows else "allowed"
        elif "/" in wildcard_disallows:
            crawler_status[bot] = "disallowed_by_wildcard"
        else:
            crawler_status[bot] = "allowed_or_unspecified"

    return {
        "crawlers": crawler_status,
        "disclaimer": "AI crawler accessibility does not guarantee inclusion or citations in AI-generated answers.",
    }


def evaluate_geo_visibility(
    *,
    brand_name: str,
    domain: str,
    platform: str,
    query_set: list[str],
    recorded_observations: list[dict[str, Any]],
    measurement_date: Optional[date] = None,
) -> dict[str, Any]:
    """Measure brand visibility and citations from recorded platform observations only.

    Never fabricates visibility_score or citations_count when no observations exist.
    """
    m_date = (measurement_date or date.today()).isoformat()
    platform_norm = platform.lower().strip()
    obs_by_query = {
        o.get("query", "").strip().lower(): o
        for o in recorded_observations
        if o.get("platform", "").lower().strip() == platform_norm
    }

    if not obs_by_query or not query_set:
        return {
            "platform": platform_norm,
            "measurement_date": m_date,
            "methodology": "fixed_repeatable_query_set_v1",
            "observation_status": "no_observations_recorded",
            "queries_evaluated": len(query_set),
            "visibility_score": None,
            "citations_count": None,
            "disclaimer": "No live platform observations recorded; metrics are not fabricated.",
        }

    brand_low = brand_name.lower().strip()
    domain_low = domain.lower().strip()
    mentioned = 0
    citations = 0

    for q in query_set:
        obs = obs_by_query.get(q.strip().lower())
        if not obs:
            continue
        response_text = (obs.get("response_text") or "").lower()
        cited_urls = [str(u).lower() for u in obs.get("cited_urls", [])]
        if brand_low in response_text or domain_low in response_text:
            mentioned += 1
        if any(domain_low in u for u in cited_urls):
            citations += 1

    evaluated = len(query_set)
    visibility_score = round((mentioned / evaluated) * 100.0, 2) if evaluated > 0 else None
    return {
        "platform": platform_norm,
        "measurement_date": m_date,
        "methodology": "fixed_repeatable_query_set_v1",
        "observation_status": "measured_from_observations",
        "queries_evaluated": evaluated,
        "brand_mentions": mentioned,
        "visibility_score": visibility_score,
        "citations_count": citations,
        "disclaimer": "Reflects only the fixed query set on the recorded measurement date.",
    }


def identify_citation_opportunities(
    *,
    domain: str,
    competitor_domains: list[str],
    recorded_observations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Find external sources cited for competitors where the client domain is not yet cited."""
    domain_low = domain.lower().strip()
    comp_set = {c.lower().strip() for c in competitor_domains}
    opportunities: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for obs in recorded_observations:
        cited_urls = [str(u) for u in obs.get("cited_urls", [])]
        client_cited = any(domain_low in u.lower() for u in cited_urls)
        if client_cited:
            continue
        for u in cited_urls:
            u_low = u.lower()
            if u in seen_urls or any(c in u_low for c in comp_set):
                continue
            seen_urls.add(u)
            opportunities.append({
                "source_url": u,
                "platform": obs.get("platform"),
                "query": obs.get("query"),
                "recommended_action": "evaluate_source_authority_and_outreach",
            })

    return opportunities
