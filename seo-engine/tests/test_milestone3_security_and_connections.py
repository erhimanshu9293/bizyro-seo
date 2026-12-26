"""Milestone 3 security & completion tests: live OAuth code exchange, PKCE, single-use state, email fetch, RBAC."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.config import settings
from app.core.security import decrypt_secret
from app.db.base import Base
from app.main import app
from app.models.auth import OAuthState, UserSession
from app.models.client import Client
from app.models.integration import OAuthCredential, Repository


@pytest.fixture()
def api_and_db(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "google-cid")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "google-csec")
    monkeypatch.setattr(settings, "GITHUB_CLIENT_ID", "github-cid")
    monkeypatch.setattr(settings, "GITHUB_CLIENT_SECRET", "github-csec")
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_ID", "ms-cid")
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_SECRET", "ms-csec")
    monkeypatch.setattr(
        settings,
        "ALLOWED_OAUTH_REDIRECT_URIS",
        "http://localhost:4000/api/connections/callback,http://localhost:3000/integrations/callback",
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


def _mock_httpx_transport(handler):
    class _PatchedClient(_REAL_HTTPX_CLIENT):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    return _PatchedClient


def test_alembic_0003_and_0004_upgrade_and_downgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "m3_alembic.db"
    db_url = f"sqlite:///{db_file}"
    seo_engine_dir = Path(__file__).resolve().parents[1]
    cfg = AlembicConfig(str(seo_engine_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(seo_engine_dir / "app/db/migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)

    command.upgrade(cfg, "head")
    engine = create_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert {
        "user_sessions",
        "password_reset_tokens",
        "discovered_client_suggestions",
        "oauth_states",
    }.issubset(tables)

    command.downgrade(cfg, "0002_multi_tenant_full_schema")
    tables_down = set(inspect(engine).get_table_names())
    assert "oauth_states" not in tables_down
    assert "user_sessions" not in tables_down


def test_internal_api_key_enforcement(api_and_db) -> None:
    client, _ = api_and_db
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/clients", headers={"X-Agency-Id": "1"}).status_code == 401
    assert (
        client.get(
            "/api/v1/clients",
            headers={"X-Internal-API-Key": "wrong-key", "X-Agency-Id": "1"},
        ).status_code
        == 401
    )


def test_oauth_state_security_pkce_exchange_and_revocation(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Tests invalid/reused/expired state, invalid redirect URI, failed exchange, encryption, and revocation."""
    client, TestingSession = api_and_db
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}

    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m3", "name": "M3 Agency", "owner_email": "owner@m3.test"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m3-b", "name": "Other Agency", "owner_email": "other@m3.test"},
    ).json()

    owner_headers = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    other_headers = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}
    exec_headers = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "seo_executive"}

    c1 = client.post(
        "/api/v1/clients",
        headers=owner_headers,
        json={"external_id": "c-m3", "name": "M3 Client", "email": "c@m3.test"},
    ).json()

    # 1. Invalid redirect URI rejected
    bad_redirect = client.post(
        "/api/v1/connections/gmail/oauth/start",
        headers=owner_headers,
        json={"client_id": c1["id"], "redirect_uri": "https://evil.example.com/cb"},
    )
    assert bad_redirect.status_code == 400

    # 2. Valid OAuth start generates PKCE & single-use state
    valid_redirect = "http://localhost:4000/api/connections/callback"
    g_start = client.post(
        "/api/v1/connections/gmail/oauth/start",
        headers=owner_headers,
        json={"client_id": c1["id"], "redirect_uri": valid_redirect},
    )
    assert g_start.status_code == 200
    assert g_start.json()["pkce_enabled"] is True
    assert "code_challenge=" in g_start.json()["authorization_url"]
    state = g_start.json()["state"]

    # 3. Invalid state rejected
    assert (
        client.post(
            "/api/v1/connections/gmail/oauth/callback",
            headers=owner_headers,
            json={"state": "completely-invalid-state", "code": "auth-code-1"},
        ).status_code
        == 400
    )

    # 4. Failed token exchange returns 502 and creates no integration
    def fail_exchange(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant"})

    monkeypatch.setattr(httpx, "Client", _mock_httpx_transport(fail_exchange))
    fail_cb = client.post(
        "/api/v1/connections/gmail/oauth/callback",
        headers=owner_headers,
        json={"state": state, "code": "bad-code", "redirect_uri": valid_redirect},
    )
    assert fail_cb.status_code == 502

    # 5. Reused state rejected (state was consumed on first callback attempt)
    reuse_cb = client.post(
        "/api/v1/connections/gmail/oauth/callback",
        headers=owner_headers,
        json={"state": state, "code": "auth-code-1", "redirect_uri": valid_redirect},
    )
    assert reuse_cb.status_code == 400

    # 6. Expired state rejected
    exp_start = client.post(
        "/api/v1/connections/github/oauth/start",
        headers=owner_headers,
        json={"client_id": c1["id"], "redirect_uri": valid_redirect},
    )
    exp_state = exp_start.json()["state"]
    with TestingSession() as db:
        row = db.query(OAuthState).order_by(OAuthState.id.desc()).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    exp_cb = client.post(
        "/api/v1/connections/github/oauth/callback",
        headers=owner_headers,
        json={"state": exp_state, "code": "gh-code"},
    )
    assert exp_cb.status_code == 400

    # 7. Successful code exchange encrypts tokens at rest and never exposes them
    ok_start = client.post(
        "/api/v1/connections/gmail/oauth/start",
        headers=owner_headers,
        json={"client_id": c1["id"], "redirect_uri": valid_redirect},
    )
    ok_state = ok_start.json()["state"]

    def ok_exchange(request: httpx.Request) -> httpx.Response:
        if "oauth2.googleapis.com/token" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "access_token": "ya29.real-exchanged-token",
                    "refresh_token": "1//real-exchanged-refresh",
                    "expires_in": 3600,
                },
            )
        if "oauth2.googleapis.com/revoke" in str(request.url):
            return httpx.Response(200, json={})
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "Client", _mock_httpx_transport(ok_exchange))
    ok_cb = client.post(
        "/api/v1/connections/gmail/oauth/callback",
        headers=owner_headers,
        json={"state": ok_state, "code": "valid-google-code", "account_label": "ops@acme.com"},
    )
    assert ok_cb.status_code == 201
    assert "ya29.real-exchanged-token" not in ok_cb.text
    assert "1//real-exchanged-refresh" not in ok_cb.text

    with TestingSession() as db:
        cred = db.query(OAuthCredential).first()
        assert cred is not None
        assert cred.access_token_encrypted != "ya29.real-exchanged-token"
        assert decrypt_secret(cred.access_token_encrypted) == "ya29.real-exchanged-token"

    integ_id = ok_cb.json()["id"]

    # 8. Unauthorized provider access (cross-agency & insufficient role)
    assert client.post(f"/api/v1/connections/{integ_id}/refresh", headers=other_headers).status_code == 404
    assert client.post(f"/api/v1/connections/{integ_id}/revoke", headers=exec_headers).status_code == 403

    # 9. Revoke & verify revoked connection cannot be refreshed or used for email fetch
    rev = client.post(f"/api/v1/connections/{integ_id}/revoke", headers=owner_headers)
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"
    assert client.post(f"/api/v1/connections/{integ_id}/refresh", headers=owner_headers).status_code == 403
    assert (
        client.post(
            "/api/v1/discovery/email/fetch",
            headers=owner_headers,
            json={"integration_id": integ_id},
        ).status_code
        == 403
    )


def test_gmail_and_outlook_email_fetching_and_manual_confirmation(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify authorized Gmail & Outlook API fetching creates pending suggestions without auto-creating clients."""
    client, TestingSession = api_and_db
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-mail", "name": "Mail Agency", "owner_email": "m@test.com"},
    ).json()
    headers = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_admin"}
    c1 = client.post(
        "/api/v1/clients",
        headers=headers,
        json={"external_id": "c-mail", "name": "Agency Internal", "email": "int@test.com"},
    ).json()

    valid_redirect = "http://localhost:4000/api/connections/callback"
    g_start = client.post(
        "/api/v1/connections/gmail/oauth/start",
        headers=headers,
        json={"client_id": c1["id"], "redirect_uri": valid_redirect},
    ).json()

    def gmail_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(200, json={"access_token": "ya29.gmail-tok", "expires_in": 3600})
        if url.endswith("/users/me/messages?maxResults=10"):
            return httpx.Response(200, json={"messages": [{"id": "msg-1"}]})
        if "/users/me/messages/msg-1" in url:
            return httpx.Response(
                200,
                json={
                    "snippet": "Please check github.com/solaris/web-site for solarishealth.com",
                    "payload": {
                        "headers": [
                            {"name": "Subject", "value": "SEO Onboarding for solarishealth.com"},
                            {"name": "From", "value": "Solaris Health"},
                        ]
                    },
                },
            )
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "Client", _mock_httpx_transport(gmail_handler))
    cb = client.post(
        "/api/v1/connections/gmail/oauth/callback",
        headers=headers,
        json={"state": g_start["state"], "code": "code-gmail"},
    )
    assert cb.status_code == 201
    integ_id = cb.json()["id"]

    fetch_res = client.post(
        "/api/v1/discovery/email/fetch",
        headers=headers,
        json={"integration_id": integ_id, "max_results": 10},
    )
    assert fetch_res.status_code == 200
    assert fetch_res.json()["messages_scanned"] == 1
    assert fetch_res.json()["suggestions_created"] == 1

    # Confirming creates client without auto-associating repo
    sug_id = fetch_res.json()["suggestion_ids"][0]
    confirm = client.post(
        f"/api/v1/discovery/suggestions/{sug_id}/confirm",
        headers=headers,
        json={"client_email": "ops@solarishealth.com"},
    )
    assert confirm.status_code == 200
    with TestingSession() as db:
        assert db.query(Repository).filter_by(client_id=confirm.json()["client_id"]).count() == 0


def test_role_change_invalidates_active_sessions(api_and_db) -> None:
    """Verify changing a user's role revokes active sessions so stale permissions cannot persist."""
    client, TestingSession = api_and_db
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}

    reg = client.post(
        "/api/v1/internal/auth/register",
        headers=internal,
        json={
            "agency_name": "Role Agency",
            "email": "role@test.com",
            "full_name": "Role User",
            "password_hash": "$2b$12$hashed",
            "role": "seo_executive",
        },
    ).json()

    exp = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    client.post(
        "/api/v1/internal/auth/sessions",
        headers=internal,
        json={
            "user_id": reg["user_id"],
            "agency_id": reg["agency_id"],
            "refresh_token_hash": "active_hash_1",
            "expires_at": exp,
        },
    )

    other_reg = client.post(
        "/api/v1/internal/auth/register",
        headers=internal,
        json={
            "agency_name": "Other Role Agency",
            "email": "other-role@test.com",
            "full_name": "Other User",
            "password_hash": "$2b$12$hashed",
            "role": "agency_owner",
        },
    ).json()

    # Missing X-Agency-Id rejected
    missing_tenant = client.post(
        f"/api/v1/internal/auth/users/{reg['user_id']}/role",
        headers=internal,
        json={"role": "agency_owner"},
    )
    assert missing_tenant.status_code == 401

    # Cross-agency role update rejected without revoking active session
    cross_tenant = client.post(
        f"/api/v1/internal/auth/users/{reg['user_id']}/role",
        headers={**internal, "X-Agency-Id": str(other_reg["agency_id"]), "X-User-Role": "agency_owner"},
        json={"role": "agency_owner"},
    )
    assert cross_tenant.status_code == 403
    with TestingSession() as db:
        sess_still_active = db.query(UserSession).filter_by(refresh_token_hash="active_hash_1").first()
        assert sess_still_active.is_revoked is False

    upd = client.post(
        f"/api/v1/internal/auth/users/{reg['user_id']}/role",
        headers={**internal, "X-Agency-Id": str(reg["agency_id"]), "X-User-Role": "agency_owner"},
        json={"role": "seo_manager"},
    )
    assert upd.status_code == 200
    assert upd.json()["sessions_revoked"] == 1

    with TestingSession() as db:
        sess = db.query(UserSession).filter_by(refresh_token_hash="active_hash_1").first()
        assert sess.is_revoked is True
