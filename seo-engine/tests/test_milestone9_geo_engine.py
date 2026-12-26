"""Milestone 9 tests: GEO Engine (AI crawler access, repeatable query sets, zero fabrication, Chromium E2E)."""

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

from app.api.deps import get_db
from app.core.config import settings
from app.db.base import Base
from app.geo_engine.engine import inspect_ai_crawler_accessibility
from app.main import app
from app.models.seo_data import GeoMetric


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
        json={"external_id": "ag-m9", "name": "M9 Agency", "owner_email": "m9@test.com"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m9-b", "name": "Other M9", "owner_email": "m9b@test.com"},
    ).json()
    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m9", "name": "CloudNova", "email": "c9@test.com"},
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "w-m9", "domain": "cloudnova.io"},
    ).json()
    return h1, h2, w1["id"]


def test_ai_crawler_accessibility_inspection() -> None:
    robots = """
    User-agent: GPTBot
    Disallow: /

    User-agent: PerplexityBot
    Allow: /
    """
    res = inspect_ai_crawler_accessibility(robots)
    assert res["crawlers"]["GPTBot"] == "disallowed"
    assert res["crawlers"]["PerplexityBot"] == "allowed"
    assert res["crawlers"]["Google-Extended"] == "allowed_or_unspecified"
    assert "does not guarantee" in res["disclaimer"]


def test_geo_analyze_no_fabrication_and_with_observations(api_and_db) -> None:
    client, TestingSession = api_and_db
    h1, h2, website_id = _bootstrap(client)

    # 1. Without recorded observations -> visibility_score and citations_count MUST be None
    no_obs = client.post(
        f"/api/v1/geo/websites/{website_id}/analyze",
        headers=h1,
        json={"query_set": ["best cloud monitoring platform"]},
    )
    assert no_obs.status_code == 201
    for plat in no_obs.json()["platform_visibility"]:
        assert plat["observation_status"] == "no_observations_recorded"
        assert plat["visibility_score"] is None
        assert plat["citations_count"] is None

    # 2. With recorded observations -> measured accurately + citation opportunities extracted
    with_obs = client.post(
        f"/api/v1/geo/websites/{website_id}/analyze",
        headers=h1,
        json={
            "brand_name": "CloudNova",
            "query_set": ["best cloud monitoring", "cloud observability tools"],
            "platforms": ["chatgpt", "perplexity"],
            "recorded_observations": [
                {
                    "platform": "chatgpt",
                    "query": "best cloud monitoring",
                    "response_text": "CloudNova offers real-time cloud monitoring.",
                    "cited_urls": ["https://cloudnova.io/monitoring"],
                },
                {
                    "platform": "perplexity",
                    "query": "cloud observability tools",
                    "response_text": "Popular tools include Datadog and New Relic.",
                    "cited_urls": ["https://g2.com/categories/observability"],
                },
            ],
        },
    )
    assert with_obs.status_code == 201
    by_plat = {p["platform"]: p for p in with_obs.json()["platform_visibility"]}
    assert by_plat["chatgpt"]["visibility_score"] == 50.0
    assert by_plat["chatgpt"]["citations_count"] == 1
    assert by_plat["perplexity"]["visibility_score"] == 0.0
    assert len(with_obs.json()["citation_opportunities"]) == 1
    assert with_obs.json()["citation_opportunities"][0]["source_url"] == "https://g2.com/categories/observability"

    # Cross-agency access blocked
    assert client.get(f"/api/v1/geo/websites/{website_id}/metrics", headers=h2).status_code == 404

    with TestingSession() as db:
        assert db.query(GeoMetric).filter_by(website_id=website_id).count() == 6


def test_geo_studio_browser_e2e_in_chromium(api_and_db) -> None:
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
                if "/api/geo" in url:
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
            page.goto(f"http://127.0.0.1:{port}/geo", wait_until="networkidle")
            page.get_by_label("Website ID").fill(str(website_id))
            page.get_by_role("button", name="Run GEO Analysis").click()
            page.get_by_test_id("geo-results").wait_for(timeout=5000)
            text = page.get_by_test_id("geo-results").inner_text()
            assert "Platform Visibility" in text
            assert "AI Crawler Accessibility" in text
            browser.close()

        assert console_errors == []
    finally:
        proc.terminate()
        proc.wait(timeout=5)
