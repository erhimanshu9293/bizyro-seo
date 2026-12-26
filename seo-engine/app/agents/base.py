"""Base interface and shared context for Bizyro AI specialist agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class AgentContext:
    """Shared structured context passed between the SEO Manager and specialist agents."""

    client_id: int
    website_id: int
    domain: str
    brand_name: str
    keywords: list[str] = field(default_factory=list)
    mapped_keywords: list[dict[str, Any]] = field(default_factory=list)
    evidence_sources: list[dict[str, str]] = field(default_factory=list)
    robots_txt: str = ""
    audit_findings: dict[str, Any] = field(default_factory=dict)
    shared_outputs: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    """Structured output returned by every specialist agent."""

    agent_name: str
    status: str  # completed | failed
    findings: dict[str, Any] = field(default_factory=dict)
    recommendations: list[str] = field(default_factory=list)
    error: str | None = None


class SpecialistAgent(Protocol):
    name: str
    task_type: str

    def run(self, ctx: AgentContext) -> AgentResult:
        ...
