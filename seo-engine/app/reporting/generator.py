"""Render daily SEO reports into WhatsApp-ready text and branded Email HTML."""

from __future__ import annotations

from html import escape
from typing import Any


def _esc(value: Any) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def _human_agent_name(raw: str) -> str:
    label = raw.replace("_agent", "").replace("_", " ").strip()
    acronyms = {"seo": "SEO", "aeo": "AEO", "geo": "GEO", "gbp": "GBP", "api": "API"}
    return " ".join(acronyms.get(p.lower(), p.capitalize()) for p in label.split()) or raw


def _status_badge(status: str) -> str:
    s = (status or "pending").lower()
    if s == "completed":
        bg, fg, label = "#dcfce7", "#166534", "COMPLETED"
    elif s == "failed":
        bg, fg, label = "#fee2e2", "#991b1b", "FAILED"
    elif s == "running":
        bg, fg, label = "#e0e7ff", "#3730a3", "RUNNING"
    else:
        bg, fg, label = "#fef3c7", "#92400e", "PENDING"
    return (
        f'<span style="display:inline-block;padding:4px 10px;border-radius:999px;'
        f'background:{bg};color:{fg};font-size:11px;font-weight:700;'
        f'letter-spacing:0.4px;white-space:nowrap;">{label}</span>'
    )


def _kpi_card(label: str, value: Any, accent: str, bg: str = "#f8fafc") -> str:
    return (
        f'<td style="width:25%;padding:6px;">'
        f'<div style="background:{bg};border:1px solid #e2e8f0;border-top:3px solid {accent};'
        f'border-radius:10px;padding:14px 10px;text-align:center;">'
        f'<div style="font-size:22px;font-weight:800;color:#0f172a;line-height:1.2;">{_esc(value)}</div>'
        f'<div style="font-size:11px;font-weight:600;color:#64748b;margin-top:4px;'
        f'text-transform:uppercase;letter-spacing:0.5px;">{_esc(label)}</div>'
        f'</div></td>'
    )


def _wrap_email(*, badge: str, title: str, subtitle: str, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1.0" />
  <title>{_esc(title)}</title>
</head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0f172a;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background:#f1f5f9;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width:640px;background:#ffffff;border-radius:16px;overflow:hidden;border:1px solid #e2e8f0;box-shadow:0 4px 20px rgba(15,23,42,0.06);">
          <tr>
            <td style="background:linear-gradient(135deg,#0f172a 0%,#312e81 60%,#6d28d9 100%);padding:26px 28px;color:#ffffff;">
              <div style="font-size:11px;font-weight:700;letter-spacing:1px;text-transform:uppercase;color:#c4b5fd;margin-bottom:8px;">
                {_esc(badge)}
              </div>
              <div style="font-size:22px;font-weight:800;line-height:1.25;margin:0;">
                {_esc(title)}
              </div>
              <div style="font-size:13px;color:#e2e8f0;margin-top:6px;">
                {_esc(subtitle)}
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:24px 28px;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="background:#f8fafc;border-top:1px solid #e2e8f0;padding:16px 28px;font-size:12px;color:#64748b;text-align:center;">
              <strong style="color:#334155;">Bizyro AI</strong> &middot; Autonomous Search Growth Platform (SEO &middot; AEO &middot; GEO &middot; Local SEO)<br/>
              <span style="font-size:11px;color:#94a3b8;">Daily shift: 10:00 AM &rarr; 6:30 PM IST &middot; Verified database records only &middot; No fabricated metrics.</span>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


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


def render_morning_plan_html(plan: dict[str, Any]) -> str:
    items = plan.get("work_plan", [])
    rows_html = ""
    for item in items:
        engines = "".join(
            f'<span style="display:inline-block;margin:2px 4px 2px 0;padding:3px 8px;'
            f'border-radius:6px;background:#eef2ff;color:#4338ca;font-size:11px;font-weight:600;">'
            f'{_esc(eng)}</span>'
            for eng in item.get("planned_engines", ["SEO", "AEO", "GEO", "Local SEO"])
        )
        rows_html += (
            f'<tr>'
            f'<td style="padding:12px 10px;border-bottom:1px solid #e2e8f0;font-size:13px;font-weight:600;color:#0f172a;">'
            f'{_esc(item["client_name"])}<br/>'
            f'<span style="font-size:12px;font-weight:500;color:#4f46e5;">{_esc(item["domain"])}</span>'
            f'</td>'
            f'<td style="padding:12px 10px;border-bottom:1px solid #e2e8f0;">{engines}</td>'
            f'<td style="padding:12px 10px;border-bottom:1px solid #e2e8f0;text-align:right;">'
            f'{_status_badge("running")}</td>'
            f'</tr>'
        )
    if not rows_html:
        rows_html = (
            '<tr><td colspan="3" style="padding:18px;text-align:center;color:#64748b;font-size:13px;">'
            'No active client websites scheduled for today.</td></tr>'
        )

    body = f"""
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin-bottom:18px;">
        <tr>
          {_kpi_card("Websites", plan.get("total_websites", 0), "#6d28d9", "#f5f3ff")}
          {_kpi_card("AI Agents", 16, "#2563eb", "#eff6ff")}
          {_kpi_card("Engines", 4, "#059669", "#ecfdf5")}
          {_kpi_card("Evening Report", "6:30 PM", "#d97706", "#fffbeb")}
        </tr>
      </table>

      <div style="font-size:14px;font-weight:700;color:#0f172a;margin:6px 0 10px;">
        Scheduled Client Websites
      </div>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
        <thead>
          <tr style="background:#f8fafc;">
            <th align="left" style="padding:10px;font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;border-bottom:1px solid #e2e8f0;">Client / Website</th>
            <th align="left" style="padding:10px;font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;border-bottom:1px solid #e2e8f0;">Planned Work</th>
            <th align="right" style="padding:10px;font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;border-bottom:1px solid #e2e8f0;">Status</th>
          </tr>
        </thead>
        <tbody>{rows_html}</tbody>
      </table>

      <div style="margin-top:18px;padding:12px 14px;background:#f8fafc;border-left:3px solid #6d28d9;border-radius:6px;font-size:12px;color:#475569;line-height:1.5;">
        <strong>Today's Autonomous Shift (IST):</strong><br/>
        10:00 AM Kickoff &amp; Wave 1 &rarr; 11:30 AM Technical &amp; Keywords &rarr; 1:30 PM Content &amp; Local SEO &rarr; 3:30 PM AEO/GEO/Backlinks &rarr; 5:00 PM Verification &rarr; 6:00 PM Reconcile &rarr; <strong>6:30 PM Final Report</strong>.
      </div>
    """
    return _wrap_email(
        badge="Bizyro AI &middot; 10:00 AM IST Kickoff",
        title=f"Daily Work Plan — {plan['run_date']}",
        subtitle=f"{plan.get('total_websites', 0)} active website(s) queued across SEO, AEO, GEO & Local SEO.",
        body_html=body,
    )


def render_daily_summary_text(report: dict[str, Any]) -> str:
    if report["report_type"] == "owner_daily":
        t = report["totals"]
        lines = [
            f"Bizyro AI – 6:30 PM IST Owner Report ({report['run_date']})",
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


def _render_owner_daily_html(report: dict[str, Any]) -> str:
    t = report["totals"]
    rows_html = ""
    for c in report.get("clients", []):
        for w in c.get("websites", []):
            tasks = w.get("tasks", [])
            t_done = sum(1 for tk in tasks if tk.get("status") == "completed")
            t_fail = sum(1 for tk in tasks if tk.get("status") == "failed")
            t_total = len(tasks)
            task_note = f"{t_done}/{t_total} agents done" if t_total else "No tasks logged"
            if t_fail:
                task_note += f' <span style="color:#b91c1c;">({t_fail} failed)</span>'
            err_html = ""
            if w.get("last_error"):
                err_html = f'<div style="font-size:11px;color:#b91c1c;margin-top:3px;">{_esc(w["last_error"][:140])}</div>'
            rows_html += (
                f'<tr>'
                f'<td style="padding:12px 10px;border-bottom:1px solid #e2e8f0;font-size:13px;">'
                f'<strong style="color:#0f172a;">{_esc(c["client_name"])}</strong><br/>'
                f'<span style="font-size:12px;color:#4f46e5;">{_esc(w["domain"])}</span>{err_html}'
                f'</td>'
                f'<td style="padding:12px 10px;border-bottom:1px solid #e2e8f0;font-size:12px;color:#334155;">{task_note}</td>'
                f'<td style="padding:12px 10px;border-bottom:1px solid #e2e8f0;text-align:right;">{_status_badge(w.get("status", "pending"))}</td>'
                f'</tr>'
            )
    if not rows_html:
        rows_html = (
            '<tr><td colspan="3" style="padding:18px;text-align:center;color:#64748b;font-size:13px;">'
            'No active client websites found for this date.</td></tr>'
        )

    body = f"""
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin-bottom:20px;">
        <tr>
          {_kpi_card("Websites", t["websites"], "#6d28d9", "#f5f3ff")}
          {_kpi_card("Completed", t["completed"], "#16a34a", "#f0fdf4")}
          {_kpi_card("Pending", t["pending"], "#d97706", "#fffbeb")}
          {_kpi_card("Failed", t["failed"], "#dc2626", "#fef2f2")}
        </tr>
      </table>

      <div style="font-size:14px;font-weight:700;color:#0f172a;margin:4px 0 10px;">
        Consolidated Client Summary ({_esc(t["clients"])} client(s))
      </div>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
        <thead>
          <tr style="background:#f8fafc;">
            <th align="left" style="padding:10px;font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;border-bottom:1px solid #e2e8f0;">Client / Website</th>
            <th align="left" style="padding:10px;font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;border-bottom:1px solid #e2e8f0;">Agent Tasks</th>
            <th align="right" style="padding:10px;font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:0.5px;border-bottom:1px solid #e2e8f0;">Status</th>
          </tr>
        </thead>
        <tbody>{rows_html}</tbody>
      </table>

      <div style="margin-top:18px;padding:12px 14px;background:#f8fafc;border-left:3px solid #4f46e5;border-radius:6px;font-size:12px;color:#475569;line-height:1.5;">
        <strong>Honesty Guarantee:</strong> Incomplete tasks are explicitly reported as <strong>PENDING</strong> or <strong>FAILED</strong> and are never marked completed. Live rankings, traffic, and review counts are only shown after verified OAuth/provider sync.
      </div>
    """
    return _wrap_email(
        badge="Bizyro AI &middot; 6:30 PM IST Agency Owner Report",
        title=f"Daily Growth Summary — {report['run_date']}",
        subtitle=f"{t['clients']} client(s) &middot; {t['websites']} website(s) monitored today.",
        body_html=body,
    )


def _render_client_daily_html(report: dict[str, Any]) -> str:
    s = report["summary"]
    sections_html = ""
    for w in report.get("websites", []):
        tasks = w.get("tasks", [])
        task_rows = ""
        for tk in tasks:
            err_line = ""
            if tk.get("error"):
                err_line = f'<div style="font-size:11px;color:#b91c1c;margin-top:2px;">{_esc(tk["error"][:120])}</div>'
            task_rows += (
                f'<tr>'
                f'<td style="padding:9px 10px;border-bottom:1px solid #f1f5f9;font-size:12px;color:#1e293b;">'
                f'{_esc(_human_agent_name(tk.get("agent_name", "")))}{err_line}</td>'
                f'<td style="padding:9px 10px;border-bottom:1px solid #f1f5f9;text-align:right;">'
                f'{_status_badge(tk.get("status", "pending"))}</td>'
                f'</tr>'
            )
        if not task_rows:
            task_rows = (
                '<tr><td colspan="2" style="padding:14px;text-align:center;color:#64748b;font-size:12px;">'
                'No agent task records logged yet for today.</td></tr>'
            )

        sections_html += f"""
        <div style="margin-top:18px;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
          <div style="background:#f8fafc;padding:12px 14px;border-bottom:1px solid #e2e8f0;">
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
              <tr>
                <td style="font-size:14px;font-weight:700;color:#0f172a;">{_esc(w["domain"])}</td>
                <td align="right">{_status_badge(w.get("status", "pending"))}</td>
              </tr>
            </table>
          </div>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
            <tbody>{task_rows}</tbody>
          </table>
        </div>
        """

    body = f"""
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin-bottom:12px;">
        <tr>
          {_kpi_card("Websites", s["total_websites"], "#6d28d9", "#f5f3ff")}
          {_kpi_card("Completed", s["completed"], "#16a34a", "#f0fdf4")}
          {_kpi_card("Pending", s["pending"], "#d97706", "#fffbeb")}
          {_kpi_card("Failed", s["failed"], "#dc2626", "#fef2f2")}
        </tr>
      </table>
      {sections_html}
      <div style="margin-top:18px;padding:12px 14px;background:#eef2ff;border-radius:8px;font-size:12px;color:#3730a3;line-height:1.5;">
        This report contains <strong>only</strong> data for <strong>{_esc(report["client_name"])}</strong>. Any high-risk website or publishing changes always require your approval before going live.
      </div>
    """
    return _wrap_email(
        badge="Bizyro AI &middot; Client Daily SEO Report",
        title=report["client_name"],
        subtitle=f"SEO &middot; AEO &middot; GEO &middot; Local SEO Activity ({report['run_date']})",
        body_html=body,
    )


def render_daily_summary_html(report: dict[str, Any]) -> str:
    if report["report_type"] == "owner_daily":
        return _render_owner_daily_html(report)
    return _render_client_daily_html(report)
