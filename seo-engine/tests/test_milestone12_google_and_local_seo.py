"""Milestone 12 tests: Google GSC/GA4/PageSpeed integrations and Bizyro Technologies Local SEO/GBP audit."""

from __future__ import annotations

import socket

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.config import settings
from app.core.security import encrypt_secret
from app.db.base import Base
from app.main import app
from app.models.integration import Integration, OAuthCredential
from app.models.seo_data import AuditResult, SeoMetric


@pytest.fixture()
def api_and_db(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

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


_REAL_HTTPX_CLIENT = httpx.Client


def _mock_httpx(handler):
    class _PatchedClient(_REAL_HTTPX_CLIENT):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    return _PatchedClient


def _bootstrap_bizyro_pilot(client: TestClient) -> tuple[dict[str, str], dict[str, str], int, int]:
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m12", "name": "Bizyro Agency", "owner_email": "ops@bizyrotech.com"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m12-b", "name": "Other M12", "owner_email": "other@test.com"},
    ).json()
    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={
            "external_id": "bizyro-pilot",
            "name": "Bizyro Technologies Pvt. Ltd.",
            "email": "info@bizyrotech.com",
        },
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "bizyro-web", "domain": "bizyrotech.com"},
    ).json()
    return h1, h2, c1["id"], w1["id"]


def test_gsc_ga4_and_pagespeed_integrations(api_and_db, monkeypatch: pytest.MonkeyPatch) -> None:
    client, TestingSession = api_and_db
    h1, h2, client_id, website_id = _bootstrap_bizyro_pilot(client)
    agency_id = int(h1["X-Agency-Id"])

    with TestingSession() as db:
        for provider in ("google_search_console", "google_analytics_4"):
            integ = Integration(
                agency_id=agency_id,
                client_id=client_id,
                website_id=website_id,
                provider=provider,
                status="connected",
            )
            db.add(integ)
            db.flush()
            db.add(
                OAuthCredential(
                    integration_id=integ.id,
                    client_id=client_id,
                    provider=provider,
                    access_token_encrypted=encrypt_secret(f"tok_{provider}"),
                )
            )
        db.commit()

    def google_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "searchAnalytics/query" in url:
            return httpx.Response(
                200,
                json={
                    "rows": [
                        {"keys": ["bizyro technologies"], "clicks": 120, "impressions": 1500, "position": 2.4},
                        {"keys": ["ai seo automation"], "clicks": 35, "impressions": 800, "position": 8.6},
                    ]
                },
            )
        if ":runReport" in url:
            return httpx.Response(200, json={"rows": [{"metricValues": [{"value": "450"}]}]})
        if "runPagespeed" in url:
            return httpx.Response(
                200,
                json={
                    "lighthouseResult": {
                        "categories": {"performance": {"score": 0.92}},
                        "audits": {
                            "largest-contentful-paint": {"numericValue": 1850.0},
                            "cumulative-layout-shift": {"numericValue": 0.04},
                            "interaction-to-next-paint": {"numericValue": 110.0},
                        },
                    }
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "Client", _mock_httpx(google_handler))

    gsc = client.post(f"/api/v1/google/websites/{website_id}/sync-gsc", headers=h1, json={})
    assert gsc.status_code == 201
    assert gsc.json()["clicks"] == 155
    assert gsc.json()["impressions"] == 2300

    ga4 = client.post(
        f"/api/v1/google/websites/{website_id}/sync-ga4",
        headers=h1,
        json={"property_id": "123456789"},
    )
    assert ga4.status_code == 200
    assert ga4.json()["property_id"] == "123456789"

    psi = client.post(f"/api/v1/google/websites/{website_id}/pagespeed", headers=h1, json={})
    assert psi.status_code == 200
    assert psi.json()["performance_score"] == 92.0
    assert psi.json()["lcp_ms"] == 1850.0

    # Cross-agency blocked
    assert client.post(f"/api/v1/google/websites/{website_id}/pagespeed", headers=h2, json={}).status_code == 404

    with TestingSession() as db:
        assert db.query(SeoMetric).filter_by(website_id=website_id).count() == 1


def test_bizyro_technologies_pilot_local_seo_and_gbp_audit(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test read-only Local SEO & GBP audit for Bizyro Technologies Pvt. Ltd. (https://bizyrotech.com/)."""
    client, TestingSession = api_and_db
    h1, h2, client_id, website_id = _bootstrap_bizyro_pilot(client)
    agency_id = int(h1["X-Agency-Id"])

    with TestingSession() as db:
        integ = Integration(
            agency_id=agency_id,
            client_id=client_id,
            website_id=website_id,
            provider="google_business_profile",
            status="connected",
        )
        db.add(integ)
        db.flush()
        db.add(
            OAuthCredential(
                integration_id=integ.id,
                client_id=client_id,
                provider="google_business_profile",
                access_token_encrypted=encrypt_secret("tok_gbp"),
            )
        )
        db.commit()

    def gbp_and_site_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "mybusinessbusinessinformation.googleapis.com" in url:
            return httpx.Response(
                200,
                json={
                    "name": "locations/987654321",
                    "title": "Bizyro Technologies Pvt. Ltd.",
                    "categories": {
                        "primaryCategory": {"displayName": "Software company"},
                        "additionalCategories": [{"displayName": "Internet marketing service"}],
                    },
                    "profile": {"description": "AI-driven software and SEO automation engineering."},
                    "serviceItems": [{"freeFormServiceItem": {"label": {"displayName": "AI SEO Automation"}}}],
                },
            )
        if "bizyrotech.com" in url:
            return httpx.Response(
                200,
                text=(
                    "<html><head><title>Bizyro Technologies Pvt. Ltd.</title>"
                    "<script type='application/ld+json'>{\"@type\":\"Organization\",\"name\":\"Bizyro Technologies Pvt. Ltd.\"}</script>"
                    "</head><body><h1>Bizyro Technologies Pvt. Ltd.</h1></body></html>"
                ),
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "Client", _mock_httpx(gbp_and_site_handler))

    res = client.post(
        f"/api/v1/local-seo/websites/{website_id}/audit",
        headers=h1,
        json={
            "business_name": "Bizyro Technologies Pvt. Ltd.",
            "website_url": "https://bizyrotech.com/",
            "gbp_location_name": "locations/987654321",
            "city_or_region": "India",
            "reviews": [
                {"author": "Rohan S.", "rating": 5, "reply": None},
                {"author": "Anita K.", "rating": 5, "reply": "Thank you!"},
            ],
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["mode"] == "read_only_audit"
    assert data["gbp_data_source"] == "live_gbp_api"
    assert data["website_consistency"]["brand_name_found_on_site"] is True
    assert data["website_consistency"]["has_local_or_org_schema"] is True
    assert data["reviews_audit"]["unanswered_count"] == 1
    assert data["reviews_audit"]["reply_drafts"][0]["auto_sent"] is False
    assert len(data["local_keywords"]) >= 1
    assert all(k["search_volume"] is None for k in data["local_keywords"])

    # Cross-agency blocked
    assert client.post(f"/api/v1/local-seo/websites/{website_id}/audit", headers=h2, json={}).status_code == 404

    with TestingSession() as db:
        assert db.query(AuditResult).filter_by(website_id=website_id).count() == 1
