"""Background Celery tasks for 10:00 AM IST autonomous SEO kickoff, execution, and 6 PM reconciliation."""

from __future__ import annotations

from datetime import date
from typing import Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_seo_manager_orchestration
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.agency import Agency
from app.models.operations import Report
from app.models.workflow import WorkflowRun
from app.notifications.dispatcher import dispatch_report_notifications
from app.reporting.aggregator import aggregate_morning_work_plan
from app.reporting.generator import render_morning_plan_html, render_morning_plan_text
from app.scheduler.celery_app import celery_app
from app.scheduler.orchestration import (
    dispatch_daily_workflows,
    get_ist_today,
    reconcile_pending_and_failed,
)


def run_10am_kickoff_and_morning_report(
    db: Session,
    *,
    dispatch_fn: Callable[[int], str | None],
    run_date: Optional[date] = None,
) -> dict:
    """10:00 AM IST: dispatch all active client workflows and send Morning Work Plan report."""
    target_date = run_date or get_ist_today()
    dispatch_summary = dispatch_daily_workflows(db, dispatch_fn=dispatch_fn, run_date=target_date)

    agencies = db.execute(select(Agency).where(Agency.is_active.is_(True))).scalars().all()
    morning_reports_sent = 0
    for agency in agencies:
        plan = aggregate_morning_work_plan(db, agency_id=agency.id, run_date=target_date)
        if plan["total_websites"] == 0:
            continue
        db.add(
            Report(
                agency_id=agency.id,
                client_id=None,
                report_type="morning_plan",
                report_date=target_date,
                payload_json=plan,
            )
        )
        db.commit()

        text_body = render_morning_plan_text(plan)
        html_body = render_morning_plan_html(plan)
        dispatch_report_notifications(
            db,
            agency_id=agency.id,
            client_id=None,
            recipient_email=agency.owner_email,
            recipient_whatsapp=None,
            subject=f"Bizyro AI 10:00 AM IST Work Plan ({target_date.isoformat()})",
            text_body=text_body,
            html_body=html_body,
        )
        morning_reports_sent += 1

    return {**dispatch_summary, "morning_reports_sent": morning_reports_sent}


@celery_app.task(name="app.scheduler.tasks.seo_tasks.run_daily_seo_for_all_clients")
def run_daily_seo_for_all_clients() -> dict:
    """10:00 AM IST task: dispatch independent workflows & send morning work plan."""
    with SessionLocal() as db:
        return run_10am_kickoff_and_morning_report(
            db,
            dispatch_fn=lambda run_id: execute_single_website_seo.delay(run_id).id,
        )


@celery_app.task(
    bind=True,
    name="app.scheduler.tasks.seo_tasks.execute_single_website_seo",
    max_retries=settings.CELERY_MAX_RETRIES,
    default_retry_delay=60,
)
def execute_single_website_seo(self, workflow_run_id: int) -> dict:
    """Execute autonomous SEO/AEO/GEO agent orchestration for a single client website."""
    with SessionLocal() as db:
        wf_run = db.get(WorkflowRun, workflow_run_id)
        if wf_run is None:
            return {"status": "missing", "workflow_run_id": workflow_run_id}
        try:
            return run_seo_manager_orchestration(
                db,
                website_id=wf_run.website_id,
                run_date=wf_run.run_date,
            )
        except Exception as exc:
            raise self.retry(exc=exc)


from app.agents.orchestrator import retry_failed_tasks_in_run, run_seo_manager_orchestration
from app.scheduler.orchestration import record_execution_log

WAVE_SLOTS: dict[str, list[str]] = {
    "wave_1": ["website_audit_agent", "sitemap_agent", "performance_agent", "drift_monitor_agent"],
    "wave_2": ["technical_seo_agent", "schema_agent", "keyword_research_agent"],
    "wave_3": ["content_research_agent", "internal_linking_agent", "local_seo_agent"],
    "wave_4": ["aeo_agent", "geo_agent", "agentic_readiness_agent", "backlinks_agent"],
    "wave_5": ["verification_agent", "reporting_agent"],
}


def run_wave_slot_for_all_clients(
    db: Session,
    *,
    wave_name: str,
    run_date: Optional[date] = None,
) -> dict:
    """Execute or log a scheduled workday agent wave across today's active WorkflowRuns."""
    if wave_name not in WAVE_SLOTS:
        raise ValueError(f"Unknown wave slot: {wave_name}")
    target_date = run_date or get_ist_today()
    runs = db.execute(
        select(WorkflowRun).where(WorkflowRun.run_date == target_date)
    ).scalars().all()
    agents = WAVE_SLOTS[wave_name]
    processed = 0
    for wf_run in runs:
        record_execution_log(
            db,
            workflow_run=wf_run,
            stage=f"shift-{wave_name}",
            level="info",
            message=f"Scheduled {wave_name} slot triggered ({', '.join(agents)})",
            details={"wave": wave_name, "agents": agents},
        )
        if wave_name == "wave_5" and wf_run.status == "failed":
            retry_failed_tasks_in_run(db, workflow_run_id=wf_run.id)
        elif wf_run.status in ("queued", "pending"):
            run_seo_manager_orchestration(
                db,
                website_id=wf_run.website_id,
                run_date=target_date,
            )
        processed += 1
    db.commit()
    return {
        "run_date": target_date.isoformat(),
        "wave": wave_name,
        "agents": agents,
        "processed_runs": processed,
    }


@celery_app.task(name="app.scheduler.tasks.seo_tasks.run_scheduled_agent_wave")
def run_scheduled_agent_wave(wave_name: str) -> dict:
    """Run a scheduled 10:00 AM – 6:30 PM IST agent shift slot."""
    with SessionLocal() as db:
        return run_wave_slot_for_all_clients(db, wave_name=wave_name)


@celery_app.task(name="app.scheduler.tasks.seo_tasks.reconcile_incomplete_tasks")
def reconcile_incomplete_tasks() -> dict:
    """6:00 PM IST task: reconcile incomplete tasks as pending or failed."""
    with SessionLocal() as db:
        return reconcile_pending_and_failed(db)
