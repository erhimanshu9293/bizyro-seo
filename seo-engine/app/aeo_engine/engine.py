"""AEO Engine: question discovery, evidence-traceable answers, FAQ/entity/schema, readiness scoring."""

from __future__ import annotations

import json
import re
from typing import Any, Optional

QUESTION_PREFIXES = ("what", "how", "why", "when", "where", "who", "which", "can", "does", "is", "are")


def classify_question(question: str) -> str:
    """Classify a question into definition, how_to, comparison, pricing, or general."""
    low = question.lower().strip()
    if any(w in low for w in ("cost", "price", "pricing", "fee")):
        return "pricing"
    if any(w in low for w in ("vs", "versus", "compare", "difference between", "better")):
        return "comparison"
    if low.startswith(("how to", "how do", "how does", "how can")):
        return "how_to"
    if low.startswith(("what is", "what are", "who is")):
        return "definition"
    return "general"


def discover_questions(
    *,
    keywords: list[str],
    content_texts: list[str],
    max_questions: int = 25,
) -> list[dict[str, str]]:
    """Discover customer questions from keywords, topics, and website content."""
    discovered: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(q: str, source: str) -> None:
        clean = " ".join(q.strip().split())
        if not clean.endswith("?"):
            clean = f"{clean}?"
        norm = clean.lower()
        if norm in seen or len(discovered) >= max_questions:
            return
        seen.add(norm)
        discovered.append({
            "question": clean,
            "question_type": classify_question(clean),
            "discovery_source": source,
        })

    # Extract explicit questions from website content
    for text in content_texts:
        for match in re.findall(r"([A-Z][^.?!]*\?)", text):
            first_word = match.strip().split()[0].lower() if match.strip() else ""
            if first_word in QUESTION_PREFIXES or len(match.split()) >= 4:
                _add(match, "website_content")

    # Generate structured questions from keywords
    for kw in keywords:
        clean_kw = kw.strip()
        if not clean_kw:
            continue
        low = clean_kw.lower()
        if any(low.startswith(p + " ") for p in QUESTION_PREFIXES):
            _add(clean_kw, "keyword_question")
        else:
            _add(f"What is {clean_kw}?", "keyword_expansion")
            _add(f"How does {clean_kw} work?", "keyword_expansion")

    return discovered


def generate_evidence_based_answer(
    *,
    question: str,
    evidence_sources: list[dict[str, str]],
) -> dict[str, Any]:
    """Generate a concise answer strictly traceable to website content or approved sources.

    Never fabricates facts: if no source shares meaningful topical overlap with the question,
    returns evidence_status='insufficient_evidence' and answer=None.
    """
    stop_words = {
        "what", "is", "are", "how", "does", "do", "can", "the", "a", "an",
        "in", "on", "for", "to", "of", "and", "or", "with", "work", "why",
    }
    q_tokens = {
        t for t in re.findall(r"[a-z0-9]+", question.lower()) if t not in stop_words and len(t) > 2
    }

    best_source: Optional[dict[str, str]] = None
    best_overlap = 0
    best_sentence = ""

    for src in evidence_sources:
        text = src.get("text") or ""
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        for sent in sentences:
            s_tokens = set(re.findall(r"[a-z0-9]+", sent.lower()))
            overlap = len(q_tokens & s_tokens)
            if overlap > best_overlap:
                best_overlap = overlap
                best_source = src
                best_sentence = sent

    if best_source is None or best_overlap == 0 or not best_sentence:
        return {
            "question": question,
            "answer": None,
            "evidence_status": "insufficient_evidence",
            "traceability": None,
        }

    # Trim to concise 40-60 word direct answer window from verified source sentence(s)
    words = best_sentence.split()
    concise = " ".join(words[:60])

    return {
        "question": question,
        "answer": concise,
        "evidence_status": "verified_from_source",
        "traceability": {
            "source_url": best_source.get("url", ""),
            "source_title": best_source.get("title", ""),
            "source_excerpt": best_sentence[:300],
        },
    }


def evaluate_entity_clarity(
    *,
    brand_name: str,
    domain: str,
    page_texts: list[str],
    schema_types: list[str],
) -> dict[str, Any]:
    """Evaluate how clearly brand, service, and organization entities are expressed."""
    combined = " ".join(page_texts).lower()
    brand_mentions = combined.count(brand_name.lower()) if brand_name else 0
    has_org_schema = any(t.lower() in ("organization", "localbusiness", "corporation") for t in schema_types)

    recommendations: list[str] = []
    if brand_mentions < 2:
        recommendations.append(f"Clarify brand entity '{brand_name}' prominently in homepage/about copy.")
    if not has_org_schema:
        recommendations.append("Add Organization JSON-LD schema with name, url, and sameAs links.")

    clarity_score = 50.0 + (25.0 if brand_mentions >= 2 else 0.0) + (25.0 if has_org_schema else 0.0)
    return {
        "brand_name": brand_name,
        "domain": domain,
        "brand_mentions": brand_mentions,
        "has_organization_schema": has_org_schema,
        "entity_clarity_score": clarity_score,
        "recommendations": recommendations,
    }


def recommend_aeo_schema(
    *,
    brand_name: str,
    site_url: str,
    verified_qa_pairs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Recommend valid FAQPage and Organization JSON-LD schemas (never guaranteeing rich results)."""
    faq_entities = [
        {
            "@type": "Question",
            "name": qa["question"],
            "acceptedAnswer": {"@type": "Answer", "text": qa["answer"]},
        }
        for qa in verified_qa_pairs
        if qa.get("answer")
    ]

    org_schema = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": brand_name,
        "url": site_url,
    }
    faq_schema = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": faq_entities,
    }

    # Validate JSON serializability
    json.dumps(org_schema)
    json.dumps(faq_schema)

    return {
        "organization_schema": org_schema,
        "faq_schema": faq_schema if faq_entities else None,
        "disclaimer": "Structured data improves machine readability and does not guarantee rich-result or AI citation visibility.",
    }


def compute_answer_readiness_score(
    *,
    total_questions: int,
    answered_with_evidence: int,
    entity_clarity_score: float,
    has_faq_schema: bool,
) -> dict[str, Any]:
    """Compute evidence-based answer-readiness score (0-100), not a ranking score."""
    coverage_ratio = (answered_with_evidence / total_questions) if total_questions > 0 else 0.0
    score = (coverage_ratio * 50.0) + (entity_clarity_score * 0.35) + (15.0 if has_faq_schema else 0.0)
    return {
        "answer_readiness_score": round(min(score, 100.0), 2),
        "score_type": "evidence_based_answer_readiness",
        "disclaimer": "Measures content answer readiness and evidence coverage; not a Google or AI-platform ranking score.",
        "breakdown": {
            "total_questions": total_questions,
            "answered_with_evidence": answered_with_evidence,
            "entity_clarity_score": entity_clarity_score,
            "has_faq_schema": has_faq_schema,
        },
    }
