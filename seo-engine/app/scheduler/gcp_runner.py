"""Google Cloud Run Job entrypoint for Bizyro AI's 16 autonomous agents.

Usage (triggered by Google Cloud Scheduler in timezone Asia/Kolkata):
  python -m app.scheduler.gcp_runner --job kickoff     # 10:00 AM IST: Morning plan + Wave 1
  python -m app.scheduler.gcp_runner --job wave_2      # 11:30 AM IST: Technical SEO, Schema, Keywords
  python -m app.scheduler.gcp_runner --job wave_3      # 01:30 PM IST: Content, Internal Linking, Local SEO
  python -m app.scheduler.gcp_runner --job wave_4      # 03:30 PM IST: AEO, GEO, Agentic, Backlinks
  python -m app.scheduler.gcp_runner --job wave_5      # 05:00 PM IST: Verification + retry failed runs
  python -m app.scheduler.gcp_runner --job reconcile   # 06:00 PM IST: Mark incomplete pending/failed
  python -m app.scheduler.gcp_runner --job report      # 06:30 PM IST: Owner & Client email/WhatsApp reports
  python -m app.scheduler.gcp_runner --job migrate     # Run Alembic migrations (alembic upgrade head)
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys


def _prefer_ipv4_if_configured() -> None:
    """Prefer IPv4 DNS resolution on runners without outbound IPv6 (e.g. GitHub Actions)."""
    if os.getenv("FORCE_IPV4", "").lower() not in ("1", "true", "yes"):
        return
    orig_getaddrinfo = socket.getaddrinfo

    def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        results = orig_getaddrinfo(host, port, family, type, proto, flags)
        ipv4 = [r for r in results if r[0] == socket.AF_INET]
        return ipv4 if ipv4 else results

    socket.getaddrinfo = _ipv4_getaddrinfo


_prefer_ipv4_if_configured()

from app.agents.orchestrator import run_seo_manager_orchestration
from app.db.session import SessionLocal
from app.models.workflow import WorkflowRun
from app.scheduler.orchestration import reconcile_pending_and_failed
from app.scheduler.tasks.report_tasks import generate_and_dispatch_630pm_reports
from app.scheduler.tasks.seo_tasks import (
    run_10am_kickoff_and_morning_report,
    run_wave_slot_for_all_clients,
)

VALID_JOBS = ("kickoff", "wave_2", "wave_3", "wave_4", "wave_5", "reconcile", "report", "migrate")


def _run_migrations() -> dict:
    """Apply Alembic migrations against persistent MySQL."""
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    ini_path = Path(__file__).resolve().parents[2] / "alembic.ini"
    alembic_cfg = Config(str(ini_path))
    alembic_cfg.set_main_option("script_location", str(ini_path.parent / "app" / "db" / "migrations"))
    command.upgrade(alembic_cfg, "head")
    return {"status": "migrated", "target": "head"}


def _execute_inline(run_id: int) -> str:
    """Execute a dispatched WorkflowRun inline inside the Cloud Run Job container."""
    with SessionLocal() as db:
        wf_run = db.get(WorkflowRun, run_id)
        if wf_run is None:
            return f"missing-{run_id}"
        run_seo_manager_orchestration(
            db,
            website_id=wf_run.website_id,
            run_date=wf_run.run_date,
        )
        return f"cloudrun-{run_id}"


def run_job(job_name: str) -> dict:
    """Run one scheduled Bizyro AI shift job against persistent MySQL."""
    if job_name not in VALID_JOBS:
        raise ValueError(f"Invalid job '{job_name}'. Expected one of: {', '.join(VALID_JOBS)}")
    if job_name == "migrate":
        return _run_migrations()

    with SessionLocal() as db:
        if job_name == "kickoff":
            return run_10am_kickoff_and_morning_report(db, dispatch_fn=_execute_inline)
        if job_name in ("wave_2", "wave_3", "wave_4", "wave_5"):
            return run_wave_slot_for_all_clients(db, wave_name=job_name)
        if job_name == "reconcile":
            return reconcile_pending_and_failed(db)
        return generate_and_dispatch_630pm_reports(db)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bizyro AI Google Cloud Run Job runner")
    parser.add_argument("--job", required=True, choices=VALID_JOBS)
    args = parser.parse_args(argv)
    result = run_job(args.job)
    print(json.dumps({"job": args.job, "result": result}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
