"""Celery Beat periodic schedule definitions (Asia/Kolkata).

Full daily autonomous employee shift (10:00 AM -> 6:30 PM IST):
- 10:00 AM IST: Morning Work Plan email + Wave 1 (Crawl, Sitemap, Performance, Drift)
- 11:30 AM IST: Wave 2 (Technical SEO, Schema, Keyword Research)
- 01:30 PM IST: Wave 3 (Content Research, Internal Linking, Local SEO / GBP)
- 03:30 PM IST: Wave 4 (AEO, GEO, Agentic Readiness, Backlinks)
- 05:00 PM IST: Wave 5 (Verification Gate + retry eligible failed tasks)
- 06:00 PM IST: Reconcile any incomplete tasks as pending/failed (never mark completed)
- 06:30 PM IST: Generate & email Owner Consolidated Report + isolated Client Daily Reports
"""

from celery.schedules import crontab

CELERY_BEAT_SCHEDULE = {
    # 10:00 AM IST: Kickoff daily workflows, send Morning Work Plan, and run Wave 1
    "daily-client-seo-10am-ist": {
        "task": "app.scheduler.tasks.seo_tasks.run_daily_seo_for_all_clients",
        "schedule": crontab(hour=10, minute=0),
    },
    # 11:30 AM IST: Wave 2 — Technical SEO, Schema & Keyword Research
    "daily-wave2-1130am-ist": {
        "task": "app.scheduler.tasks.seo_tasks.run_scheduled_agent_wave",
        "schedule": crontab(hour=11, minute=30),
        "args": ("wave_2",),
    },
    # 01:30 PM IST: Wave 3 — Content Research, Internal Linking & Local SEO / GBP
    "daily-wave3-130pm-ist": {
        "task": "app.scheduler.tasks.seo_tasks.run_scheduled_agent_wave",
        "schedule": crontab(hour=13, minute=30),
        "args": ("wave_3",),
    },
    # 03:30 PM IST: Wave 4 — AEO, GEO, Agentic Readiness & Backlinks
    "daily-wave4-330pm-ist": {
        "task": "app.scheduler.tasks.seo_tasks.run_scheduled_agent_wave",
        "schedule": crontab(hour=15, minute=30),
        "args": ("wave_4",),
    },
    # 05:00 PM IST: Wave 5 — Verification Gate & retry eligible failed tasks
    "daily-wave5-verify-5pm-ist": {
        "task": "app.scheduler.tasks.seo_tasks.run_scheduled_agent_wave",
        "schedule": crontab(hour=17, minute=0),
        "args": ("wave_5",),
    },
    # 06:00 PM IST: Reconcile pending and failed tasks (never mark incomplete as completed)
    "daily-reconcile-6pm-ist": {
        "task": "app.scheduler.tasks.seo_tasks.reconcile_incomplete_tasks",
        "schedule": crontab(hour=18, minute=0),
    },
    # 06:30 PM IST: Generate and dispatch consolidated owner & individual client email reports
    "daily-reports-630pm-ist": {
        "task": "app.scheduler.tasks.report_tasks.send_daily_reports",
        "schedule": crontab(hour=18, minute=30),
    },
}
