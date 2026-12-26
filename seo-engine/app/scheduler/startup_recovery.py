"""Runtime startup recovery for Google Colab and ephemeral worker restarts."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.workflow import WorkflowRun
from app.scheduler.orchestration import (
    dispatch_daily_workflows,
    get_ist_now,
    record_execution_log,
)


def run_startup_recovery(
    db: Session,
    *,
    dispatch_fn: Callable[[int], str | None],
    now_ist: datetime | None = None,
    catchup_policy: str | None = None,
) -> dict:
    """Recover eligible pending jobs and apply configurable catch-up policy on boot.

    Policies:
    - 'skip': Do not recover or catch up on startup.
    - 'recover_pending_only': Re-dispatch existing 'pending'/'queued' runs for today.
    - 'recover_and_catchup': Re-dispatch existing 'pending'/'queued' runs AND, if
      today's 10:00 AM IST window has passed (10:00 <= time < 18:00), dispatch
      missing active client websites without duplicating existing runs.
    """
    policy = catchup_policy or settings.STARTUP_CATCHUP_POLICY
    current_ist = now_ist or get_ist_now()
    today = current_ist.date()

    if policy == "skip":
        return {"policy": policy, "run_date": today.isoformat(), "recovered": 0, "caught_up": 0}

    existing_runs = db.execute(
        select(WorkflowRun).where(WorkflowRun.run_date == today)
    ).scalars().all()

    recovered_ids: list[int] = []
    for run in existing_runs:
        if run.status in ("pending", "queued"):
            task_id = dispatch_fn(run.id)
            run.status = "queued"
            run.celery_task_id = task_id
            record_execution_log(
                db,
                workflow_run=run,
                stage="startup-recovery",
                level="info",
                message="Recovered eligible pending/queued workflow on startup",
                details={"celery_task_id": task_id, "policy": policy},
            )
            recovered_ids.append(run.id)

    db.commit()

    caught_up_count = 0
    current_time = current_ist.time()
    within_daily_window = time(10, 0) <= current_time < time(18, 0)

    if policy == "recover_and_catchup" and within_daily_window:
        dispatch_summary = dispatch_daily_workflows(
            db,
            dispatch_fn=dispatch_fn,
            run_date=today,
        )
        caught_up_count = dispatch_summary["queued_count"]

    return {
        "policy": policy,
        "run_date": today.isoformat(),
        "recovered": len(recovered_ids),
        "recovered_run_ids": recovered_ids,
        "caught_up": caught_up_count,
    }
