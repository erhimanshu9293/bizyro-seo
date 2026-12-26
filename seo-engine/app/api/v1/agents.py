"""SEO Manager & Specialist Agent orchestration API endpoints."""

from __future__ import annotations

from datetime import date
from typing import Optional

import json

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import (
    retry_failed_tasks_in_run,
    run_seo_manager_orchestration,
)
from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.models.client import Website
from app.models.operations import WorkflowTask
from app.models.workflow import ExecutionLog, WorkflowRun

router = APIRouter()


def _get_authorized_website(db: Session, tenant: TenantContext, website_id: int) -> Website:
    website = db.execute(
        select(Website).where(
            Website.id == website_id,
            Website.agency_id == tenant.agency_id,
            Website.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if website is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")
    get_authorized_client(db, tenant, website.client_id)
    return website


class RunAgentOrchestrationRequest(BaseModel):
    run_date: Optional[date] = None
    robots_txt: str = ""


@router.post("/websites/{website_id}/run", status_code=status.HTTP_201_CREATED)
def trigger_agent_orchestration(
    website_id: int,
    payload: RunAgentOrchestrationRequest = RunAgentOrchestrationRequest(),
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Start the SEO Manager Agent workflow for a website and return all task statuses/findings."""
    website = _get_authorized_website(db, tenant, website_id)
    return run_seo_manager_orchestration(
        db,
        website_id=website.id,
        run_date=payload.run_date,
        robots_txt=payload.robots_txt,
    )


@router.get("/websites/{website_id}/runs")
def list_website_agent_runs(
    website_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """List workflow runs for a website."""
    website = _get_authorized_website(db, tenant, website_id)
    runs = db.execute(
        select(WorkflowRun)
        .where(WorkflowRun.website_id == website.id, WorkflowRun.client_id == website.client_id)
        .order_by(WorkflowRun.id.desc())
    ).scalars().all()
    return {
        "website_id": website.id,
        "runs": [
            {
                "workflow_run_id": r.id,
                "run_date": r.run_date.isoformat(),
                "status": r.status,
                "attempts": r.attempts,
            }
            for r in runs
        ],
    }


@router.get("/websites/{website_id}/runs/{workflow_run_id}")
def get_agent_run_details(
    website_id: int,
    workflow_run_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Return detailed task statuses, dependencies, findings, and execution logs for a run."""
    website = _get_authorized_website(db, tenant, website_id)
    wf_run = db.execute(
        select(WorkflowRun).where(
            WorkflowRun.id == workflow_run_id,
            WorkflowRun.website_id == website.id,
            WorkflowRun.client_id == website.client_id,
        )
    ).scalar_one_or_none()
    if wf_run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow run not found")

    tasks = db.execute(
        select(WorkflowTask)
        .where(WorkflowTask.workflow_run_id == wf_run.id)
        .order_by(WorkflowTask.id)
    ).scalars().all()
    logs = db.execute(
        select(ExecutionLog)
        .where(ExecutionLog.workflow_run_id == wf_run.id)
        .order_by(ExecutionLog.id)
    ).scalars().all()

    return {
        "workflow_run_id": wf_run.id,
        "website_id": website.id,
        "run_date": wf_run.run_date.isoformat(),
        "status": wf_run.status,
        "tasks": [
            {
                "id": t.id,
                "agent_name": t.agent_name,
                "task_type": t.task_type,
                "status": t.status,
                "depends_on": (t.payload or {}).get("depends_on", []),
                "result": t.result,
                "error_message": t.error_message,
            }
            for t in tasks
        ],
        "logs": [
            {
                "id": log.id,
                "stage": log.stage,
                "level": log.level,
                "message": log.message,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
    }


@router.post("/websites/{website_id}/runs/{workflow_run_id}/retry")
def retry_agent_run(
    website_id: int,
    workflow_run_id: int,
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Retry only failed/blocked tasks in an existing run without duplicating completed work."""
    website = _get_authorized_website(db, tenant, website_id)
    wf_run = db.execute(
        select(WorkflowRun).where(
            WorkflowRun.id == workflow_run_id,
            WorkflowRun.website_id == website.id,
            WorkflowRun.client_id == website.client_id,
        )
    ).scalar_one_or_none()
    if wf_run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow run not found")

    return retry_failed_tasks_in_run(db, workflow_run_id=wf_run.id)


@router.get("/websites/{website_id}/runs/{workflow_run_id}/events")
def stream_agent_run_events(
    website_id: int,
    workflow_run_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Stream Server-Sent Events (SSE) for a tenant-authorized workflow run."""
    website = _get_authorized_website(db, tenant, website_id)
    wf_run = db.execute(
        select(WorkflowRun).where(
            WorkflowRun.id == workflow_run_id,
            WorkflowRun.website_id == website.id,
            WorkflowRun.client_id == website.client_id,
        )
    ).scalar_one_or_none()
    if wf_run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow run not found")

    logs = db.execute(
        select(ExecutionLog)
        .where(ExecutionLog.workflow_run_id == wf_run.id)
        .order_by(ExecutionLog.id)
    ).scalars().all()

    def _event_generator():
        for log in logs:
            payload = {
                "id": log.id,
                "stage": log.stage,
                "level": log.level,
                "message": log.message,
                "created_at": log.created_at.isoformat(),
            }
            yield f"event: agent_log\ndata: {json.dumps(payload)}\n\n"
        summary = {"workflow_run_id": wf_run.id, "status": wf_run.status}
        yield f"event: run_status\ndata: {json.dumps(summary)}\n\n"

    return StreamingResponse(_event_generator(), media_type="text/event-stream")
