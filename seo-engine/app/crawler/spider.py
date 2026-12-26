"""Polite, SSRF-safe multi-page website crawler with redirect tracing, sitemap expansion, and JS SPA support."""

from __future__ import annotations

from collections import defaultdict, deque
import ipaddress
import socket
import time
from typing import Any, Callable, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
from fastapi import HTTPException, status
import httpx

MAX_CRAWL_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB per page limit
MAX_REDIRECT_HOPS = 5


class SsrfBlockedError(HTTPException):
    """Raised when a URL targets a forbidden scheme, localhost, private IP, or metadata endpoint."""

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def _is_forbidden_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_safe_url(url: str) -> str:
    """Validate URL scheme and resolve DNS to block SSRF against internal/metadata networks."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SsrfBlockedError("Only public http/https URLs are permitted")

    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1", "169.254.169.254") or host.endswith(
        (".local", ".internal")
    ):
        raise SsrfBlockedError(f"Blocked internal/metadata host: {host}")

    try:
        if _is_forbidden_ip(host):
            raise SsrfBlockedError(f"Blocked non-public IP address: {host}")
        return url
    except ValueError:
        pass

    try:
        addr_info = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise SsrfBlockedError(f"DNS resolution failed for {host}: {exc}")

    for item in addr_info:
        ip_str = item[4][0]
        if _is_forbidden_ip(ip_str):
            raise SsrfBlockedError(f"Blocked SSRF target IP {ip_str} for host {host}")

    return url


def _extract_internal_links(html: str, base_url: str, root_host: str) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    links: list[str] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        absolute = urljoin(base_url, href).split("#")[0]
        parsed = urlparse(absolute)
        if parsed.scheme in ("http", "https") and parsed.netloc.lower() == root_host:
            links.append(absolute)
    return links


def _fetch_with_safe_redirects(
    http: httpx.Client, url: str, user_agent: str
) -> dict[str, Any]:
    """Follow redirects manually while validating every hop against SSRF."""
    current = url
    chain: list[str] = []
    seen: set[str] = set()

    for _ in range(MAX_REDIRECT_HOPS + 1):
        validate_safe_url(current)
        if current in seen:
            return {
                "status_code": 310,
                "html": "",
                "redirect_chain": chain,
                "redirect_loop": True,
                "x_robots_tag": None,
            }
        seen.add(current)

        resp = http.get(current, headers={"User-Agent": user_agent})
        if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
            chain.append(current)
            current = urljoin(current, resp.headers["location"])
            continue

        content_len = len(resp.content or b"")
        if content_len > MAX_CRAWL_RESPONSE_BYTES:
            return {
                "status_code": 413,
                "html": "",
                "redirect_chain": chain,
                "redirect_loop": False,
                "x_robots_tag": resp.headers.get("x-robots-tag"),
            }

        return {
            "status_code": resp.status_code,
            "html": resp.text if resp.status_code == 200 else "",
            "redirect_chain": chain,
            "redirect_loop": False,
            "x_robots_tag": resp.headers.get("x-robots-tag"),
        }

    return {
        "status_code": 310,
        "html": "",
        "redirect_chain": chain,
        "redirect_loop": True,
        "x_robots_tag": None,
    }


def crawl_website(
    start_url: str,
    *,
    max_pages: int = 10,
    rate_limit_seconds: float = 0.0,
    use_js_rendering: bool = False,
    render_fn: Optional[Callable[[str], dict[str, Any]]] = None,
    user_agent: str = "BizyroSEOBot/1.0",
) -> dict[str, Any]:
    """Perform SSRF-safe, robots.txt-compliant multi-page crawl with sitemap & SPA support."""
    from app.crawler.sitemap import fetch_and_expand_sitemaps

    safe_start = validate_safe_url(start_url)
    parsed = urlparse(safe_start)
    root_host = parsed.netloc.lower()
    base = f"{parsed.scheme}://{parsed.netloc}"

    rp = RobotFileParser()
    robots_found = False
    discovered_sitemaps: list[str] = []

    with httpx.Client(timeout=10.0, follow_redirects=False) as http:
        try:
            r_resp = http.get(urljoin(base, "/robots.txt"), headers={"User-Agent": user_agent})
            if r_resp.status_code == 200:
                robots_found = True
                lines = r_resp.text.splitlines()
                rp.parse(lines)
                for line in lines:
                    if line.lower().startswith("sitemap:"):
                        discovered_sitemaps.append(line.split(":", 1)[1].strip())
        except httpx.HTTPError:
            pass

        if not discovered_sitemaps:
            default_sm = urljoin(base, "/sitemap.xml")
            try:
                sm_resp = http.get(default_sm, headers={"User-Agent": user_agent})
                if sm_resp.status_code == 200:
                    discovered_sitemaps.append(default_sm)
            except httpx.HTTPError:
                pass

        def _safe_fetch_sitemap(sm_url: str) -> Optional[str]:
            try:
                validate_safe_url(sm_url)
                resp = http.get(sm_url, headers={"User-Agent": user_agent})
            except (SsrfBlockedError, httpx.HTTPError):
                return None
            if resp.status_code != 200 or len(resp.content or b"") > MAX_CRAWL_RESPONSE_BYTES:
                return None
            return resp.text

        sitemap_page_urls = fetch_and_expand_sitemaps(
            discovered_sitemaps,
            fetch_fn=_safe_fetch_sitemap,
        )

        queue: deque[str] = deque([safe_start])
        visited: set[str] = set()
        pages: list[dict[str, Any]] = []
        incoming_links: dict[str, int] = defaultdict(int)

        while queue and len(pages) < max_pages:
            current_url = queue.popleft()
            if current_url in visited:
                continue
            visited.add(current_url)

            if robots_found and not rp.can_fetch(user_agent, current_url):
                pages.append({
                    "url": current_url,
                    "blocked_by_robots": True,
                    "status_code": None,
                    "html": "",
                    "redirect_chain": [],
                    "redirect_loop": False,
                })
                continue

            if rate_limit_seconds > 0 and len(pages) > 0:
                time.sleep(rate_limit_seconds)

            try:
                if use_js_rendering:
                    if render_fn is None:
                        from app.crawler.renderer import render_page_with_playwright

                        rendered = render_page_with_playwright(current_url)
                    else:
                        rendered = render_fn(current_url)
                    fetched = {
                        "status_code": rendered.get("status_code"),
                        "html": rendered.get("html", ""),
                        "redirect_chain": [],
                        "redirect_loop": False,
                        "x_robots_tag": None,
                    }
                else:
                    fetched = _fetch_with_safe_redirects(http, current_url, user_agent)

                pages.append({
                    "url": current_url,
                    "blocked_by_robots": False,
                    **fetched,
                })
                if fetched["status_code"] == 200 and fetched["html"]:
                    for link in _extract_internal_links(fetched["html"], current_url, root_host):
                        incoming_links[link.rstrip("/")] += 1
                        if link not in visited:
                            queue.append(link)
            except httpx.HTTPError:
                pages.append({
                    "url": current_url,
                    "blocked_by_robots": False,
                    "status_code": 0,
                    "html": "",
                    "redirect_chain": [],
                    "redirect_loop": False,
                })

    return {
        "start_url": safe_start,
        "robots_txt_found": robots_found,
        "sitemaps_discovered": discovered_sitemaps,
        "sitemap_page_urls": sitemap_page_urls,
        "incoming_links": dict(incoming_links),
        "pages": pages,
    }
