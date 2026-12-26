"""Browser E2E verification for Bizyro AI Agency Control Panel (/) in real headless Chromium."""

from __future__ import annotations

from pathlib import Path
import socket
import subprocess
import time

from playwright.sync_api import sync_playwright


def test_agency_control_panel_in_chromium() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    proc = subprocess.Popen(
        ["npx", "next", "start", "-p", str(port), "-H", "127.0.0.1"],
        cwd=str(frontend_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    for _ in range(30):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                break
        except OSError:
            time.sleep(0.3)

    console_errors: list[str] = []
    page_errors: list[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
            assert "BIZYRO AI" in page.content()
            assert "Agency Command Center" in page.content()

            # Verify Command Center card -> Google Business Profile -> Pilot Audit Check
            page.set_viewport_size({"width": 1440, "height": 900})
            page.get_by_role("button", name="Google Profiles Connect GBP").click()
            assert "Bizyro Technologies Pvt. Ltd." in page.get_by_test_id("active-section-panel").inner_text()
            page.get_by_role("button", name="Run Read-Only Local SEO Check").click()
            page.get_by_test_id("gbp-pilot-status").wait_for(timeout=3000)

            # Verify Agency Overview -> Add Client -> Connect Website -> Connect GMB modals
            page.get_by_role("button", name="Agency Overview", exact=True).click()
            page.get_by_role("button", name="Add Client").click()
            dialog = page.get_by_role("dialog", name="Add New Client")
            dialog.get_by_placeholder("e.g., Sharma Dental Clinic").fill("CodeEra Demo Client")
            dialog.get_by_placeholder("e.g., Healthcare, Real Estate").fill("IT Services")
            dialog.get_by_placeholder("e.g., Hisar, Haryana").fill("Hisar, Haryana")
            dialog.get_by_role("button", name="Save Client").click()
            assert "CodeEra Demo Client" in page.get_by_test_id("active-section-panel").inner_text()

            page.get_by_role("button", name="Connect Website").first.click()
            web_dialog = page.get_by_role("dialog", name="Connect Website")
            web_dialog.get_by_placeholder("https://clientwebsite.com", exact=True).fill("https://codeerademo.com")
            web_dialog.get_by_role("button", name="Connect Website").click()
            assert "codeerademo.com" in page.get_by_test_id("active-section-panel").inner_text()

            page.get_by_role("button", name="Connect Google Business Profile").first.click()
            gmb_dialog = page.get_by_role("dialog", name="Connect Google Business Profile")
            gmb_dialog.get_by_placeholder("https://share.google/...").fill("https://share.google/demo")
            gmb_dialog.get_by_role("button", name="Save GMB Profile").click()
            assert "GMB Saved" in page.get_by_test_id("active-section-panel").inner_text()

            page.screenshot(
                path="/Users/apple/.gemini/antigravity/brain/99d9d4a4-2730-43ed-a35b-eac05158aa33/control_panel_preview.png",
                full_page=True,
            )

            # Verify Website Management dedicated view + screenshot
            page.get_by_role("button", name="Website Management", exact=True).click()
            assert "Add / Connect Website" in page.get_by_test_id("active-section-panel").inner_text()
            assert "Website Connections" in page.get_by_test_id("active-section-panel").inner_text()
            page.screenshot(
                path="/Users/apple/.gemini/antigravity/brain/99d9d4a4-2730-43ed-a35b-eac05158aa33/websites_view_preview.png",
                full_page=True,
            )

            # Verify Google Business Profile dedicated view + screenshot
            page.get_by_role("button", name="Google Business Profile", exact=True).click()
            assert "Connect with Google" in page.get_by_test_id("active-section-panel").inner_text()
            page.screenshot(
                path="/Users/apple/.gemini/antigravity/brain/99d9d4a4-2730-43ed-a35b-eac05158aa33/gmb_view_preview.png",
                full_page=True,
            )

            # Verify all 12 navigation items render cleanly
            for nav_name in [
                "Agency Overview",
                "Client Management",
                "Website Management",
                "SEO / AEO / GEO",
                "Keyword & Competitor Intelligence",
                "Content Management",
                "AI Agent Workforce",
                "Approval & Execution",
                "Reports & Analytics",
                "API & Integration Settings",
                "System Settings",
            ]:
                page.get_by_role("button", name=nav_name, exact=True).click()
                assert page.get_by_test_id("active-section-panel").is_visible()

            browser.close()

        unexpected_console_errors = [e for e in console_errors if "ERR_CONNECTION_REFUSED" not in e]
        assert unexpected_console_errors == []
        assert page_errors == []
    finally:
        proc.terminate()
        proc.wait(timeout=5)
