"""Milestone 10 tests: Main SEO Manager & Specialist Agent orchestration, DAG dependencies, Chromium E2E."""

from __future__ import annotations

import json
from pathlib import Path
import socket
import subprocess
import time

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agents.base import AgentContext, AgentResult
from app.agents.orchestrator import (
    retry_failed_tasks_in_run,
    run_seo_manager_orchestration,
)
from app.api.deps import get_db
from app.core.config import settings
from app.db.base import Base
from app.main import app
from app.models.workflow import ExecutionLog, WorkflowRun


@pytest.fixture()
def api_and_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_db():
        with TestingSession() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    try:
        yield TestClient(app), TestingSession
    finally:
        app.dependency_overrides.clear()


def _bootstrap(client: TestClient) -> tuple[dict[str, str], dict[str, str], int]:
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m10", "name": "M10 Agency", "owner_email": "m10@test.com"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m10-b", "name": "Other M10", "owner_email": "m10b@test.com"},
    ).json()
    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m10", "name": "Apex SaaS", "email": "c10@test.com"},
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "w-m10", "domain": "apexsaas.io"},
    ).json()
    return h1, h2, w1["id"]


def test_seo_manager_orchestrates_all_three_engines_and_persists_history(api_and_db) -> None:
    client, TestingSession = api_and_db
    h1, h2, website_id = _bootstrap(client)

    client.post(
        f"/api/v1/keywords/websites/{website_id}/map",
        headers=h1,
        json={"term": "b2b saas analytics", "target_url": "https://apexsaas.io/analytics"},
    )

    run_res = client.post(
        f"/api/v1/agents/websites/{website_id}/run",
        headers=h1,
        json={"robots_txt": "User-agent: GPTBot\nAllow: /\n"},
    )
    assert run_res.status_code == 201
    data = run_res.json()
    assert data["status"] == "completed"
    assert len(data["tasks"]) == 16
    assert all(t["status"] == "completed" for t in data["tasks"])

    by_agent = {t["agent_name"]: t for t in data["tasks"]}
    assert by_agent["verification_agent"]["result"]["findings"]["mutations_applied"] == 0
    assert by_agent["reporting_agent"]["result"]["findings"]["geo_observation_status"] == "no_observations_recorded"
    assert "schema_agent" in by_agent
    assert "agentic_readiness_agent" in by_agent
    assert "local_seo_agent" in by_agent
    assert "drift_monitor_agent" in by_agent
    assert "sitemap_agent" in by_agent
    assert "performance_agent" in by_agent
    assert "backlinks_agent" in by_agent

    details = client.get(
        f"/api/v1/agents/websites/{website_id}/runs/{data['workflow_run_id']}",
        headers=h1,
    )
    assert details.status_code == 200
    assert len(details.json()["logs"]) >= 10

    # Cross-agency access blocked (including SSE event stream)
    assert (
        client.get(
            f"/api/v1/agents/websites/{website_id}/runs/{data['workflow_run_id']}",
            headers=h2,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/agents/websites/{website_id}/runs/{data['workflow_run_id']}/events",
            headers=h2,
        ).status_code
        == 404
    )

    sse_res = client.get(
        f"/api/v1/agents/websites/{website_id}/runs/{data['workflow_run_id']}/events",
        headers=h1,
    )
    assert sse_res.status_code == 200
    assert "event: agent_log" in sse_res.text
    assert "event: run_status" in sse_res.text

    with TestingSession() as db:
        assert db.query(WorkflowRun).filter_by(id=data["workflow_run_id"]).count() == 1
        assert db.query(ExecutionLog).filter_by(workflow_run_id=data["workflow_run_id"]).count() >= 10


def test_agent_dependency_failure_blocks_downstream_only(api_and_db) -> None:
    """When website_audit_agent fails, its dependents are blocked while independent SEO/AEO/GEO branches complete."""
    client, TestingSession = api_and_db
    h1, _h2, website_id = _bootstrap(client)

    class _FailingAuditAgent:
        name = "website_audit_agent"
        task_type = "audit"

        def run(self, _ctx: AgentContext) -> AgentResult:
            raise RuntimeError("Audit storage unavailable")

    with TestingSession() as db:
        result = run_seo_manager_orchestration(
            db,
            website_id=website_id,
            agent_overrides={"website_audit_agent": _FailingAuditAgent()},
        )

    assert result["status"] == "failed"
    by_agent = {t["agent_name"]: t for t in result["tasks"]}
    assert by_agent["website_audit_agent"]["status"] == "failed"
    assert by_agent["technical_seo_agent"]["status"] == "blocked"
    assert by_agent["schema_agent"]["status"] == "blocked"
    assert by_agent["verification_agent"]["status"] == "blocked"
    assert by_agent["reporting_agent"]["status"] == "blocked"

    # Independent branches still executed and completed
    assert by_agent["keyword_research_agent"]["status"] == "completed"
    assert by_agent["content_research_agent"]["status"] == "completed"
    assert by_agent["aeo_agent"]["status"] == "completed"
    assert by_agent["geo_agent"]["status"] == "completed"


def test_parallel_wave_execution_timestamps_and_selective_retry(api_and_db) -> None:
    """Verify independent agents run concurrently with overlapping timestamps and retry skips completed work."""
    from datetime import datetime

    client, TestingSession = api_and_db
    _h1, _h2, website_id = _bootstrap(client)

    kw_calls = 0

    class _SlowAuditAgent:
        name = "website_audit_agent"
        task_type = "audit"

        def run(self, ctx: AgentContext) -> AgentResult:
            time.sleep(0.15)
            ctx.shared_outputs["audit"] = {"issues": []}
            return AgentResult(agent_name=self.name, status="completed", findings={"issues": []})

    class _SlowKeywordAgent:
        name = "keyword_research_agent"
        task_type = "keyword_intelligence"

        def run(self, _ctx: AgentContext) -> AgentResult:
            nonlocal kw_calls
            kw_calls += 1
            time.sleep(0.15)
            return AgentResult(agent_name=self.name, status="completed", findings={"keywords_analyzed": 0})

    with TestingSession() as db:
        t0 = time.monotonic()
        res = run_seo_manager_orchestration(
            db,
            website_id=website_id,
            agent_overrides={
                "website_audit_agent": _SlowAuditAgent(),
                "keyword_research_agent": _SlowKeywordAgent(),
            },
        )
        wave_elapsed = time.monotonic() - t0

    by_agent = {t["agent_name"]: t for t in res["tasks"]}
    audit_start = datetime.fromisoformat(by_agent["website_audit_agent"]["result"]["started_at"])
    audit_end = datetime.fromisoformat(by_agent["website_audit_agent"]["result"]["completed_at"])
    kw_start = datetime.fromisoformat(by_agent["keyword_research_agent"]["result"]["started_at"])
    kw_end = datetime.fromisoformat(by_agent["keyword_research_agent"]["result"]["completed_at"])
    tech_start = datetime.fromisoformat(by_agent["technical_seo_agent"]["result"]["started_at"])

    # Overlapping intervals prove genuine parallel execution in Wave 1
    assert max(audit_start, kw_start) < min(audit_end, kw_end)
    assert wave_elapsed < 0.28
    # Dependent technical_seo_agent waited for website_audit_agent
    assert tech_start >= audit_end

    # Now test selective retry without duplicating completed work
    class _FailOnceAudit:
        name = "website_audit_agent"
        task_type = "audit"

        def run(self, _ctx: AgentContext) -> AgentResult:
            raise RuntimeError("Transient failure")

    kw_calls_retry = 0

    class _CountingKw:
        name = "keyword_research_agent"
        task_type = "keyword_intelligence"

        def run(self, _ctx: AgentContext) -> AgentResult:
            nonlocal kw_calls_retry
            kw_calls_retry += 1
            return AgentResult(agent_name=self.name, status="completed", findings={})

    with TestingSession() as db:
        # Use a different run_date so we don't collide with the first run
        from datetime import date

        failed_run = run_seo_manager_orchestration(
            db,
            website_id=website_id,
            run_date=date(2026, 12, 27),
            agent_overrides={
                "website_audit_agent": _FailOnceAudit(),
                "keyword_research_agent": _CountingKw(),
            },
        )
        assert failed_run["status"] == "failed"
        assert kw_calls_retry == 1

        retried = retry_failed_tasks_in_run(
            db,
            workflow_run_id=failed_run["workflow_run_id"],
            agent_overrides={"keyword_research_agent": _CountingKw()},
        )
        assert retried["status"] == "completed"
        # Completed keyword_research_agent was NOT re-run on retry
        assert kw_calls_retry == 1
        assert "keyword_research_agent" not in retried["retried_agents"]
        assert "website_audit_agent" in retried["retried_agents"]


def test_agents_ui_browser_e2e_in_chromium(api_and_db) -> None:
    client, _ = api_and_db
    h1, _h2, website_id = _bootstrap(client)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    proc = subprocess.Popen(
        ["npx", "next", "start", "-p", str(port), "-H", "127.0.0.1"],
        cwd=str(frontend_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    for _ in range(30):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.3)

    console_errors: list[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

            def _route_api(route):
                url = route.request.url
                if "/api/agents" in url:
                    api_path = "/api/v1" + url.split("/api", 1)[1]
                    resp = client.request(
                        method=route.request.method,
                        url=api_path,
                        headers={**h1, "Content-Type": "application/json"},
                        content=route.request.post_data,
                    )
                    route.fulfill(
                        status=resp.status_code,
                        content_type=resp.headers.get("content-type", "application/json"),
                        body=resp.text,
                    )
                else:
                    route.continue_()

            page.route("**/*", _route_api)
            page.goto(f"http://127.0.0.1:{port}/agents", wait_until="networkidle")
            page.get_by_label("Website ID").fill(str(website_id))
            page.get_by_role("button", name="Start AI Workflow").click()
            page.get_by_test_id("agent-orchestration-results").wait_for(timeout=5000)
            page.get_by_test_id("live-sse-events").wait_for(timeout=5000)
            text = page.get_by_test_id("agent-orchestration-results").inner_text()
            assert "Specialist Agents (16)" in text
            assert "reporting_agent" in text
            assert "Execution History" in text
            assert "Live SSE Events" in text
            browser.close()

        assert console_errors == []
    finally:
        proc.terminate()
        proc.wait(timeout=5)
