"""Milestone 7 tests: Content Intelligence Engine (Research -> Strategy -> Brief -> Draft -> Review -> Approval)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import socket

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.config import settings
from app.db.base import Base
from app.main import app
from app.models.seo_data import ContentItem
from app.seo_engine.content import run_content_quality_and_factual_checks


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


def _bootstrap(client: TestClient) -> tuple[dict[str, str], dict[str, str], int, int]:
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m7", "name": "M7 Agency", "owner_email": "m7@test.com"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m7-b", "name": "Other M7", "owner_email": "m7b@test.com"},
    ).json()
    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m7", "name": "M7 Client", "email": "c7@test.com"},
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "w-m7", "domain": "growth.example.com"},
    ).json()
    return h1, h2, c1["id"], w1["id"]


def test_full_content_lifecycle_research_to_approval(api_and_db) -> None:
    client, TestingSession = api_and_db
    h1, h2, client_id, website_id = _bootstrap(client)

    # Seed Milestone 6 keywords (one mapped for internal linking, others unmapped)
    client.post(
        f"/api/v1/keywords/websites/{website_id}/map",
        headers=h1,
        json={"term": "technical seo audit", "target_url": "https://growth.example.com/seo-audit"},
    )
    client.post(
        f"/api/v1/keywords/websites/{website_id}/discover",
        headers=h1,
        json={"seeds": ["enterprise seo"]},
    )

    # 1. Discover content opportunities & build editorial calendar
    opps = client.get(f"/api/v1/content/websites/{website_id}/opportunities", headers=h1)
    assert opps.status_code == 200
    assert len(opps.json()["opportunities"]) >= 1

    cal = client.post(f"/api/v1/content/websites/{website_id}/calendar", headers=h1, json={})
    assert cal.status_code == 200
    assert len(cal.json()["calendar"]) >= 1

    # 2. Generate SEO + AEO brief
    brief_res = client.post(
        f"/api/v1/content/websites/{website_id}/brief",
        headers=h1,
        json={
            "topic": "enterprise seo",
            "primary_keyword": "enterprise seo services",
            "content_type": "service_page",
            "intent": "transactional",
        },
    )
    assert brief_res.status_code == 200
    brief = brief_res.json()
    assert len(brief["aeo_faqs"]) == 3
    assert len(brief["internal_link_recommendations"]) == 1

    # 3. Draft content
    draft_res = client.post(
        f"/api/v1/content/websites/{website_id}/draft",
        headers=h1,
        json={"brief": brief, "target_url": "https://growth.example.com/enterprise-seo"},
    )
    assert draft_res.status_code == 201
    content_id = draft_res.json()["content_id"]
    assert draft_res.json()["status"] == "draft"

    # 4. Review content (quality, originality, factual, internal links)
    rev_res = client.post(f"/api/v1/content/{content_id}/review", headers=h1)
    assert rev_res.status_code == 200
    assert rev_res.json()["quality_check"]["passed"] is True

    # 5. Submit for human approval before publishing
    app_res = client.post(f"/api/v1/content/{content_id}/submit-approval", headers=h1)
    assert app_res.status_code == 201
    assert app_res.json()["approval_status"] == "pending"
    assert app_res.json()["content_status"] == "pending_approval"

    # Cross-agency access blocked
    assert client.get(f"/api/v1/content/websites/{website_id}/opportunities", headers=h2).status_code == 404


def test_competitor_structure_quality_flags_and_freshness(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, TestingSession = api_and_db
    h1, _h2, client_id, website_id = _bootstrap(client)

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

    comp = client.post(
        f"/api/v1/content/websites/{website_id}/analyze-competitor",
        headers=h1,
        json={
            "url": "https://competitor.example.com/seo",
            "html": (
                "<html><body><h1>Competitor SEO</h1><h2>Frequently Asked Questions</h2>"
                "<script type='application/ld+json'>{\"@type\":\"FAQPage\"}</script></body></html>"
            ),
        },
    )
    assert comp.status_code == 200
    assert comp.json()["has_faq_section"] is True
    assert comp.json()["schema_json_ld_count"] == 1

    # Quality check flags guaranteed-ranking claims
    bad_qc = run_content_quality_and_factual_checks(
        title="Bad Draft",
        body="We offer 100% guaranteed #1 Google ranking in 7 days with 95% traffic boost.",
    )
    assert bad_qc["passed"] is False
    codes = {i["code"] for i in bad_qc["issues"]}
    assert "UNVERIFIED_GUARANTEE_CLAIM" in codes
    assert "NUMERIC_CLAIMS_REQUIRE_CITATION" in codes

    # Freshness check detects stale/thin items
    with TestingSession() as db:
        db.add(
            ContentItem(
                client_id=client_id,
                website_id=website_id,
                content_type="article",
                title="Old Thin Post",
                body="Short post.",
                status="published",
                created_at=datetime.now(timezone.utc) - timedelta(days=120),
            )
        )
        db.commit()

    fresh = client.get(f"/api/v1/content/websites/{website_id}/freshness", headers=h1)
    assert fresh.status_code == 200
    assert len(fresh.json()["refresh_recommendations"]) == 1
