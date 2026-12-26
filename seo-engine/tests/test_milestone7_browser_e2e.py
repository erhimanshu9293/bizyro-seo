"""Browser E2E verification for Milestone 7 Content Studio (/content) in real headless Chromium."""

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
from app.main import app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_content_studio_complete_workflow_in_chromium() -> None:
    """Start Next.js production server and drive the full Content Studio workflow in Chromium."""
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
    api_client = TestClient(app)

    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = api_client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-e2e", "name": "E2E Agency", "owner_email": "e2e@test.com"},
    ).json()
    headers = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    c1 = api_client.post(
        "/api/v1/clients",
        headers=headers,
        json={"external_id": "c-e2e", "name": "E2E Client", "email": "ce2e@test.com"},
    ).json()
    w1 = api_client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=headers,
        json={"external_id": "w-e2e", "domain": "e2e.example.com"},
    ).json()
    api_client.post(
        f"/api/v1/keywords/websites/{w1['id']}/discover",
        headers=headers,
        json={"seeds": ["technical seo"]},
    )

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    port = _free_port()
    proc = subprocess.Popen(
        ["npx", "next", "start", "-p", str(port), "-H", "127.0.0.1"],
        cwd=str(frontend_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    # Wait for Next.js server to listen
    for _ in range(30):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.3)

    console_errors: list[str] = []
    page_errors: list[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            def _route_api(route):
                url = route.request.url
                if "/api/content" in url:
                    api_path = "/api/v1" + url.split("/api", 1)[1]
                    body = route.request.post_data
                    resp = api_client.request(
                        method=route.request.method,
                        url=api_path,
                        headers={**headers, "Content-Type": "application/json"},
                        content=body,
                    )
                    route.fulfill(
                        status=resp.status_code,
                        content_type="application/json",
                        body=json.dumps(resp.json()),
                    )
                else:
                    route.continue_()

            page.route("**/*", _route_api)
            page.goto(f"http://127.0.0.1:{port}/content", wait_until="networkidle")

            page.get_by_label("Website ID").fill(str(w1["id"]))
            page.get_by_role("button", name="Discover Opportunities").click()
            page.get_by_role("button", name="Generate Brief").first.wait_for(timeout=5000)

            page.get_by_role("button", name="Generate Calendar").click()
            page.get_by_test_id("calendar-count").wait_for(timeout=5000)

            page.get_by_role("button", name="Generate Brief").first.click()
            page.get_by_test_id("brief-panel").wait_for(timeout=5000)

            page.get_by_role("button", name="Create Draft").click()
            page.get_by_test_id("draft-panel").wait_for(timeout=5000)

            page.get_by_role("button", name="Run Quality Review").click()
            page.get_by_test_id("review-result").wait_for(timeout=5000)
            assert "in_review" in page.get_by_test_id("review-result").inner_text()

            page.get_by_role("button", name="Submit for Approval").click()
            page.get_by_test_id("approval-result").wait_for(timeout=5000)
            assert "pending" in page.get_by_test_id("approval-result").inner_text()

            browser.close()

        assert console_errors == []
        assert page_errors == []
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        app.dependency_overrides.clear()
