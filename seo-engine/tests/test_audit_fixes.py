"""Regression tests for seo-engine audit fixes (OAuth callback, dev guards, SSRF, soft-delete, reports)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.config import settings
from app.core.security import decrypt_secret
from app.crawler.spider import crawl_website
from app.db.base import Base
from app.main import app
from app.models.agency import Agency
from app.models.client import Client, Website
from app.models.integration import Integration, OAuthCredential
from app.models.operations import Report
from app.scheduler.orchestration import dispatch_daily_workflows


@pytest.fixture()
def api_and_db(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "APP_ENV", "development")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "g-test-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "g-test-secret")
    monkeypatch.setattr(
        settings,
        "ALLOWED_OAUTH_REDIRECT_URIS",
        "http://localhost:4000/api/live/google/callback,http://localhost:4000/api/connections/callback",
    )

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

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


def _seed_agency_client_site(TestingSession, suffix: str = "1"):
    with TestingSession() as db:
        ag = Agency(external_id=f"ag-fix-{suffix}", name=f"Agency {suffix}", owner_email=f"a{suffix}@test.local")
        db.add(ag)
        db.flush()
        cl = Client(agency_id=ag.id, external_id=f"cl-fix-{suffix}", name=f"Client {suffix}", email=f"c{suffix}@test.local")
        db.add(cl)
        db.flush()
        ws = Website(agency_id=ag.id, client_id=cl.id, external_id=f"ws-fix-{suffix}", domain=f"site{suffix}.example.com")
        db.add(ws)
        db.commit()
        return ag.id, cl.id, ws.id


def test_dev_only_guards_block_prototype_routes_in_production(api_and_db, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = api_and_db
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    monkeypatch.setattr(settings, "APP_ENV", "production")

    checks = [
        ("GET", "/api/v1/automation/live-dashboard", None),
        ("POST", "/api/v1/automation/live-run", {}),
        ("GET", "/api/v1/automation/credentials-status", None),
        ("POST", "/api/v1/automation/credentials", {"values": {"SMTP_HOST": "smtp.test"}}),
        ("POST", "/api/v1/automation/credentials/test-google", None),
        ("GET", "/api/v1/automation/google-oauth/start", None),
        ("GET", "/api/v1/automation/google-oauth/callback?code=fake&state=fake", None),
        ("GET", "/api/v1/automation/google-oauth/status", None),
    ]
    for method, path, body in checks:
        resp = client.request(method, path, headers=internal, json=body)
        assert resp.status_code == 403, f"Expected 403 for {method} {path}, got {resp.status_code}"


def test_local_google_oauth_callback_persists_valid_integration_and_credential(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, TestingSession = api_and_db
    ag_id, cl_id, _ = _seed_agency_client_site(TestingSession, "oauth")
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}

    # Unapproved redirect_uri rejected
    bad = client.get(
        "/api/v1/automation/google-oauth/start?redirect_uri=https://evil.example.com/cb",
        headers=internal,
    )
    assert bad.status_code == 400

    start = client.get("/api/v1/automation/google-oauth/start", headers=internal)
    assert start.status_code == 200
    state = parse_qs(urlparse(start.json()["auth_url"]).query)["state"][0]

    real_client = httpx.Client

    class _MockClient(real_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(
                lambda _req: httpx.Response(
                    200,
                    json={
                        "access_token": "ya29.local-access",
                        "refresh_token": "1//local-refresh",
                        "expires_in": 3600,
                    },
                )
            )
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", _MockClient)
    cb = client.get(f"/api/v1/automation/google-oauth/callback?code=abc&state={state}", headers=internal)
    assert cb.status_code == 200, cb.text
    assert cb.json()["status"] == "connected"
    assert cb.json()["client_id"] == cl_id

    # Reused state rejected
    replay = client.get(f"/api/v1/automation/google-oauth/callback?code=abc&state={state}", headers=internal)
    assert replay.status_code == 400

    with TestingSession() as db:
        integ = db.query(Integration).filter_by(agency_id=ag_id, client_id=cl_id).one()
        cred = db.query(OAuthCredential).filter_by(integration_id=integ.id).one()
        assert cred.client_id == cl_id
        assert cred.provider == "google_business_profile"
        assert cred.token_expiry is not None
        assert decrypt_secret(cred.access_token_encrypted) == "ya29.local-access"
        assert decrypt_secret(cred.refresh_token_encrypted) == "1//local-refresh"

    status_resp = client.get("/api/v1/automation/google-oauth/status", headers=internal)
    assert status_resp.status_code == 200
    assert status_resp.json()["authorized"] is True
    assert "google_business_profile" in status_resp.json()["connected_providers"]


def test_save_credentials_rejects_newline_injection(api_and_db) -> None:
    client, _ = api_and_db
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    resp = client.post(
        "/api/v1/automation/credentials",
        headers=internal,
        json={"values": {"SMTP_HOST": "smtp.test\nEVIL_KEY=1"}},
    )
    assert resp.status_code == 400


def test_dispatch_skips_soft_deleted_clients_and_websites(api_and_db) -> None:
    _, TestingSession = api_and_db
    with TestingSession() as db:
        ag = Agency(external_id="ag-del", name="Del Agency", owner_email="d@test.local")
        db.add(ag)
        db.flush()
        c_del = Client(
            agency_id=ag.id,
            external_id="cl-del",
            name="Deleted Client",
            email="del@test.local",
            is_active=True,
            deleted_at=datetime.now(timezone.utc),
        )
        c_ok = Client(
            agency_id=ag.id,
            external_id="cl-ok",
            name="Active Client",
            email="ok@test.local",
            is_active=True,
        )
        db.add_all([c_del, c_ok])
        db.flush()
        db.add_all([
            Website(agency_id=ag.id, client_id=c_del.id, external_id="ws-cdel", domain="cdel.example.com", is_active=True),
            Website(
                agency_id=ag.id,
                client_id=c_ok.id,
                external_id="ws-wdel",
                domain="wdel.example.com",
                is_active=True,
                deleted_at=datetime.now(timezone.utc),
            ),
            Website(agency_id=ag.id, client_id=c_ok.id, external_id="ws-ok", domain="ok.example.com", is_active=True),
        ])
        db.commit()

        summary = dispatch_daily_workflows(db, dispatch_fn=lambda rid: f"t-{rid}", run_date=date(2026, 12, 26))
        assert summary["queued_count"] == 1


def test_reports_generate_enforces_tenant_isolation_and_persists_real_report(api_and_db) -> None:
    client, TestingSession = api_and_db
    ag1, c1, w1 = _seed_agency_client_site(TestingSession, "r1")
    ag2, _, _ = _seed_agency_client_site(TestingSession, "r2")
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}

    # Cross-agency denied
    denied = client.post(
        "/api/v1/reports/generate",
        headers={**internal, "X-Agency-Id": str(ag2), "X-User-Role": "agency_owner"},
        json={"client_id": c1, "website_id": w1, "run_date": "2026-12-26"},
    )
    assert denied.status_code == 403

    # Same agency creates a real persisted report
    ok = client.post(
        "/api/v1/reports/generate",
        headers={**internal, "X-Agency-Id": str(ag1), "X-User-Role": "agency_owner"},
        json={"client_id": c1, "website_id": w1, "run_date": "2026-12-26"},
    )
    assert ok.status_code == 201
    assert ok.json()["report"]["report_type"] == "client_daily"
    assert ok.json()["report"]["summary"]["pending"] == 1  # Honest pending status, never fabricated completed

    with TestingSession() as db:
        assert db.query(Report).filter_by(id=ok.json()["reportId"]).count() == 1


def test_crawl_sitemap_blocks_ssrf_and_fetches_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, _port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

    hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        hits.append(url)
        if url.endswith("/robots.txt"):
            return httpx.Response(
                200,
                text=(
                    "User-agent: *\nAllow: /\n"
                    "Sitemap: http://169.254.169.254/latest/meta-data/\n"
                    "Sitemap: https://public.example/sitemap.xml\n"
                ),
            )
        if url == "https://public.example/sitemap.xml":
            return httpx.Response(
                200,
                text='<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://public.example/about</loc></url></urlset>',
            )
        return httpx.Response(200, text="<html><head><title>Home</title></head><body>Hi</body></html>")

    real_client = httpx.Client

    class _MockClient(real_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", _MockClient)
    result = crawl_website("https://public.example/", max_pages=1)
    assert all("169.254.169.254" not in u for u in hits)
    assert hits.count("https://public.example/sitemap.xml") == 1
    assert "https://public.example/about" in result["sitemap_page_urls"]
