"""Milestone 6 tests: Keyword discovery, intent, clustering, competitor gaps, no fabricated metrics."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.config import settings
from app.db.base import Base
from app.main import app
from app.models.seo_data import Competitor, Keyword
from app.seo_engine.keywords import classify_search_intent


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


def _bootstrap_website(client: TestClient) -> tuple[dict[str, str], dict[str, str], int]:
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m6", "name": "M6 Agency", "owner_email": "m6@test.com"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m6-b", "name": "Other M6", "owner_email": "m6b@test.com"},
    ).json()
    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m6", "name": "M6 Client", "email": "c6@test.com"},
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "w-m6", "domain": "dentalcare.example.com"},
    ).json()
    return h1, h2, w1["id"]


def test_intent_classification() -> None:
    assert classify_search_intent("dental implant pricing") == "transactional"
    assert classify_search_intent("best dental crm software") == "commercial"
    assert classify_search_intent("patient portal login") == "navigational"
    assert classify_search_intent("what causes tooth sensitivity") == "informational"


def test_keyword_discovery_local_clustering_and_no_fabricated_metrics(api_and_db) -> None:
    client, TestingSession = api_and_db
    h1, h2, website_id = _bootstrap_website(client)

    res = client.post(
        f"/api/v1/keywords/websites/{website_id}/discover",
        headers=h1,
        json={
            "seeds": ["dental implants"],
            "locations": ["Mumbai"],
            "provider_metrics": [
                {
                    "term": "dental implants",
                    "search_volume": 2400,
                    "difficulty": 45.0,
                    "data_source": "provider:google_ads",
                }
            ],
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["keywords_count"] >= 7
    assert len(data["clusters"]) >= 1

    by_term = {k["term"]: k for k in data["keywords"]}
    # External provider metrics preserved with explicit source
    assert by_term["dental implants"]["search_volume"] == 2400
    assert by_term["dental implants"]["data_source"] == "provider:google_ads"
    assert by_term["dental implants"]["metrics_verified"] is True

    # Local & expanded keywords without external provider MUST NOT fabricate volume/difficulty
    local_kw = by_term["dental implants in mumbai"]
    assert local_kw["search_volume"] is None
    assert local_kw["difficulty"] is None
    assert local_kw["data_source"] == "local_keyword_generator"
    assert local_kw["metrics_verified"] is False

    # Cross-agency access blocked
    assert client.get(f"/api/v1/keywords/websites/{website_id}", headers=h2).status_code == 404

    with TestingSession() as db:
        assert db.query(Keyword).filter_by(website_id=website_id).count() == data["keywords_count"]


def test_keyword_mapping_cannibalization_and_competitor_gaps(api_and_db) -> None:
    client, TestingSession = api_and_db
    h1, _h2, website_id = _bootstrap_website(client)

    # Map same keyword to two different URLs -> cannibalization warning
    client.post(
        f"/api/v1/keywords/websites/{website_id}/map",
        headers=h1,
        json={"term": "teeth whitening", "target_url": "https://dentalcare.example.com/whitening"},
    )
    m2 = client.post(
        f"/api/v1/keywords/websites/{website_id}/map",
        headers=h1,
        json={"term": "teeth whitening", "target_url": "https://dentalcare.example.com/blog/whitening"},
    )
    assert m2.status_code == 200
    assert len(m2.json()["cannibalization_warnings"]) == 1
    assert m2.json()["cannibalization_warnings"][0]["term"] == "teeth whitening"

    # Competitor keyword gaps
    gap_res = client.post(
        f"/api/v1/keywords/websites/{website_id}/competitors/gaps",
        headers=h1,
        json={
            "competitor_keywords": {
                "competitor-a.com": ["teeth whitening", "emergency dentist near me"],
                "competitor-b.com": ["emergency dentist near me", "root canal cost"],
            }
        },
    )
    assert gap_res.status_code == 200
    gaps = gap_res.json()["gaps"]
    gap_terms = [g["term"] for g in gaps]
    assert "teeth whitening" not in gap_terms  # Already covered by client
    assert "emergency dentist near me" in gap_terms
    assert "root canal cost" in gap_terms
    assert gaps[0]["term"] == "emergency dentist near me"  # Highest score (2 competitors + transactional)

    with TestingSession() as db:
        assert db.query(Competitor).filter_by(website_id=website_id).count() == 2
