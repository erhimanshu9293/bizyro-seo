"""Milestone 4 tests: GitHub org/repo/PR, framework detection, CMS connectors, SSRF-safe crawler."""

from __future__ import annotations

import base64
import json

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
from app.integrations.github import detect_framework_from_files
from app.main import app
from app.models.governance import ApprovalRequest, AuditHistory
from app.models.integration import Integration, OAuthCredential
from app.models.seo_data import AuditResult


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


_REAL_HTTPX_CLIENT = httpx.Client


def _mock_httpx(handler):
    class _PatchedClient(_REAL_HTTPX_CLIENT):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    return _PatchedClient


def _bootstrap_client_and_website(client: TestClient) -> tuple[dict[str, str], int, int]:
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m4", "name": "M4 Agency", "owner_email": "m4@test.com"},
    ).json()
    headers = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    c1 = client.post(
        "/api/v1/clients",
        headers=headers,
        json={"external_id": "c-m4", "name": "M4 Client", "email": "c4@test.com"},
    ).json()
    w1 = client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=headers,
        json={"external_id": "w-m4", "domain": "example.com"},
    ).json()
    return headers, c1["id"], w1["id"]


def test_framework_detection() -> None:
    assert detect_framework_from_files({"next.config.mjs", "package.json"}) == "nextjs"
    assert detect_framework_from_files({"artisan", "composer.json"}) == "laravel"
    assert detect_framework_from_files({"wp-config.php", "index.php"}) == "wordpress"
    assert detect_framework_from_files({"package.json"}, {"dependencies": {"react": "^18.0.0"}}) == "react"


def test_github_orgs_repos_mapping_analysis_and_pr_workflow(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, TestingSession = api_and_db
    headers, client_id, website_id = _bootstrap_client_and_website(client)
    agency_id = int(headers["X-Agency-Id"])

    with TestingSession() as db:
        integ = Integration(
            agency_id=agency_id,
            client_id=client_id,
            website_id=website_id,
            provider="github",
            status="connected",
        )
        db.add(integ)
        db.flush()
        db.add(
            OAuthCredential(
                integration_id=integ.id,
                client_id=client_id,
                provider="github",
                access_token_encrypted=encrypt_secret("gho_test_token"),
            )
        )
        db.commit()

    def gh_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/user/orgs"):
            return httpx.Response(200, json=[{"id": 10, "login": "acme-org"}])
        if "/orgs/acme-org/repos" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 99,
                        "owner": {"login": "acme-org"},
                        "name": "acme-web",
                        "full_name": "acme-org/acme-web",
                        "default_branch": "main",
                        "private": True,
                    }
                ],
            )
        if url.endswith("/repos/acme-org/acme-web/languages"):
            return httpx.Response(200, json={"TypeScript": 42000, "CSS": 3200})
        if url.endswith("/repos/acme-org/acme-web/contents"):
            return httpx.Response(200, json=[{"name": "package.json"}, {"name": "next.config.mjs"}])
        if url.endswith("/repos/acme-org/acme-web/contents/package.json"):
            encoded = base64.b64encode(json.dumps({"dependencies": {"next": "15.0.0"}}).encode()).decode()
            return httpx.Response(200, json={"content": encoded})
        if url.endswith("/repos/acme-org/acme-web/contents/src/app/layout.tsx"):
            encoded = base64.b64encode(b"export default function Layout({children}){return children}").decode()
            return httpx.Response(200, json={"content": encoded})
        if url.endswith("/repos/acme-org/acme-blog/contents"):
            return httpx.Response(200, json=[{"name": "wp-config.php"}, {"name": "index.php"}])
        if url.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "abc123sha"}})
        if url.endswith("/git/refs") and request.method == "POST":
            return httpx.Response(201, json={"ref": "refs/heads/bizyro-seo/opt"})
        if "/contents/public/robots.txt" in url and request.method == "PUT":
            return httpx.Response(201, json={"commit": {"sha": "newsha"}})
        if url.endswith("/pulls") and request.method == "POST":
            return httpx.Response(
                201,
                json={"number": 42, "html_url": "https://github.com/acme-org/acme-web/pull/42"},
            )
        if url.endswith("/pulls/42/merge") and request.method == "PUT":
            return httpx.Response(200, json={"merged": True, "sha": "mergedsha"})
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "Client", _mock_httpx(gh_handler))

    assert client.get(f"/api/v1/github/orgs?client_id={client_id}", headers=headers).json()[0]["login"] == "acme-org"
    repos = client.get(f"/api/v1/github/repos?client_id={client_id}&org=acme-org", headers=headers).json()
    assert repos[0]["full_name"] == "acme-org/acme-web"

    mapped = client.post(
        f"/api/v1/github/clients/{client_id}/repositories/map",
        headers=headers,
        json={"website_id": website_id, "owner": "acme-org", "name": "acme-web"},
    )
    assert mapped.status_code == 201
    assert mapped.json()["detected_stack"] == "nextjs"
    repo_id = mapped.json()["id"]

    # Multiple repositories per client supported
    mapped2 = client.post(
        f"/api/v1/github/clients/{client_id}/repositories/map",
        headers=headers,
        json={"website_id": website_id, "owner": "acme-org", "name": "acme-blog"},
    )
    assert mapped2.status_code == 201
    assert mapped2.json()["detected_stack"] == "wordpress"

    # Technology detection report
    tech = client.get(f"/api/v1/github/repositories/{repo_id}/technology-report", headers=headers)
    assert tech.status_code == 200
    assert tech.json()["detected_framework"] == "nextjs"
    assert "TypeScript" in tech.json()["languages"]

    analysis = client.post(f"/api/v1/github/repositories/{repo_id}/analyze", headers=headers)
    assert analysis.status_code == 200
    issue_codes = {i["code"] for i in analysis.json()["issues"]}
    assert "MISSING_ROBOTS_TXT" in issue_codes
    assert "MISSING_NEXTJS_METADATA" in issue_codes

    pr_res = client.post(
        f"/api/v1/github/repositories/{repo_id}/pull-requests",
        headers=headers,
        json={
            "file_path": "public/robots.txt",
            "file_content": "User-agent: *\nAllow: /\n",
            "commit_message": "chore(seo): add robots.txt",
            "pr_title": "Add robots.txt",
        },
    )
    assert pr_res.status_code == 201
    assert pr_res.json()["pr_number"] == 42
    assert pr_res.json()["approval_status"] == "pending"
    approval_id = pr_res.json()["approval_id"]

    # Merge blocked until approved
    assert (
        client.post(
            f"/api/v1/github/repositories/{repo_id}/pull-requests/42/merge",
            headers=headers,
            json={"approval_id": approval_id},
        ).status_code
        == 403
    )

    # Approve and merge
    assert (
        client.post(
            f"/api/v1/connectors/approvals/{approval_id}/decision",
            headers=headers,
            json={"decision": "approved"},
        ).status_code
        == 200
    )
    merged = client.post(
        f"/api/v1/github/repositories/{repo_id}/pull-requests/42/merge",
        headers=headers,
        json={"approval_id": approval_id},
    )
    assert merged.status_code == 200
    assert merged.json()["status"] == "merged"


def test_cms_connectors_require_approval_before_publishing(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, TestingSession = api_and_db
    headers, client_id, website_id = _bootstrap_client_and_website(client)

    conn_res = client.post(
        "/api/v1/connectors/cms",
        headers=headers,
        json={
            "client_id": client_id,
            "website_id": website_id,
            "provider": "wordpress",
            "site_url": "https://example.com",
            "api_token": "wp_secret_token",
        },
    )
    assert conn_res.status_code == 201
    integ_id = conn_res.json()["id"]

    app_res = client.post(
        "/api/v1/connectors/approvals",
        headers=headers,
        json={
            "client_id": client_id,
            "website_id": website_id,
            "action_type": "publish_post",
            "target_url": "https://example.com/seo-guide",
            "proposed_payload": {"title": "SEO Guide"},
        },
    )
    approval_id = app_res.json()["id"]

    # Unapproved publish must be blocked with 403
    blocked = client.post(
        f"/api/v1/connectors/{integ_id}/publish",
        headers=headers,
        json={"approval_id": approval_id, "payload": {"resource": "posts", "data": {"title": "SEO Guide"}}},
    )
    assert blocked.status_code == 403

    # Approve and publish
    assert (
        client.post(
            f"/api/v1/connectors/approvals/{approval_id}/decision",
            headers=headers,
            json={"decision": "approved"},
        ).status_code
        == 200
    )

    def wp_handler(request: httpx.Request) -> httpx.Response:
        if "/wp-json/wp/v2/posts" in str(request.url):
            return httpx.Response(201, json={"id": 501, "status": "publish"})
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "Client", _mock_httpx(wp_handler))
    pub = client.post(
        f"/api/v1/connectors/{integ_id}/publish",
        headers=headers,
        json={"approval_id": approval_id, "payload": {"resource": "posts", "data": {"title": "SEO Guide"}}},
    )
    assert pub.status_code == 200
    assert pub.json()["status"] == "published"

    with TestingSession() as db:
        assert db.query(AuditHistory).filter_by(action_type="authorized_publish").count() == 1


def test_crawler_ssrf_protection_and_technical_audit(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, TestingSession = api_and_db
    headers, _client_id, website_id = _bootstrap_client_and_website(client)

    # SSRF targets must be blocked
    for evil_url in [
        "http://127.0.0.1:8000/api/v1/health",
        "http://localhost:3306/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/admin",
        "file:///etc/passwd",
    ]:
        res = client.post(
            f"/api/v1/audits/websites/{website_id}/run",
            headers=headers,
            json={"url": evil_url},
        )
        assert res.status_code == 400

    # Valid public crawl + technical SEO inspection
    import socket

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

    def site_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\nSitemap: https://example.com/sitemap.xml\n")
        if url == "https://example.com":
            return httpx.Response(
                200,
                text=(
                    "<html><head><title>Example</title></head><body><h1>Welcome</h1>"
                    "<a href='/about'>About</a><a href='/broken'>Broken</a><img src='/a.png'></body></html>"
                ),
            )
        if url == "https://example.com/about":
            return httpx.Response(
                200,
                text="<html><head><title>Example</title></head><body><h1>About</h1></body></html>",
            )
        if url == "https://example.com/broken":
            return httpx.Response(404)
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "Client", _mock_httpx(site_handler))
    audit_res = client.post(
        f"/api/v1/audits/websites/{website_id}/run",
        headers=headers,
        json={"url": "https://example.com", "max_pages": 5},
    )
    assert audit_res.status_code == 201
    data = audit_res.json()
    assert data["pages_crawled"] == 3
    assert data["sitemaps_discovered"] == ["https://example.com/sitemap.xml"]
    assert len(data["broken_links"]) == 1
    assert data["signals"]["title"] == "Example"
    assert data["signals"]["images_missing_alt"] == 1
    codes = {i["code"] for i in data["issues"]}
    assert {
        "MISSING_META_DESCRIPTION",
        "MISSING_CANONICAL",
        "IMAGES_MISSING_ALT",
        "BROKEN_PAGE_OR_LINK",
        "DUPLICATE_TITLE",
    }.issubset(codes)

    with TestingSession() as db:
        assert db.query(AuditResult).filter_by(website_id=website_id).count() == 1


def test_cross_tenant_repo_and_connector_security_and_size_limit(
    api_and_db, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify cross-client repo isolation, unauthorized GitHub access, connector error/revocation, and size limits."""
    client, TestingSession = api_and_db
    headers, client_id, website_id = _bootstrap_client_and_website(client)
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}

    # Second agency
    import socket

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

    a2 = client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m4-other", "name": "Other Agency", "owner_email": "o@test.com"},
    ).json()
    other_headers = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}
    exec_headers = {**internal, "X-Agency-Id": headers["X-Agency-Id"], "X-User-Role": "seo_executive"}

    # Connect React & Generic REST connectors
    react_conn = client.post(
        "/api/v1/connectors/cms",
        headers=headers,
        json={
            "client_id": client_id,
            "website_id": website_id,
            "provider": "react",
            "site_url": "https://app.example.com",
            "api_token": "react_tok",
        },
    )
    assert react_conn.status_code == 201
    react_id = react_conn.json()["id"]

    # Unauthorized GitHub org/repo access by seo_executive (lacks repository:read)
    assert (
        client.get(f"/api/v1/github/orgs?client_id={client_id}", headers=exec_headers).status_code
        == 403
    )

    # Cross-agency connector test blocked
    assert client.post(f"/api/v1/connectors/{react_id}/test", headers=other_headers).status_code == 404

    # Connector test failure records error_log
    def fail_health(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    monkeypatch.setattr(httpx, "Client", _mock_httpx(fail_health))
    fail_test = client.post(f"/api/v1/connectors/{react_id}/test", headers=headers)
    assert fail_test.status_code == 502
    with TestingSession() as db:
        integ = db.get(Integration, react_id)
        assert integ is not None
        assert "500" in (integ.error_log or "")

    # Revoked connector cannot be tested or used for content retrieval
    assert client.post(f"/api/v1/connections/{react_id}/revoke", headers=headers).status_code == 200
    assert client.post(f"/api/v1/connectors/{react_id}/test", headers=headers).status_code == 404
    assert client.get(f"/api/v1/connectors/{react_id}/content", headers=headers).status_code == 404

    # Crawler response-size limit (> 5 MB returns 413 BROKEN_PAGE_OR_LINK)
    import socket
    from app.crawler import spider as spider_mod

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )
    monkeypatch.setattr(spider_mod, "MAX_CRAWL_RESPONSE_BYTES", 100)

    def oversized_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="x" * 250)

    monkeypatch.setattr(httpx, "Client", _mock_httpx(oversized_handler))
    oversized_audit = client.post(
        f"/api/v1/audits/websites/{website_id}/run",
        headers=headers,
        json={"url": "https://example.com", "max_pages": 1},
    )
    assert oversized_audit.status_code == 201
    assert oversized_audit.json()["broken_links"][0]["status_code"] == 413
