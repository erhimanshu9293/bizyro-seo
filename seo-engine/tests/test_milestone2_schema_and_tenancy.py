"""Milestone 2 tests: Alembic 0002 upgrade/downgrade, FKs, indexes, multi-tenancy, encryption, soft delete."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.config import settings
from app.core.security import decrypt_secret
from app.db.base import Base
from app.main import app
from app.models.agency import Agency
from app.models.client import Client, Website
from app.models.governance import AuditHistory
from app.models.integration import OAuthCredential
from app.models.workflow import ExecutionLog, WorkflowRun


@pytest.fixture()
def api_client_and_db():
    """Isolated SQLite in-memory DB with FK enforcement wired into FastAPI TestClient."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _conn_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_get_db():
        with TestingSession() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app), TestingSession, engine
    finally:
        app.dependency_overrides.clear()


def test_alembic_0002_upgrade_and_downgrade(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Alembic 0001 -> 0002 upgrade (preserving 0001 data), indexes, FKs, UQs, and downgrade."""
    db_file = tmp_path / "alembic_test.db"
    db_url = f"sqlite:///{db_file}"

    seo_engine_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = AlembicConfig(str(seo_engine_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(seo_engine_dir / "app/db/migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    from app.core import config as core_config

    monkeypatch.setattr(core_config.settings, "DATABASE_URL", db_url)

    # 1. Upgrade to 0001 and insert sample data
    command.upgrade(alembic_cfg, "0001_initial_seo_foundation")
    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO clients (external_id, name, email, is_active, created_at, updated_at) "
                "VALUES ('c-0001', 'Legacy Client', 'leg@test.com', 1, '2026-12-26T00:00:00Z', '2026-12-26T00:00:00Z')"
            )
        )

    # 2. Upgrade 0001 -> 0002
    command.upgrade(alembic_cfg, "head")
    insp = inspect(engine)
    tables_after_upgrade = set(insp.get_table_names())
    expected_tables = {
        "agencies", "users", "roles", "permissions", "role_permissions",
        "clients", "client_members", "websites", "repositories",
        "integrations", "oauth_credentials", "keywords", "competitors",
        "audit_results", "seo_metrics", "aeo_metrics", "geo_metrics",
        "content", "backlinks", "workflow_runs", "workflow_tasks",
        "execution_logs", "approval_requests", "audit_history",
        "audit_snapshots", "reports", "notifications", "subscriptions", "api_usage",
    }
    assert expected_tables.issubset(tables_after_upgrade)

    # Verify 0001 data was preserved across upgrade
    with engine.connect() as conn:
        row = conn.execute(text("SELECT external_id, name FROM clients WHERE external_id = 'c-0001'")).fetchone()
        assert row == ("c-0001", "Legacy Client")

    # Verify unique constraints and foreign keys
    repo_uqs = {uq["name"] for uq in insp.get_unique_constraints("repositories")}
    assert "uq_repo_client_fullname" in repo_uqs
    site_uqs = {uq["name"] for uq in insp.get_unique_constraints("websites")}
    assert "uq_website_client_domain" in site_uqs
    repo_fks = {fk["referred_table"] for fk in insp.get_foreign_keys("repositories")}
    assert {"agencies", "clients", "websites"}.issubset(repo_fks)

    wf_indexes = {idx["name"] for idx in insp.get_indexes("workflow_runs")}
    assert "ix_workflow_runs_client_id" in wf_indexes
    assert "ix_workflow_runs_run_date" in wf_indexes

    # 3. Downgrade 0002 -> 0001 and verify 0001 data still intact
    command.downgrade(alembic_cfg, "0001_initial_seo_foundation")
    insp_down = inspect(engine)
    tables_after_downgrade = set(insp_down.get_table_names())
    assert "agencies" not in tables_after_downgrade
    assert "oauth_credentials" not in tables_after_downgrade
    assert {"clients", "websites", "workflow_runs", "execution_logs"}.issubset(tables_after_downgrade)
    with engine.connect() as conn:
        row_down = conn.execute(text("SELECT external_id, name FROM clients WHERE external_id = 'c-0001'")).fetchone()
        assert row_down == ("c-0001", "Legacy Client")


def test_foreign_key_integrity(api_client_and_db) -> None:
    """Verify foreign key constraints reject orphan website records."""
    _client, TestingSession, _engine = api_client_and_db
    with TestingSession() as db:
        db.add(Website(external_id="orphan-site", client_id=99999, domain="orphan.test"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_multi_website_and_tenant_isolation(api_client_and_db) -> None:
    """Verify multi-website support and strict cross-agency / cross-client isolation."""
    client, _TestingSession, _engine = api_client_and_db

    # Unauthenticated request without X-Agency-Id must fail
    unauth = client.get("/api/v1/clients", headers={"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY})
    assert unauth.status_code == 401

    # Create Agency 1 & Agency 2
    a1 = client.post(
        "/api/v1/agencies",
        headers={"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY},
        json={"external_id": "ag-1", "name": "Alpha Agency", "owner_email": "a1@test.com"},
    ).json()
    a2 = client.post(
        "/api/v1/agencies",
        headers={"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY},
        json={"external_id": "ag-2", "name": "Beta Agency", "owner_email": "a2@test.com"},
    ).json()

    h_a1 = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_admin"}
    h_a2 = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_admin"}

    # Create Client 1 under Agency 1, Client 2 under Agency 1, Client 3 under Agency 2
    c1 = client.post(
        "/api/v1/clients",
        headers=h_a1,
        json={"external_id": "c-1", "name": "Client One", "email": "c1@test.com"},
    ).json()
    c2 = client.post(
        "/api/v1/clients",
        headers=h_a1,
        json={"external_id": "c-2", "name": "Client Two", "email": "c2@test.com"},
    ).json()
    c3 = client.post(
        "/api/v1/clients",
        headers=h_a2,
        json={"external_id": "c-3", "name": "Client Three", "email": "c3@test.com"},
    ).json()

    # Multiple websites for Client 1
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h_a1,
        json={"external_id": "w-1", "domain": "c1-main.com"},
    )
    w2 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h_a1,
        json={"external_id": "w-2", "domain": "c1-shop.com"},
    )
    assert w1.status_code == 201
    assert w2.status_code == 201

    # Duplicate domain on same client rejected
    dup_w = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h_a1,
        json={"external_id": "w-dup", "domain": "c1-main.com"},
    )
    assert dup_w.status_code == 409

    # Cross-agency access blocked (Agency 2 cannot access Agency 1's agency, client, websites, or SEO data)
    assert client.get(f"/api/v1/agencies/{a1['id']}", headers=h_a2).status_code == 403
    assert client.get(f"/api/v1/clients/{c1['id']}", headers=h_a2).status_code == 403
    assert client.get(f"/api/v1/clients/{c1['id']}/websites", headers=h_a2).status_code == 403
    assert client.get(f"/api/v1/clients/{c1['id']}/seo-data", headers=h_a2).status_code == 403

    # Agency 1 cannot access Agency 2's client
    assert client.get(f"/api/v1/clients/{c3['id']}", headers=h_a1).status_code == 403

    # Repository association & duplicate prevention
    repo1 = client.post(
        f"/api/v1/clients/{c1['id']}/repositories",
        headers=h_a1,
        json={"website_id": w1.json()["id"], "owner": "acme", "name": "web-app", "detected_stack": "nextjs"},
    )
    assert repo1.status_code == 201
    dup_repo = client.post(
        f"/api/v1/clients/{c1['id']}/repositories",
        headers=h_a1,
        json={"website_id": w1.json()["id"], "owner": "acme", "name": "web-app"},
    )
    assert dup_repo.status_code == 409

    # Cross-client access blocked when role='client' (cannot bypass by changing client_id)
    h_client1 = {
        "X-Internal-API-Key": settings.SEO_ENGINE_API_KEY,
        "X-Agency-Id": str(a1["id"]),
        "X-User-Role": "client",
        "X-Client-Id": str(c1["id"]),
    }
    assert client.get(f"/api/v1/clients/{c1['id']}", headers=h_client1).status_code == 200
    assert client.get(f"/api/v1/clients/{c2['id']}", headers=h_client1).status_code == 403
    assert client.get(f"/api/v1/clients/{c2['id']}/repositories", headers=h_client1).status_code == 403
    assert client.get(f"/api/v1/clients/{c2['id']}/integrations", headers=h_client1).status_code == 403
    assert client.get(f"/api/v1/clients/{c3['id']}/websites", headers=h_client1).status_code == 403


def test_integration_credential_encryption_and_revocation(api_client_and_db) -> None:
    """Verify OAuth tokens are encrypted at rest, never returned by API, and revocable."""
    client, TestingSession, _engine = api_client_and_db
    a1 = client.post(
        "/api/v1/agencies",
        headers={"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY},
        json={"external_id": "ag-enc", "name": "Sec Agency", "owner_email": "sec@test.com"},
    ).json()
    headers = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_admin"}

    c1 = client.post(
        "/api/v1/clients",
        headers=headers,
        json={"external_id": "c-enc", "name": "Sec Client", "email": "sc@test.com"},
    ).json()

    raw_access = "ya29.super-secret-access-token"
    raw_refresh = "1//super-secret-refresh-token"

    res = client.post(
        f"/api/v1/clients/{c1['id']}/integrations",
        headers=headers,
        json={
            "provider": "google_search_console",
            "account_label": "seo@secclient.com",
            "granted_scopes": ["https://www.googleapis.com/auth/webmasters.readonly"],
            "access_token": raw_access,
            "refresh_token": raw_refresh,
        },
    )
    assert res.status_code == 201
    body_text = res.text
    assert raw_access not in body_text
    assert raw_refresh not in body_text
    assert "access_token_encrypted" not in body_text

    list_res = client.get(f"/api/v1/clients/{c1['id']}/integrations", headers=headers)
    assert list_res.status_code == 200
    assert raw_access not in list_res.text
    assert raw_refresh not in list_res.text

    # Verify encrypted at rest in DB and decryptable internally
    with TestingSession() as db:
        cred = db.query(OAuthCredential).first()
        assert cred is not None
        assert cred.access_token_encrypted != raw_access
        assert cred.refresh_token_encrypted != raw_refresh
        assert decrypt_secret(cred.access_token_encrypted) == raw_access
        assert decrypt_secret(cred.refresh_token_encrypted) == raw_refresh

    # Revoke integration & verify audit history
    integ_id = res.json()["id"]
    rev_res = client.post(
        f"/api/v1/clients/{c1['id']}/integrations/{integ_id}/revoke",
        headers=headers,
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "revoked"
    assert rev_res.json()["revoked_at"] is not None

    with TestingSession() as db:
        audit = db.query(AuditHistory).filter_by(action_type="revoke_integration").first()
        assert audit is not None
        assert audit.after_state["status"] == "revoked"


def test_client_soft_delete_preserves_history(api_client_and_db) -> None:
    """Verify soft-deleting a client hides it from active queries while preserving workflow/logs."""
    client, TestingSession, _engine = api_client_and_db
    a1 = client.post(
        "/api/v1/agencies",
        headers={"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY},
        json={"external_id": "ag-del", "name": "Del Agency", "owner_email": "del@test.com"},
    ).json()
    headers = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_admin"}

    c1 = client.post(
        "/api/v1/clients",
        headers=headers,
        json={"external_id": "c-del", "name": "Del Client", "email": "dc@test.com"},
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=headers,
        json={"external_id": "w-del", "domain": "delclient.com"},
    ).json()

    # Seed historical workflow run & execution log
    with TestingSession() as db:
        wf = WorkflowRun(
            client_id=c1["id"],
            website_id=w1["id"],
            run_date=date(2026, 12, 26),
            status="completed",
        )
        db.add(wf)
        db.flush()
        db.add(
            ExecutionLog(
                workflow_run_id=wf.id,
                client_id=c1["id"],
                website_id=w1["id"],
                run_date=date(2026, 12, 26),
                stage="worker",
                level="info",
                message="Historical SEO run",
            )
        )
        db.commit()

    del_res = client.delete(f"/api/v1/clients/{c1['id']}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "soft_deleted"

    # Hidden from active list/get
    assert client.get(f"/api/v1/clients/{c1['id']}", headers=headers).status_code == 404
    assert all(item["id"] != c1["id"] for item in client.get("/api/v1/clients", headers=headers).json())

    # Historical records preserved in DB
    with TestingSession() as db:
        preserved_client = db.get(Client, c1["id"])
        assert preserved_client is not None
        assert preserved_client.is_active is False
        assert preserved_client.deleted_at is not None
        assert db.query(WorkflowRun).filter_by(client_id=c1["id"]).count() == 1
        assert db.query(ExecutionLog).filter_by(client_id=c1["id"]).count() == 1
