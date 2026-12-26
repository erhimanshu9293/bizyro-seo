"""Render daily SEO reports into WhatsApp-ready text and Email HTML."""

from __future__ import annotations

from typing import Any


def render_morning_plan_text(plan: dict[str, Any]) -> str:
    lines = [
        f"Bizyro AI – Daily 10:00 AM IST Work Plan ({plan['run_date']})",
        f"Websites scheduled today: {plan['total_websites']}",
    ]
    for item in plan.get("work_plan", []):
        lines.append(
            f"- {item['client_name']} ({item['domain']}): {', '.join(item['planned_engines'])}"
        )
    return "\n".join(lines)


def render_daily_summary_text(report: dict[str, Any]) -> str:
    if report["report_type"] == "owner_daily":
        t = report["totals"]
        lines = [
            f"Bizyro AI – 6:00 PM IST Owner Report ({report['run_date']})",
            f"Clients: {t['clients']} | Websites: {t['websites']} | Completed: {t['completed']} | Pending: {t['pending']} | Failed: {t['failed']}",
        ]
        for c in report.get("clients", []):
            s = c["summary"]
            lines.append(
                f"- {c['client_name']}: {s['completed']} completed, {s['pending']} pending, {s['failed']} failed"
            )
        return "\n".join(lines)

    s = report["summary"]
    lines = [
        f"Bizyro AI – Daily SEO Report for {report['client_name']} ({report['run_date']})",
        f"Websites: {s['total_websites']} | Completed: {s['completed']} | Pending: {s['pending']} | Failed: {s['failed']}",
    ]
    for w in report.get("websites", []):
        lines.append(f"- {w['domain']}: {w['status']}")
    return "\n".join(lines)


def render_daily_summary_html(report: dict[str, Any]) -> str:
    text = render_daily_summary_text(report)
    escaped = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"<html><body><pre style='font-family:sans-serif'>{escaped}</pre></body></html>"
