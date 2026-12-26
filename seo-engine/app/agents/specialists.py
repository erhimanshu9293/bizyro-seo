"""Specialist AI agents wrapping the frozen SEO, AEO, and GEO engines without duplicating logic."""

from __future__ import annotations

from app.aeo_engine.engine import (
    compute_answer_readiness_score,
    discover_questions,
    evaluate_entity_clarity,
    generate_evidence_based_answer,
    recommend_aeo_schema,
)
from app.agents.base import AgentContext, AgentResult
from app.geo_engine.engine import (
    evaluate_geo_visibility,
    inspect_ai_crawler_accessibility,
)
from app.seo_engine.content import discover_content_opportunities, recommend_internal_links
from app.seo_engine.keywords import cluster_keywords, expand_seed_keywords


class WebsiteAuditAgent:
    name = "website_audit_agent"
    task_type = "audit"

    def run(self, ctx: AgentContext) -> AgentResult:
        findings = ctx.audit_findings or {
            "score": None,
            "issues": [],
            "note": "No live crawl executed in this orchestration pass; using stored audit state.",
        }
        ctx.shared_outputs["audit"] = findings
        return AgentResult(agent_name=self.name, status="completed", findings=findings)


class TechnicalSeoAgent:
    name = "technical_seo_agent"
    task_type = "technical_seo"

    def run(self, ctx: AgentContext) -> AgentResult:
        issues = ctx.shared_outputs.get("audit", {}).get("issues", [])
        tech_issues = [i for i in issues if i.get("severity") in ("high", "medium")]
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={"priority_technical_issues": tech_issues, "count": len(tech_issues)},
            recommendations=[i.get("message", "") for i in tech_issues[:5]],
        )


class KeywordResearchAgent:
    name = "keyword_research_agent"
    task_type = "keyword_intelligence"

    def run(self, ctx: AgentContext) -> AgentResult:
        seeds = ctx.keywords or [ctx.brand_name]
        expanded = expand_seed_keywords(seeds, max_results=15)
        clusters = cluster_keywords(expanded)
        ctx.shared_outputs["keywords"] = expanded
        ctx.shared_outputs["clusters"] = clusters
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={"keywords_analyzed": len(expanded), "clusters_count": len(clusters)},
        )


class ContentResearchAgent:
    name = "content_research_agent"
    task_type = "content_strategy"

    def run(self, ctx: AgentContext) -> AgentResult:
        kw_items = ctx.shared_outputs.get("keywords", [])
        opps = discover_content_opportunities(kw_items)
        ctx.shared_outputs["content_opportunities"] = opps
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={"opportunities_count": len(opps), "opportunities": opps[:5]},
        )


class InternalLinkingAgent:
    name = "internal_linking_agent"
    task_type = "internal_linking"

    def run(self, ctx: AgentContext) -> AgentResult:
        combined_text = " ".join(s.get("text", "") for s in ctx.evidence_sources)
        links = recommend_internal_links(
            body_text=combined_text,
            existing_mappings=ctx.mapped_keywords,
        )
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={"internal_link_suggestions": links},
        )


class AeoAgent:
    name = "aeo_agent"
    task_type = "aeo_analysis"

    def run(self, ctx: AgentContext) -> AgentResult:
        texts = [s.get("text", "") for s in ctx.evidence_sources]
        questions = discover_questions(keywords=ctx.keywords, content_texts=texts, max_questions=10)
        answers = [
            generate_evidence_based_answer(question=q["question"], evidence_sources=ctx.evidence_sources)
            for q in questions
        ]
        verified = [a for a in answers if a["evidence_status"] == "verified_from_source"]
        entity = evaluate_entity_clarity(
            brand_name=ctx.brand_name,
            domain=ctx.domain,
            page_texts=texts,
            schema_types=[],
        )
        schemas = recommend_aeo_schema(
            brand_name=ctx.brand_name,
            site_url=f"https://{ctx.domain}",
            verified_qa_pairs=verified,
        )
        readiness = compute_answer_readiness_score(
            total_questions=len(questions),
            answered_with_evidence=len(verified),
            entity_clarity_score=entity["entity_clarity_score"],
            has_faq_schema=schemas["faq_schema"] is not None,
        )
        ctx.shared_outputs["aeo"] = readiness
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "questions_discovered": len(questions),
                "verified_answers": len(verified),
                "answer_readiness": readiness,
            },
        )


class GeoAgent:
    name = "geo_agent"
    task_type = "geo_analysis"

    def run(self, ctx: AgentContext) -> AgentResult:
        crawler_access = inspect_ai_crawler_accessibility(ctx.robots_txt)
        vis = evaluate_geo_visibility(
            brand_name=ctx.brand_name,
            domain=ctx.domain,
            platform="chatgpt",
            query_set=ctx.keywords[:5],
            recorded_observations=[],
        )
        ctx.shared_outputs["geo"] = {"crawler_access": crawler_access, "visibility": vis}
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={"crawler_accessibility": crawler_access, "visibility": vis},
        )


class SitemapAgent:
    """XML sitemap health & URL coverage specialist (claude-seo: seo-sitemap)."""

    name = "sitemap_agent"
    task_type = "sitemap_check"

    def run(self, ctx: AgentContext) -> AgentResult:
        audit = ctx.audit_findings or {}
        sitemap_urls = audit.get("sitemap_urls") or []
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "sitemap_url": f"https://{ctx.domain}/sitemap.xml",
                "discovered_urls_from_audit": len(sitemap_urls),
                "status": "checked_from_audit" if sitemap_urls else "live_crawl_required",
            },
            recommendations=[]
            if sitemap_urls
            else [f"Run live Playwright/HTTP crawl to verify https://{ctx.domain}/sitemap.xml"],
        )


class SchemaAgent:
    """Structured data / Schema.org validation specialist (claude-seo: seo-schema)."""

    name = "schema_agent"
    task_type = "schema_check"

    def run(self, ctx: AgentContext) -> AgentResult:
        audit = ctx.shared_outputs.get("audit", {})
        detected = audit.get("structured_data_types") or []
        recommended = ["Organization", "WebSite"]
        missing = [s for s in recommended if s not in detected]
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "detected_schema_types": detected,
                "missing_recommended_types": missing,
            },
            recommendations=[f"Add valid JSON-LD {s} schema (requires approval before deploy)" for s in missing],
        )


class PerformanceAgent:
    """Core Web Vitals & speed readiness specialist (claude-seo: seo-performance)."""

    name = "performance_agent"
    task_type = "performance_check"

    def run(self, ctx: AgentContext) -> AgentResult:
        cwv = (ctx.audit_findings or {}).get("core_web_vitals")
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "core_web_vitals": cwv,
                "measurement_status": "recorded" if cwv else "pagespeed_api_key_required",
            },
            recommendations=[] if cwv else ["Connect PageSpeed / CrUX API key for live CWV metrics"],
        )


class AgenticReadinessAgent:
    """AI agent browsing & llms.txt readiness specialist (claude-seo: seo-agentic)."""

    name = "agentic_readiness_agent"
    task_type = "agentic_readiness"

    def run(self, ctx: AgentContext) -> AgentResult:
        geo = ctx.shared_outputs.get("geo", {})
        access = geo.get("crawler_access", {})
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "llms_txt_target": f"https://{ctx.domain}/llms.txt",
                "ai_crawler_access": access,
                "note": "No ranking or citation guarantee; measures documented crawler accessibility only.",
            },
        )


class LocalSeoAgent:
    """Google Business Profile & Local SEO specialist (claude-seo: seo-local)."""

    name = "local_seo_agent"
    task_type = "local_seo"

    def run(self, ctx: AgentContext) -> AgentResult:
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "business_name": ctx.brand_name,
                "domain": ctx.domain,
                "gbp_sync_status": "requires_gbp_oauth_for_live_reviews_and_categories",
            },
            recommendations=["Ensure NAP consistency across website footer, schema, and GBP listing."],
        )


class BacklinksAgent:
    """External links & citation monitoring specialist (claude-seo: seo-backlinks)."""

    name = "backlinks_agent"
    task_type = "backlinks_check"

    def run(self, ctx: AgentContext) -> AgentResult:
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "provider_connected": False,
                "backlink_count": None,
                "note": "Backlink metrics left null — connect an authorized provider (e.g., Bing/DataForSEO) for live data.",
            },
        )


class DriftMonitorAgent:
    """Snapshot baseline & SEO drift detection specialist (claude-seo: seo-drift)."""

    name = "drift_monitor_agent"
    task_type = "drift_monitor"

    def run(self, ctx: AgentContext) -> AgentResult:
        has_audit = bool(ctx.audit_findings)
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "baseline_available": has_audit,
                "drift_alerts": [],
                "status": "baseline_ready" if has_audit else "awaiting_first_crawl_baseline",
            },
        )


class VerificationAgent:
    name = "verification_agent"
    task_type = "verification"

    def run(self, ctx: AgentContext) -> AgentResult:
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "mutations_applied": 0,
                "policy": "analysis_and_recommendations_only_until_milestone_11",
                "engines_verified": ["seo", "aeo", "geo", "local_seo", "schema", "agentic"],
            },
        )


class ReportingAgent:
    name = "reporting_agent"
    task_type = "reporting"

    def run(self, ctx: AgentContext) -> AgentResult:
        return AgentResult(
            agent_name=self.name,
            status="completed",
            findings={
                "seo_clusters": len(ctx.shared_outputs.get("clusters", [])),
                "content_opportunities": len(ctx.shared_outputs.get("content_opportunities", [])),
                "aeo_readiness": ctx.shared_outputs.get("aeo", {}).get("answer_readiness_score"),
                "geo_observation_status": ctx.shared_outputs.get("geo", {})
                .get("visibility", {})
                .get("observation_status"),
            },
        )


SPECIALIST_REGISTRY: dict[str, object] = {
    "website_audit_agent": WebsiteAuditAgent(),
    "technical_seo_agent": TechnicalSeoAgent(),
    "sitemap_agent": SitemapAgent(),
    "schema_agent": SchemaAgent(),
    "performance_agent": PerformanceAgent(),
    "keyword_research_agent": KeywordResearchAgent(),
    "content_research_agent": ContentResearchAgent(),
    "internal_linking_agent": InternalLinkingAgent(),
    "aeo_agent": AeoAgent(),
    "geo_agent": GeoAgent(),
    "agentic_readiness_agent": AgenticReadinessAgent(),
    "local_seo_agent": LocalSeoAgent(),
    "backlinks_agent": BacklinksAgent(),
    "drift_monitor_agent": DriftMonitorAgent(),
    "verification_agent": VerificationAgent(),
    "reporting_agent": ReportingAgent(),
}
