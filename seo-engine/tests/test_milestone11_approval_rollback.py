"""Milestone 11 tests: Approval, Authorized Execution, Live Verification, and Rollback Engine."""

from __future__ import annotations

import socket

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.automation.rules import requires_human_approval
from app.core.config import settings
from app.db.base import Base
from app.main import app
from app.models.governance import ApprovalRequest, AuditHistory
from app.models.operations import AuditSnapshot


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


def _bootstrap(client: TestClient) -> tuple[dict[str, str], dict[str, str], int, int, int]:
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m11", "name": "M11 Agency", "owner_email": "m11@test.com"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m11-b", "name": "Other M11", "owner_email": "m11b@test.com"},
    ).json()
    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m11", "name": "M11 Client", "email": "c11@test.com"},
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "w-m11", "domain": "shop.example.com"},
    ).json()
    conn = client.post(
        "/api/v1/connectors/cms",
        headers=h1,
        json={
            "client_id": c1["id"],
            "website_id": w1["id"],
            "provider": "laravel",
            "site_url": "https://shop.example.com",
            "api_token": "laravel_secret_tok",
        },
    ).json()
    return h1, h2, c1["id"], w1["id"], conn["id"]


def test_risk_classification_rules() -> None:
    assert requires_human_approval("read_only_audit") is False
    assert requires_human_approval("keyword_research") is False
    assert requires_human_approval("update_meta") is True
    assert requires_human_approval("publish_content") is True
    assert requires_human_approval("redirect_change") is True


def test_full_prepare_approve_execute_verify_and_rollback_lifecycle(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, TestingSession = api_and_db
    h1, h2, client_id, website_id, integ_id = _bootstrap(client)

    # 1. Prepare fix proposal with before_state
    prep = client.post(
        "/api/v1/execution/prepare",
        headers=h1,
        json={
            "website_id": website_id,
            "action_type": "update_meta",
            "target_url": "https://shop.example.com/shoes",
            "before_state": {"title": "Shoes"},
            "proposed_payload": {"title": "Running Shoes – Best Deals"},
        },
    )
    assert prep.status_code == 201
    approval_id = prep.json()["approval_id"]
    assert prep.json()["status"] == "pending"

    # 2. Unapproved execution MUST be blocked (403)
    blocked = client.post(
        f"/api/v1/execution/approvals/{approval_id}/execute",
        headers=h1,
        json={"integration_id": integ_id},
    )
    assert blocked.status_code == 403

    # 3. Approve change
    assert (
        client.post(
            f"/api/v1/execution/approvals/{approval_id}/decide",
            headers=h1,
            json={"decision": "approved"},
        ).status_code
        == 200
    )

    # 4. Execute approved change via connector
    published_payloads: list[dict] = []
    live_html = "<html><head><title>Running Shoes – Best Deals</title></head></html>"

    def cms_and_live_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and "/api/seo/publish" in str(request.url):
            published_payloads.append(json.loads(request.content.decode()))
            return httpx.Response(200, json={"updated": True})
        if request.method == "GET" and str(request.url) == "https://shop.example.com/shoes":
            return httpx.Response(200, text=live_html)
        return httpx.Response(404)

    import json

    monkeypatch.setattr(httpx, "Client", _mock_httpx(cms_and_live_handler))

    exec_res = client.post(
        f"/api/v1/execution/approvals/{approval_id}/execute",
        headers=h1,
        json={"integration_id": integ_id},
    )
    assert exec_res.status_code == 200
    assert exec_res.json()["status"] == "executed"
    assert exec_res.json()["rollback_supported"] is True
    audit_id = exec_res.json()["audit_history_id"]

    # 5. Verify deployed change on live URL (success & mismatch cases)
    ver_ok = client.post(
        f"/api/v1/execution/approvals/{approval_id}/verify",
        headers=h1,
        json={"expected_substring": "Running Shoes – Best Deals"},
    )
    assert ver_ok.status_code == 200
    assert ver_ok.json()["verified"] is True

    ver_fail = client.post(
        f"/api/v1/execution/approvals/{approval_id}/verify",
        headers=h1,
        json={"expected_substring": "Nonexistent Title"},
    )
    assert ver_fail.status_code == 200
    assert ver_fail.json()["verified"] is False

    # 6. Roll back change to before_state
    rb = client.post(
        f"/api/v1/execution/history/{audit_id}/rollback",
        headers=h1,
        json={"integration_id": integ_id},
    )
    assert rb.status_code == 200
    assert rb.json()["status"] == "rolled_back"
    assert rb.json()["restored_state"] == {"title": "Shoes"}
    assert published_payloads[-1] == {"title": "Shoes"}

    # Duplicate rollback rejected (409)
    assert (
        client.post(
            f"/api/v1/execution/history/{audit_id}/rollback",
            headers=h1,
            json={"integration_id": integ_id},
        ).status_code
        == 409
    )

    # Cross-agency access blocked
    assert client.get(f"/api/v1/execution/clients/{client_id}/history", headers=h2).status_code == 403

    with TestingSession() as db:
        assert db.get(ApprovalRequest, approval_id).status == "rolled_back"
        assert db.query(AuditSnapshot).filter_by(client_id=client_id).count() >= 2
        assert db.query(AuditHistory).filter_by(client_id=client_id).count() == 2
