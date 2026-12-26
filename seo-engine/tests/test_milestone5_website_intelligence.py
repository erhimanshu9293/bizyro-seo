"""Milestone 5 tests: Sitemap index/urlset, JS SPA crawl, redirects, structured data, thin/orphan pages, priority."""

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
from app.crawler.audit_runner import run_technical_site_audit
from app.crawler.sitemap import fetch_and_expand_sitemaps, parse_sitemap_xml
from app.crawler.spider import SsrfBlockedError
from app.db.base import Base
from app.main import app


@pytest.fixture()
def api_client():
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
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


_REAL_HTTPX_CLIENT = httpx.Client


def _mock_httpx(handler):
    class _PatchedClient(_REAL_HTTPX_CLIENT):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    return _PatchedClient


def test_sitemapindex_and_urlset_expansion(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

    index_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <sitemap><loc>https://example.com/sitemap-pages.xml</loc></sitemap>
    </sitemapindex>"""

    pages_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://example.com/</loc></url>
      <url><loc>https://example.com/pricing</loc></url>
      <url><loc>https://example.com/orphan-page</loc></url>
    </urlset>"""

    pages, children = parse_sitemap_xml(index_xml)
    assert pages == []
    assert children == ["https://example.com/sitemap-pages.xml"]

    urls = fetch_and_expand_sitemaps(
        ["https://example.com/sitemap.xml"],
        fetch_fn=lambda u: index_xml if u.endswith("sitemap.xml") else pages_xml,
    )
    assert urls == [
        "https://example.com/",
        "https://example.com/pricing",
        "https://example.com/orphan-page",
    ]


def test_js_spa_crawling_orphan_thin_and_structured_data(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

    sitemap_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://spa.example.com</loc></url>
      <url><loc>https://spa.example.com/features</loc></url>
      <url><loc>https://spa.example.com/orphan-landing</loc></url>
    </urlset>"""

    def http_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\nSitemap: https://spa.example.com/sitemap.xml\n")
        if url.endswith("/sitemap.xml"):
            return httpx.Response(200, text=sitemap_xml)
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "Client", _mock_httpx(http_handler))

    def fake_playwright_render(url: str) -> dict:
        if url == "https://spa.example.com":
            return {
                "status_code": 200,
                "html": (
                    "<html><head><title>SPA Home Page Title</title>"
                    "<script type='application/ld+json'>{broken json</script>"
                    "</head><body><h1>SPA Home</h1><a href='/features'>Features</a></body></html>"
                ),
            }
        return {
            "status_code": 200,
            "html": "<html><head><title>Features Page Title</title></head><body><h1>Features</h1></body></html>",
        }

    report = run_technical_site_audit(
        "https://spa.example.com",
        max_pages=5,
        use_js_rendering=True,
        render_fn=fake_playwright_render,
    )
    assert report["pages_crawled"] == 2
    assert report["orphan_pages"] == ["https://spa.example.com/orphan-landing"]
    codes = [i["code"] for i in report["issues"]]
    assert "INVALID_JSON_LD" in codes
    assert "THIN_CONTENT" in codes
    assert "ORPHAN_PAGE" in codes

    # Prioritized: high severity issues appear before medium/low
    severities = [i["severity"] for i in report["issues"]]
    order = {"high": 0, "medium": 1, "low": 2}
    assert severities == sorted(severities, key=lambda s: order[s])


def test_redirect_chain_and_ssrf_redirect_blocking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

    def redirect_chain_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt") or url.endswith("/sitemap.xml"):
            return httpx.Response(404)
        if url == "http://example.com/start":
            return httpx.Response(301, headers={"Location": "https://example.com/hop1"})
        if url == "https://example.com/hop1":
            return httpx.Response(302, headers={"Location": "https://example.com/final"})
        return httpx.Response(
            200,
            text="<html><head><title>Final Destination Page</title></head><body><h1>Done</h1></body></html>",
        )

    monkeypatch.setattr(httpx, "Client", _mock_httpx(redirect_chain_handler))
    report = run_technical_site_audit("http://example.com/start", max_pages=1)
    codes = {i["code"] for i in report["issues"]}
    assert "INSECURE_HTTP" in codes
    assert "REDIRECT_CHAIN" in codes

    # Redirect pointing to localhost metadata must be blocked by SSRF guard
    def ssrf_redirect_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/robots.txt") or str(request.url).endswith("/sitemap.xml"):
            return httpx.Response(404)
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})

    monkeypatch.setattr(httpx, "Client", _mock_httpx(ssrf_redirect_handler))
    with pytest.raises(SsrfBlockedError):
        run_technical_site_audit("https://example.com/evil-redirect", max_pages=1)


def test_audit_latest_endpoint_and_tenant_isolation(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    internal = {"X-Internal-API-Key": settings.SEO_ENGINE_API_KEY}
    a1 = api_client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m5", "name": "M5 Agency", "owner_email": "m5@test.com"},
    ).json()
    a2 = api_client.post(
        "/api/v1/agencies",
        headers=internal,
        json={"external_id": "ag-m5-b", "name": "Other M5", "owner_email": "m5b@test.com"},
    ).json()
    h1 = {**internal, "X-Agency-Id": str(a1["id"]), "X-User-Role": "agency_owner"}
    h2 = {**internal, "X-Agency-Id": str(a2["id"]), "X-User-Role": "agency_owner"}

    c1 = api_client.post(
        "/api/v1/clients",
        headers=h1,
        json={"external_id": "c-m5", "name": "M5 Client", "email": "c5@test.com"},
    ).json()
    w1 = api_client.post(
        f"/api/v1/clients/{c1['id']}/websites",
        headers=h1,
        json={"external_id": "w-m5", "domain": "m5site.com"},
    ).json()

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )

    def ok_site(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if str(request.url).endswith("/sitemap.xml"):
            return httpx.Response(404)
        return httpx.Response(200, text="<html><head><title>M5 Site Title</title></head><body><h1>Hi</h1></body></html>")

    monkeypatch.setattr(httpx, "Client", _mock_httpx(ok_site))
    run_res = api_client.post(f"/api/v1/audits/websites/{w1['id']}/run", headers=h1, json={})
    assert run_res.status_code == 201

    latest = api_client.get(f"/api/v1/audits/websites/{w1['id']}/latest", headers=h1)
    assert latest.status_code == 200
    assert latest.json()["website_id"] == w1["id"]

    # Cross-agency access to latest audit blocked
    assert api_client.get(f"/api/v1/audits/websites/{w1['id']}/latest", headers=h2).status_code == 404


def test_real_playwright_chromium_spa_rendering_and_ssrf_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Launch real headless Chromium via Playwright to render a JS-mutated SPA and verify SSRF guard."""
    from functools import partial
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import threading
    from app.crawler import renderer as renderer_mod
    from app.crawler.spider import validate_safe_url as real_validate

    # 1. Real SSRF check blocks internal/metadata URLs before launching Chromium
    with pytest.raises(SsrfBlockedError):
        renderer_mod.render_page_with_playwright("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(SsrfBlockedError):
        renderer_mod.render_page_with_playwright("http://127.0.0.1:8000/")

    # 2. Spin up an ephemeral local HTTP server serving a JS-hydrated SPA
    class _SpaHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                b"<html><head><title>Initial</title></head>"
                b"<body><div id='app'>Loading...</div>"
                b"<script>"
                b"document.title = 'Hydrated Real Chromium Title';"
                b"document.getElementById('app').innerHTML = '<h1>Hydrated SPA Heading</h1><a href=\"/features\">Features</a>';"
                b"</script></body></html>"
            )

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), _SpaHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        target_url = f"http://127.0.0.1:{port}/"
        # Allow only this exact test server URL while still blocking all other private/metadata URLs
        monkeypatch.setattr(
            renderer_mod,
            "validate_safe_url",
            lambda u: u if u.startswith(target_url) else real_validate(u),
        )
        result = renderer_mod.render_page_with_playwright(target_url, timeout_ms=10_000)
        assert result["rendered_with_js"] is True
        assert result["status_code"] == 200
        assert "Hydrated Real Chromium Title" in result["html"]
        assert "Hydrated SPA Heading" in result["html"]
    finally:
        server.shutdown()
        server.server_close()
