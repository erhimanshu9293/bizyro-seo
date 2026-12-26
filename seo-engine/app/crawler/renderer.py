"""Playwright headless browser renderer for JavaScript SPA crawling."""

from __future__ import annotations

from typing import Any

from app.crawler.spider import validate_safe_url


def render_page_with_playwright(url: str, *, timeout_ms: int = 15_000) -> dict[str, Any]:
    """Render a JS-heavy SPA page using Playwright Chromium with SSRF route guards."""
    safe_url = validate_safe_url(url)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Install 'playwright' and run 'playwright install chromium'."
        ) from exc

    console_errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="BizyroSEOBot/1.0")
        page = context.new_page()

        def _ssrf_route_guard(route) -> None:
            try:
                validate_safe_url(route.request.url)
                route.continue_()
            except Exception:
                route.abort()

        page.route("**/*", _ssrf_route_guard)
        page.on(
            "console",
            lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
        )
        response = page.goto(safe_url, wait_until="networkidle", timeout=timeout_ms)
        html = page.content()
        status_code = response.status if response else None
        browser.close()

    return {
        "url": safe_url,
        "status_code": status_code,
        "html": html,
        "rendered_with_js": True,
        "console_errors": console_errors,
    }
