"""Milestone 8 tests: AEO Engine (evidence traceability, entity/schema, readiness score, sources, Chromium E2E)."""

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

from app.aeo_engine.engine import classify_question, generate_evidence_based_answer
from app.api.deps import get_db
from app.core.config import settings
from app.db.base import Base
from app.main import app
from app.models.seo_data import AeoMetric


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
        json={"external_id": "ag-m8", "name": "M8 Agency", "owner_email": "m8@test.com"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m8-b", "name": "Other M8", "owner_email": "m8b@test.com"},
    ).json()
    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m8", "name": "Solaris Dental", "email": "c8@test.com"},
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "w-m8", "domain": "solarisdental.com"},
    ).json()
    return h1, h2, w1["id"]


def test_question_classification_and_strict_evidence_traceability() -> None:
    assert classify_question("What is Answer Engine Optimization?") == "definition"
    assert classify_question("How does dental bonding work?") == "how_to"
    assert classify_question("How much does teeth whitening cost?") == "pricing"
    assert classify_question("Invisalign vs braces comparison") == "comparison"

    sources = [
        {
            "url": "https://solarisdental.com/implants",
            "title": "Dental Implants Guide",
            "text": "Dental implants are titanium posts surgically placed into the jawbone to support replacement teeth.",
        }
    ]
    supported = generate_evidence_based_answer(
        question="What are dental implants?",
        evidence_sources=sources,
    )
    assert supported["evidence_status"] == "verified_from_source"
    assert supported["answer"] is not None
    assert supported["traceability"]["source_url"] == "https://solarisdental.com/implants"

    unsupported = generate_evidence_based_answer(
        question="What is quantum cryptography?",
        evidence_sources=sources,
    )
    assert unsupported["evidence_status"] == "insufficient_evidence"
    assert unsupported["answer"] is None
    assert unsupported["traceability"] is None


def test_aeo_analyze_sources_and_tenant_isolation(api_and_db) -> None:
    client, TestingSession = api_and_db
    h1, h2, website_id = _bootstrap(client)

    client.post(
        f"/api/v1/keywords/websites/{website_id}/map",
        headers=h1,
        json={"term": "dental implants", "target_url": "https://solarisdental.com/implants"},
    )

    res = client.post(
        f"/api/v1/aeo/websites/{website_id}/analyze",
        headers=h1,
        json={
            "brand_name": "Solaris Dental",
            "evidence_sources": [
                {
                    "url": "https://solarisdental.com/implants",
                    "title": "Implants",
                    "text": (
                        "Solaris Dental provides durable dental implants. "
                        "Dental implants replace missing tooth roots with biocompatible titanium posts. "
                        "Solaris Dental has served patients since 2018."
                    ),
                }
            ],
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["answer_readiness"]["score_type"] == "evidence_based_answer_readiness"
    assert "not a Google or AI-platform ranking score" in data["answer_readiness"]["disclaimer"]
    assert "does not guarantee rich-result" in data["schema_recommendations"]["disclaimer"]
    assert data["schema_recommendations"]["faq_schema"] is not None

    # Source monitoring
    src_res = client.post(
        f"/api/v1/aeo/websites/{website_id}/sources",
        headers=h1,
        json={
            "source_url": "https://healthdir.example.com/solaris-dental",
            "mention_context": "Listed under verified dental clinics",
        },
    )
    assert src_res.status_code == 201
    assert len(client.get(f"/api/v1/aeo/websites/{website_id}/sources", headers=h1).json()["sources"]) == 1

    # Cross-agency access blocked
    assert client.get(f"/api/v1/aeo/websites/{website_id}/metrics", headers=h2).status_code == 404
    assert client.get(f"/api/v1/aeo/websites/{website_id}/sources", headers=h2).status_code == 404

    with TestingSession() as db:
        metric = db.query(AeoMetric).filter_by(website_id=website_id).first()
        assert metric is not None
        assert metric.featured_snippets is None  # Never fabricated


def test_aeo_studio_browser_e2e_in_chromium(api_and_db) -> None:
    client, _TestingSession = api_and_db
    h1, _h2, website_id = _bootstrap(client)

    client.post(
        f"/api/v1/keywords/websites/{website_id}/map",
        headers=h1,
        json={"term": "teeth whitening", "target_url": "https://solarisdental.com/whitening"},
    )
    # Seed a ContentItem so analyze has persisted evidence
    brief = client.post(
        f"/api/v1/content/websites/{website_id}/brief",
        headers=h1,
        json={
            "topic": "teeth whitening",
            "primary_keyword": "teeth whitening",
            "content_type": "service_page",
            "intent": "transactional",
        },
    ).json()
    client.post(
        f"/api/v1/content/websites/{website_id}/draft",
        headers=h1,
        json={"brief": brief, "target_url": "https://solarisdental.com/whitening"},
    )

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
                if "/api/aeo" in url:
                    api_path = "/api/v1" + url.split("/api", 1)[1]
                    resp = client.request(
                        method=route.request.method,
                        url=api_path,
                        headers={**h1, "Content-Type": "application/json"},
                        content=route.request.post_data,
                    )
                    route.fulfill(
                        status=resp.status_code,
                        content_type="application/json",
                        body=json.dumps(resp.json()),
                    )
                else:
                    route.continue_()

            page.route("**/*", _route_api)
            page.goto(f"http://127.0.0.1:{port}/aeo", wait_until="networkidle")
            page.get_by_label("Website ID").fill(str(website_id))
            page.get_by_role("button", name="Run AEO Analysis").click()
            page.get_by_test_id("aeo-results").wait_for(timeout=5000)
            text = page.get_by_test_id("aeo-results").inner_text()
            assert "Answer Readiness Score:" in text
            assert "Evidence-Traceable Answers" in text
            browser.close()

        assert console_errors == []
    finally:
        proc.terminate()
        proc.wait(timeout=5)
