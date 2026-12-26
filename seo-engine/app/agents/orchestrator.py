"""SEO Manager Agent: parallel wave DAG execution, dependency resolution, selective retry, and history."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import AgentContext, AgentResult
from app.agents.specialists import SPECIALIST_REGISTRY
from app.models.client import Client, Website
from app.models.operations import WorkflowTask
from app.models.seo_data import AuditResult, ContentItem, Keyword
from app.models.workflow import WorkflowRun
from app.scheduler.orchestration import get_ist_today, record_execution_log

DEFAULT_AGENT_DAG: list[tuple[str, list[str]]] = [
    # Wave 1 — Independent discovery & monitoring agents (run concurrently)
    ("website_audit_agent", []),
    ("keyword_research_agent", []),
    ("sitemap_agent", []),
    ("performance_agent", []),
    ("local_seo_agent", []),
    ("backlinks_agent", []),
    ("drift_monitor_agent", []),
    # Wave 2 — Specialist analysis agents (depend on Wave 1 outputs)
    ("technical_seo_agent", ["website_audit_agent"]),
    ("schema_agent", ["website_audit_agent"]),
    ("content_research_agent", ["keyword_research_agent"]),
    ("internal_linking_agent", ["keyword_research_agent"]),
    ("aeo_agent", ["keyword_research_agent"]),
    ("geo_agent", ["keyword_research_agent"]),
    # Wave 3 — Agentic AI readiness (depends on GEO crawler check)
    ("agentic_readiness_agent", ["geo_agent"]),
    # Wave 4 — Verification gate (never marks unverified work complete)
    (
        "verification_agent",
        [
            "technical_seo_agent",
            "schema_agent",
            "content_research_agent",
            "aeo_agent",
            "geo_agent",
            "agentic_readiness_agent",
        ],
    ),
    # Wave 5 — Daily report compiler (fed into 6:00 PM IST Owner + Client email report)
    ("reporting_agent", ["verification_agent"]),
]


def _build_agent_context(db: Session, website: Website, robots_txt: str = "") -> AgentContext:
    client = db.get(Client, website.client_id)
    kw_rows = db.execute(
        select(Keyword).where(Keyword.website_id == website.id, Keyword.client_id == website.client_id)
    ).scalars().all()
    content_rows = db.execute(
        select(ContentItem).where(ContentItem.website_id == website.id, ContentItem.client_id == website.client_id)
    ).scalars().all()
    latest_audit = db.execute(
        select(AuditResult)
        .where(AuditResult.website_id == website.id, AuditResult.client_id == website.client_id)
        .order_by(AuditResult.id.desc())
    ).scalar_one_or_none()

    return AgentContext(
        client_id=website.client_id,
        website_id=website.id,
        domain=website.domain,
        brand_name=client.name if client else website.domain,
        keywords=[k.term for k in kw_rows],
        mapped_keywords=[
            {"term": k.term, "target_url": k.target_url} for k in kw_rows if k.target_url
        ],
        evidence_sources=[
            {
                "url": c.target_url or f"https://{website.domain}/content/{c.id}",
                "title": c.title,
                "text": c.body or "",
            }
            for c in content_rows
            if c.body
        ],
        robots_txt=robots_txt,
        audit_findings=latest_audit.findings_json if latest_audit else {},
    )


def _execute_waves(
    db: Session,
    *,
    wf_run: WorkflowRun,
    ctx: AgentContext,
    task_rows: dict[str, WorkflowTask],
    registry: dict[str, Any],
) -> bool:
    """Execute pending/failed/blocked tasks in parallel topological waves."""
    task_statuses: dict[str, str] = {
        name: row.status for name, row in task_rows.items()
    }
    remaining = {
        name for name, row in task_rows.items() if row.status != "completed"
    }
    any_failed = False

    while remaining:
        ready_wave: list[str] = []
        blocked_wave: list[tuple[str, list[str]]] = []

        for name, deps in DEFAULT_AGENT_DAG:
            if name not in remaining:
                continue
            if any(d in remaining for d in deps):
                continue
            failed_deps = [d for d in deps if task_statuses.get(d) != "completed"]
            if failed_deps:
                blocked_wave.append((name, failed_deps))
            else:
                ready_wave.append(name)

        for name, failed_deps in blocked_wave:
            task = task_rows[name]
            task.status = "blocked"
            task.error_message = f"Blocked by failed/incomplete dependencies: {', '.join(failed_deps)}"
            task_statuses[name] = "blocked"
            remaining.remove(name)
            record_execution_log(
                db,
                workflow_run=wf_run,
                stage=name,
                level="warning",
                message=task.error_message,
            )

        if not ready_wave:
            if not blocked_wave:
                break
            continue

        # Run all independent agents in ready_wave concurrently
        def _run_one(agent_name: str) -> tuple[str, str, str, Optional[AgentResult], Optional[str]]:
            started = datetime.now(timezone.utc).isoformat()
            try:
                res: AgentResult = registry[agent_name].run(ctx)
                ended = datetime.now(timezone.utc).isoformat()
                if res.status == "failed":
                    return agent_name, started, ended, None, res.error or f"{agent_name} failed"
                return agent_name, started, ended, res, None
            except Exception as exc:
                ended = datetime.now(timezone.utc).isoformat()
                return agent_name, started, ended, None, str(exc)

        for name in ready_wave:
            task_rows[name].status = "running"
        db.flush()

        with ThreadPoolExecutor(max_workers=len(ready_wave)) as pool:
            wave_results = list(pool.map(_run_one, ready_wave))

        for name, started, ended, res, err in wave_results:
            task = task_rows[name]
            remaining.remove(name)
            if err is not None or res is None:
                any_failed = True
                task.status = "failed"
                task.error_message = err
                task_statuses[name] = "failed"
                record_execution_log(
                    db,
                    workflow_run=wf_run,
                    stage=name,
                    level="error",
                    message=f"Agent {name} failed: {err}",
                )
            else:
                task.status = "completed"
                task.error_message = None
                task.result = {
                    "started_at": started,
                    "completed_at": ended,
                    "findings": res.findings,
                    "recommendations": res.recommendations,
                }
                task_statuses[name] = "completed"
                record_execution_log(
                    db,
                    workflow_run=wf_run,
                    stage=name,
                    level="info",
                    message=f"Agent {name} completed successfully",
                )

    return any_failed


def run_seo_manager_orchestration(
    db: Session,
    *,
    website_id: int,
    run_date: Optional[date] = None,
    robots_txt: str = "",
    agent_overrides: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Execute the coordinated multi-agent DAG in parallel waves and persist history."""
    target_date = run_date or get_ist_today()
    website = db.get(Website, website_id)
    if website is None:
        raise ValueError(f"Website {website_id} not found")

    wf_run = db.execute(
        select(WorkflowRun).where(
            WorkflowRun.client_id == website.client_id,
            WorkflowRun.website_id == website.id,
            WorkflowRun.run_date == target_date,
        )
    ).scalar_one_or_none()
    if wf_run is None:
        wf_run = WorkflowRun(
            client_id=website.client_id,
            website_id=website.id,
            run_date=target_date,
            status="running",
            attempts=1,
            started_at=datetime.now(timezone.utc),
        )
        db.add(wf_run)
        db.flush()
    else:
        wf_run.status = "running"
        wf_run.attempts += 1

    record_execution_log(
        db,
        workflow_run=wf_run,
        stage="seo-manager",
        level="info",
        message=f"SEO Manager Agent started orchestration for {website.domain}",
    )

    ctx = _build_agent_context(db, website, robots_txt=robots_txt)
    registry = {**SPECIALIST_REGISTRY, **(agent_overrides or {})}
    task_rows: dict[str, WorkflowTask] = {}

    for agent_name, deps in DEFAULT_AGENT_DAG:
        agent = registry[agent_name]
        task = WorkflowTask(
            workflow_run_id=wf_run.id,
            client_id=website.client_id,
            website_id=website.id,
            agent_name=agent_name,
            task_type=getattr(agent, "task_type", agent_name),
            status="pending",
            payload={"depends_on": deps},
        )
        db.add(task)
        db.flush()
        task_rows[agent_name] = task

    any_failed = _execute_waves(
        db, wf_run=wf_run, ctx=ctx, task_rows=task_rows, registry=registry
    )

    wf_run.status = "failed" if any_failed else "completed"
    if not any_failed:
        wf_run.completed_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "workflow_run_id": wf_run.id,
        "website_id": website.id,
        "run_date": target_date.isoformat(),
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
            for t in task_rows.values()
        ],
    }


def retry_failed_tasks_in_run(
    db: Session,
    *,
    workflow_run_id: int,
    agent_overrides: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Retry only failed/blocked tasks in a WorkflowRun without duplicating completed work."""
    wf_run = db.get(WorkflowRun, workflow_run_id)
    if wf_run is None:
        raise ValueError(f"WorkflowRun {workflow_run_id} not found")
    website = db.get(Website, wf_run.website_id)
    if website is None:
        raise ValueError(f"Website {wf_run.website_id} not found")

    tasks = db.execute(
        select(WorkflowTask)
        .where(WorkflowTask.workflow_run_id == wf_run.id)
        .order_by(WorkflowTask.id)
    ).scalars().all()

    task_rows = {t.agent_name: t for t in tasks}
    retried_names = [t.agent_name for t in tasks if t.status in ("failed", "blocked")]

    ctx = _build_agent_context(db, website)
    # Restore shared_outputs from already-completed tasks
    for t in tasks:
        if t.status == "completed" and t.result:
            findings = t.result.get("findings", {})
            if t.agent_name == "website_audit_agent":
                ctx.shared_outputs["audit"] = findings
            elif t.agent_name == "aeo_agent" and "answer_readiness" in findings:
                ctx.shared_outputs["aeo"] = findings["answer_readiness"]

    wf_run.status = "running"
    wf_run.attempts += 1
    record_execution_log(
        db,
        workflow_run=wf_run,
        stage="seo-manager-retry",
        level="info",
        message=f"Retrying failed/blocked tasks: {', '.join(retried_names) or 'none'}",
    )

    registry = {**SPECIALIST_REGISTRY, **(agent_overrides or {})}
    any_failed = _execute_waves(
        db, wf_run=wf_run, ctx=ctx, task_rows=task_rows, registry=registry
    )

    wf_run.status = "failed" if any_failed else "completed"
    if not any_failed:
        wf_run.completed_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "workflow_run_id": wf_run.id,
        "website_id": website.id,
        "status": wf_run.status,
        "retried_agents": retried_names,
        "tasks": [
            {
                "id": t.id,
                "agent_name": t.agent_name,
                "status": t.status,
                "result": t.result,
                "error_message": t.error_message,
            }
            for t in tasks
        ],
    }
