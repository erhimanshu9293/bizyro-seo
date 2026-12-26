"""Safety guardrails and risk classification for autonomous vs. approval-required actions."""

from __future__ import annotations

SAFE_READ_ONLY_ACTIONS = {
    "read_only_audit",
    "performance_monitoring",
    "keyword_research",
    "broken_link_report",
    "content_draft",
    "internal_link_recommendation",
}

APPROVAL_REQUIRED_ACTIONS = {
    "publish_content",
    "update_meta",
    "update_page",
    "merge_pull_request",
    "redirect_change",
    "schema_update",
    "remove_page",
    "external_outreach",
}


def requires_human_approval(action_type: str) -> bool:
    """Return True if an action mutates a website/codebase and requires explicit approval."""
    return action_type.lower().strip() not in SAFE_READ_ONLY_ACTIONS
