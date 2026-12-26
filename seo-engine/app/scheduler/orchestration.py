"""Database-backed workflow orchestration, deduplication, and 6 PM reconciliation."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.automation.daily_pipeline import execute_daily_client_pipeline
from app.core.config import settings
from app.models.client import Client, Website
from app.models.workflow import ExecutionLog, WorkflowRun


def get_ist_now() -> datetime:
    """Return current timezone-aware datetime in Asia/Kolkata."""
    return datetime.now(ZoneInfo(settings.SCHEDULER_TIMEZONE))


def get_ist_today() -> date:
    """Return today's calendar date in Asia/Kolkata."""
    return get_ist_now().date()


def record_execution_log(
    db: Session,
    *,
    workflow_run: WorkflowRun,
    stage: str,
    level: str,
    message: str,
    details: dict | None = None,
) -> ExecutionLog:
    """Append an execution log entry for a workflow run."""
    entry = ExecutionLog(
        workflow_run_id=workflow_run.id,
        client_id=workflow_run.client_id,
        website_id=workflow_run.website_id,
        run_date=workflow_run.run_date,
        stage=stage,
        level=level,
        message=message,
        details=details,
    )
    db.add(entry)
    db.flush()
    return entry


def dispatch_daily_workflows(
    db: Session,
    *,
    dispatch_fn: Callable[[int], str | None],
    run_date: date | None = None,
) -> dict:
    """Create and queue one independent WorkflowRun per active client website.

    Enforces uniqueness via (client_id, website_id, run_date) so duplicate daily
    executions are prevented even if triggered multiple times.
    """
    target_date = run_date or get_ist_today()
    active_websites = db.execute(
        select(Website, Client)
        .join(Client, Website.client_id == Client.id)
        .where(
            Client.is_active.is_(True),
            Client.deleted_at.is_(None),
            Website.is_active.is_(True),
            Website.deleted_at.is_(None),
        )
        .order_by(Client.id, Website.id)
    ).all()

    queued_run_ids: list[int] = []
    skipped_duplicates = 0

    for website, client in active_websites:
        existing = db.execute(
            select(WorkflowRun).where(
                WorkflowRun.client_id == client.id,
                WorkflowRun.website_id == website.id,
                WorkflowRun.run_date == target_date,
            )
        ).scalar_one_or_none()

        if existing is not None:
            skipped_duplicates += 1
            continue

        workflow_run = WorkflowRun(
            client_id=client.id,
            website_id=website.id,
            run_date=target_date,
            status="queued",
            attempts=0,
        )
        try:
            with db.begin_nested():
                db.add(workflow_run)
                db.flush()
        except IntegrityError:
            skipped_duplicates += 1
            continue

        task_id = dispatch_fn(workflow_run.id)
        workflow_run.celery_task_id = task_id
        record_execution_log(
            db,
            workflow_run=workflow_run,
            stage="scheduler",
            level="info",
            message=f"Queued daily SEO workflow for {website.domain}",
            details={"celery_task_id": task_id},
        )
        queued_run_ids.append(workflow_run.id)

    db.commit()
    return {
        "run_date": target_date.isoformat(),
        "queued_count": len(queued_run_ids),
        "skipped_duplicates": skipped_duplicates,
        "queued_run_ids": queued_run_ids,
    }


def execute_website_workflow(
    db: Session,
    *,
    workflow_run_id: int,
    pipeline_fn: Callable[..., dict] = execute_daily_client_pipeline,
) -> dict:
    """Execute a single client website workflow independently with error isolation."""
    workflow_run = db.get(WorkflowRun, workflow_run_id)
    if workflow_run is None:
        return {"status": "missing", "workflow_run_id": workflow_run_id}

    if workflow_run.status == "completed":
        return {"status": "already_completed", "workflow_run_id": workflow_run_id}

    client = db.get(Client, workflow_run.client_id)
    website = db.get(Website, workflow_run.website_id)
    if client is None or website is None:
        workflow_run.status = "failed"
        workflow_run.last_error = "Client or website record missing"
        db.commit()
        return {"status": "failed", "workflow_run_id": workflow_run_id}

    workflow_run.status = "running"
    workflow_run.attempts += 1
    if workflow_run.started_at is None:
        workflow_run.started_at = datetime.now(timezone.utc)
    record_execution_log(
        db,
        workflow_run=workflow_run,
        stage="worker",
        level="info",
        message=f"Starting SEO workflow for {website.domain} (attempt {workflow_run.attempts})",
    )
    db.commit()

    try:
        result = pipeline_fn(
            client_id=client.external_id,
            client_name=client.name,
            website_id=website.external_id,
            domain=website.domain,
            run_date=workflow_run.run_date.isoformat(),
        )
        workflow_run.status = "completed"
        workflow_run.completed_at = datetime.now(timezone.utc)
        workflow_run.last_error = None
        record_execution_log(
            db,
            workflow_run=workflow_run,
            stage="worker",
            level="info",
            message=f"Completed SEO workflow for {website.domain}",
            details=result,
        )
        db.commit()
        return {"status": "completed", "workflow_run_id": workflow_run_id}
    except Exception as exc:
        workflow_run.status = "failed"
        workflow_run.last_error = str(exc)
        record_execution_log(
            db,
            workflow_run=workflow_run,
            stage="worker",
            level="error",
            message=f"Failed SEO workflow for {website.domain}: {exc}",
        )
        db.commit()
        raise


def reconcile_pending_and_failed(db: Session, *, run_date: date | None = None) -> dict:
    """5:55 PM IST reconciliation: mark unfinished tasks as pending (never completed)."""
    target_date = run_date or get_ist_today()
    runs = db.execute(
        select(WorkflowRun).where(WorkflowRun.run_date == target_date)
    ).scalars().all()

    marked_pending = 0
    already_failed = 0
    completed = 0

    for run in runs:
        if run.status in ("queued", "running"):
            run.status = "pending"
            marked_pending += 1
            record_execution_log(
                db,
                workflow_run=run,
                stage="reconciliation-6pm",
                level="warning",
                message="Task incomplete at 5:55 PM IST cutoff; marked as pending",
            )
        elif run.status == "pending":
            marked_pending += 1
        elif run.status == "failed":
            already_failed += 1
        elif run.status == "completed":
            completed += 1

    db.commit()
    return {
        "run_date": target_date.isoformat(),
        "completed": completed,
        "pending": marked_pending,
        "failed": already_failed,
    }
