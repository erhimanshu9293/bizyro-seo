"""Milestone 13 tests: Zero-human-interaction daily autonomous SEO loop (10 AM -> 6 PM -> 6:30 PM IST)."""

from __future__ import annotations

from datetime import date
import smtplib
from typing import Any

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.agents.base import AgentContext, AgentResult
from app.agents.orchestrator import run_seo_manager_orchestration
from app.api.deps import get_db
from app.core.config import settings
from app.db.base import Base
from app.main import app
from app.models.operations import Notification, Report
from app.models.workflow import WorkflowRun
from app.scheduler.orchestration import reconcile_pending_and_failed
from app.scheduler.tasks.report_tasks import generate_and_dispatch_630pm_reports
from app.scheduler.tasks.seo_tasks import run_10am_kickoff_and_morning_report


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


def _bootstrap_tenants(client: TestClient) -> dict[str, Any]:
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m13-1", "name": "Bizyro Agency", "owner_email": "owner@bizyro.test"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m13-2", "name": "Other Agency", "owner_email": "other@agency.test"},
    ).json()

    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m13-1", "name": "Client Alpha", "email": "alpha@client.test"},
    ).json()
    c2 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m13-2", "name": "Client Beta", "email": "beta@client.test"},
    ).json()
    c3 = client.post(
        "/api/v1/clients",
        headers=h2,
        json={"external_id": "c-m13-3", "name": "Client Gamma", "email": "gamma@other.test"},
    ).json()

    w1_resp = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "w-m13-1", "domain": "alpha.example.com"},
    )
    assert w1_resp.status_code in (200, 201), w1_resp.text
    w1 = w1_resp.json()

    w2_resp = client.post(
        f"/api/v1/clients/{c2['id']}/websites",
        headers=h1,
        json={"external_id": "w-m13-2", "domain": "beta.example.com"},
    )
    assert w2_resp.status_code in (200, 201), w2_resp.text
    w2 = w2_resp.json()

    w3_resp = client.post(
        f"/api/v1/clients/{c3['id']}/websites",
        headers=h2,
        json={"external_id": "w-m13-3", "domain": "gamma.example.com"},
    )
    assert w3_resp.status_code in (200, 201), w3_resp.text
    w3 = w3_resp.json()

    return {
        "a1": a1,
        "a2": a2,
        "h1": h1,
        "h2": h2,
        "c1": c1,
        "c2": c2,
        "c3": c3,
        "w1": w1,
        "w2": w2,
        "w3": w3,
    }


def test_autonomous_daily_loop_10am_to_630pm_with_tenant_isolation(
    api_and_db,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, TestingSession = api_and_db
    data = _bootstrap_tenants(client)
    target_date = date(2026, 12, 26)

    sent_emails: list[str] = []
    sent_whatsapps: list[dict[str, Any]] = []

    class _DummySMTP:
        def __init__(self, host: str, port: int, timeout: int = 15) -> None:
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self) -> None:
            return None

        def login(self, user: str, password: str) -> None:
            return None

        def send_message(self, msg) -> None:
            sent_emails.append(f"{msg['To']}|{msg['Subject']}")

    class _DummyResponse:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

    class _DummyHttpxClient:
        def __init__(self, timeout: int = 15) -> None:
            self.timeout = timeout

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url: str, headers: dict, json: dict):
            sent_whatsapps.append({"url": url, "headers": headers, "json": json})
            return _DummyResponse()

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.bizyro.test")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USER", "bot@bizyro.test")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "secret")
    monkeypatch.setattr(settings, "MSGGO_API_URL", "https://msggo.test/v1/send")
    monkeypatch.setattr(settings, "MSGGO_API_KEY", "msggo-key")
    monkeypatch.setattr(settings, "OWNER_WHATSAPP_TO", "+919999999999")
    monkeypatch.setattr(smtplib, "SMTP", _DummySMTP)
    monkeypatch.setattr(httpx, "Client", _DummyHttpxClient)

    dispatched_runs: list[int] = []

    def _ok_agent(ctx: AgentContext) -> AgentResult:
        return AgentResult(
            agent_name=ctx.agent_name,
            status="completed",
            summary=f"Completed {ctx.agent_name} for {ctx.website_url}",
            findings=[{"issue": f"Checked {ctx.agent_name}", "severity": "info"}],
            recommendations=[{"action": f"Keep {ctx.agent_name} healthy"}],
        )

    all_agent_names = [
        "website_audit",
        "technical_seo",
        "keyword_research",
        "competitor_research",
        "on_page_seo",
        "content_research",
        "aeo",
        "geo",
        "reporting",
    ]
    overrides = {name: _ok_agent for name in all_agent_names}

    with TestingSession() as db:
        # 1. 10:00 AM IST Kickoff + Morning Work Plan
        kickoff = run_10am_kickoff_and_morning_report(
            db,
            dispatch_fn=lambda run_id: dispatched_runs.append(run_id) or f"celery-{run_id}",
            run_date=target_date,
        )
        assert kickoff["queued_count"] == 3
        assert kickoff["morning_reports_sent"] == 2
        assert len(dispatched_runs) == 3

        morning_reports = db.execute(
            select(Report).where(
                Report.report_type == "morning_plan",
                Report.report_date == target_date,
            )
        ).scalars().all()
        assert len(morning_reports) == 2

        # 2. Execute Website 1 autonomously via 9-agent orchestrator; leave Website 2 & 3 incomplete
        orch = run_seo_manager_orchestration(
            db,
            website_id=data["w1"]["id"],
            run_date=target_date,
        )
        assert orch["status"] == "completed"

        # 3. 6:00 PM IST Reconciliation — incomplete runs become pending, never completed
        rec = reconcile_pending_and_failed(db, run_date=target_date)
        assert rec["pending"] == 2

        w1_run = db.execute(
            select(WorkflowRun).where(
                WorkflowRun.website_id == data["w1"]["id"],
                WorkflowRun.run_date == target_date,
            )
        ).scalar_one()
        w2_run = db.execute(
            select(WorkflowRun).where(
                WorkflowRun.website_id == data["w2"]["id"],
                WorkflowRun.run_date == target_date,
            )
        ).scalar_one()
        assert w1_run.status == "completed"
        assert w2_run.status == "pending"

        # 4. 6:30 PM IST Owner & Client Reports + Notifications
        evening = generate_and_dispatch_630pm_reports(db, run_date=target_date)
        assert evening["owner_reports"] == 2
        assert evening["client_reports"] == 3

        owner_report_a1 = db.execute(
            select(Report).where(
                Report.agency_id == data["a1"]["id"],
                Report.client_id.is_(None),
                Report.report_type == "owner_daily",
                Report.report_date == target_date,
            )
        ).scalar_one()
        payload_a1 = owner_report_a1.payload_json
        assert payload_a1["totals"]["completed"] == 1
        assert payload_a1["totals"]["pending"] == 1
        assert payload_a1["totals"]["failed"] == 0

        c1_report = db.execute(
            select(Report).where(
                Report.client_id == data["c1"]["id"],
                Report.report_type == "client_daily",
                Report.report_date == target_date,
            )
        ).scalar_one()
        assert c1_report.payload_json["client_name"] == "Client Alpha"
        assert len(c1_report.payload_json["websites"]) == 1
        assert c1_report.payload_json["websites"][0]["status"] == "completed"

        c2_report = db.execute(
            select(Report).where(
                Report.client_id == data["c2"]["id"],
                Report.report_type == "client_daily",
                Report.report_date == target_date,
            )
        ).scalar_one()
        assert c2_report.payload_json["client_name"] == "Client Beta"
        assert c2_report.payload_json["websites"][0]["status"] == "pending"

        notifs = db.execute(select(Notification)).scalars().all()
        assert len(notifs) > 0
        assert all(n.status == "sent" for n in notifs)
        assert len(sent_emails) >= 7  # 2 morning + 2 owner + 3 client
        assert len(sent_whatsapps) >= 4  # 2 morning + 2 owner

    # 5. API & Strict Tenant Isolation Checks
    ag_resp = client.get(
        f"/api/v1/reports/agencies/daily?run_date={target_date.isoformat()}",
        headers=data["h1"],
    )
    assert ag_resp.status_code == 200
    types = {r["report_type"] for r in ag_resp.json()["reports"]}
    assert types == {"morning_plan", "owner_daily"}

    cl_resp = client.get(
        f"/api/v1/reports/clients/{data['c1']['id']}/daily?run_date={target_date.isoformat()}",
        headers=data["h1"],
    )
    assert cl_resp.status_code == 200
    assert len(cl_resp.json()["reports"]) == 1

    # Cross-agency access must be denied
    cross_resp = client.get(
        f"/api/v1/reports/clients/{data['c1']['id']}/daily?run_date={target_date.isoformat()}",
        headers=data["h2"],
    )
    assert cross_resp.status_code in (403, 404)
