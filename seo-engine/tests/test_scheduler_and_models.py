"""Tests for Celery Beat Asia/Kolkata schedule, SQLAlchemy models, deduplication, isolation, and startup recovery."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models.client import Client, Website
from app.models.governance import ApprovalRequest, AuditHistory
from app.models.workflow import ExecutionLog, WorkflowRun
from app.scheduler.beat_schedule import CELERY_BEAT_SCHEDULE
from app.scheduler.celery_app import celery_app
from app.scheduler.orchestration import (
    dispatch_daily_workflows,
    execute_website_workflow,
    reconcile_pending_and_failed,
)
from app.scheduler.startup_recovery import run_startup_recovery


@pytest.fixture()
def db_session() -> Session:
    """Provide an isolated in-memory SQLite session with all ORM tables."""
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as session:
        yield session


def _seed_clients(db: Session) -> tuple[Client, Client, Website, Website, Website]:
    c1 = Client(external_id="client-1", name="Acme Corp", email="seo@acme.test", is_active=True)
    c2 = Client(external_id="client-2", name="Beta Labs", email="team@beta.test", is_active=True)
    c3 = Client(external_id="client-3", name="Inactive Co", email="off@co.test", is_active=False)
    db.add_all([c1, c2, c3])
    db.flush()

    w1 = Website(external_id="site-1", client_id=c1.id, domain="acme.com", is_active=True)
    w2 = Website(external_id="site-2", client_id=c1.id, domain="acme.in", is_active=True)
    w3 = Website(external_id="site-3", client_id=c2.id, domain="betalabs.io", is_active=True)
    w_inactive = Website(external_id="site-off", client_id=c1.id, domain="old.acme.com", is_active=False)
    w_c3 = Website(external_id="site-c3", client_id=c3.id, domain="inactive.com", is_active=True)
    db.add_all([w1, w2, w3, w_inactive, w_c3])
    db.commit()
    return c1, c2, w1, w2, w3


def test_celery_beat_timezone_and_schedules(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Celery Beat is configured for Asia/Kolkata full 10:00 AM -> 6:30 PM IST agent shift."""
    assert celery_app.conf.timezone == "Asia/Kolkata"
    assert celery_app.conf.enable_utc is False

    expected = {
        "daily-client-seo-10am-ist": ({10}, {0}),
        "daily-wave2-1130am-ist": ({11}, {30}),
        "daily-wave3-130pm-ist": ({13}, {30}),
        "daily-wave4-330pm-ist": ({15}, {30}),
        "daily-wave5-verify-5pm-ist": ({17}, {0}),
        "daily-reconcile-6pm-ist": ({18}, {0}),
        "daily-reports-630pm-ist": ({18}, {30}),
    }
    for key, (hr, mn) in expected.items():
        entry = CELERY_BEAT_SCHEDULE[key]
        assert entry["schedule"].hour == hr
        assert entry["schedule"].minute == mn

    start_entry = CELERY_BEAT_SCHEDULE["daily-client-seo-10am-ist"]

    # Verify remaining_estimate from 09:59:00 IST to 10:00:00 IST is 60 seconds
    ist_tz = ZoneInfo("Asia/Kolkata")
    before_10am_ist = datetime(2026, 12, 26, 9, 59, 0, tzinfo=ist_tz)
    monkeypatch.setattr(start_entry["schedule"], "nowfun", lambda: before_10am_ist)
    delta = start_entry["schedule"].remaining_estimate(before_10am_ist)
    assert int(delta.total_seconds()) == 60


def test_workflow_uniqueness_constraint(db_session: Session) -> None:
    """Verify (client_id, website_id, run_date) uniqueness prevents duplicate rows."""
    c1, _c2, w1, _w2, _w3 = _seed_clients(db_session)
    run_date = date(2026, 12, 26)

    db_session.add(WorkflowRun(client_id=c1.id, website_id=w1.id, run_date=run_date, status="queued"))
    db_session.commit()

    db_session.add(WorkflowRun(client_id=c1.id, website_id=w1.id, run_date=run_date, status="queued"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_dispatch_multi_website_and_deduplication(db_session: Session) -> None:
    """Verify active client websites get independent runs and duplicate daily runs are skipped."""
    _seed_clients(db_session)
    run_date = date(2026, 12, 26)
    dispatched: list[int] = []

    def fake_dispatch(run_id: int) -> str:
        dispatched.append(run_id)
        return f"celery-task-{run_id}"

    first = dispatch_daily_workflows(db_session, dispatch_fn=fake_dispatch, run_date=run_date)
    assert first["queued_count"] == 3
    assert first["skipped_duplicates"] == 0
    assert len(dispatched) == 3

    second = dispatch_daily_workflows(db_session, dispatch_fn=fake_dispatch, run_date=run_date)
    assert second["queued_count"] == 0
    assert second["skipped_duplicates"] == 3
    assert len(dispatched) == 3


def test_failure_isolation_and_6pm_reconciliation(db_session: Session) -> None:
    """Verify one client failing does not block others, and 6 PM marks unfinished as pending."""
    _seed_clients(db_session)
    run_date = date(2026, 12, 26)
    summary = dispatch_daily_workflows(
        db_session, dispatch_fn=lambda rid: f"task-{rid}", run_date=run_date
    )
    run_ids = summary["queued_run_ids"]

    def failing_for_site_1(**kwargs):
        if kwargs["website_id"] == "site-1":
            raise RuntimeError("Crawl timeout")
        return {"status": "completed"}

    # site-1 fails
    with pytest.raises(RuntimeError, match="Crawl timeout"):
        execute_website_workflow(db_session, workflow_run_id=run_ids[0], pipeline_fn=failing_for_site_1)

    # site-2 succeeds independently
    res2 = execute_website_workflow(db_session, workflow_run_id=run_ids[1], pipeline_fn=failing_for_site_1)
    assert res2["status"] == "completed"

    # site-3 remains queued/unfinished at 6:00 PM IST
    reconcile = reconcile_pending_and_failed(db_session, run_date=run_date)
    assert reconcile == {
        "run_date": "2026-12-26",
        "completed": 1,
        "pending": 1,
        "failed": 1,
    }

    logs = db_session.query(ExecutionLog).all()
    assert len(logs) >= 5


def test_colab_startup_recovery_policies(db_session: Session) -> None:
    """Verify startup recovery handles pending recovery and catch-up without duplicates."""
    c1, _c2, w1, w2, w3 = _seed_clients(db_session)
    ist_tz = ZoneInfo("Asia/Kolkata")
    now_11am_ist = datetime(2026, 12, 26, 11, 0, tzinfo=ist_tz)
    today = now_11am_ist.date()

    # w1 already completed today; w2 is pending from an interrupted Colab session; w3 not yet queued
    db_session.add_all([
        WorkflowRun(client_id=c1.id, website_id=w1.id, run_date=today, status="completed"),
        WorkflowRun(client_id=c1.id, website_id=w2.id, run_date=today, status="pending"),
    ])
    db_session.commit()

    dispatched: list[int] = []
    # 1. 'skip' policy does nothing
    skip_res = run_startup_recovery(
        db_session,
        dispatch_fn=lambda rid: dispatched.append(rid) or f"t-{rid}",
        now_ist=now_11am_ist,
        catchup_policy="skip",
    )
    assert skip_res["recovered"] == 0
    assert skip_res["caught_up"] == 0

    # 2. 'recover_and_catchup' recovers w2 (pending) and catches up w3 (missing), without duplicating w1
    rec_res = run_startup_recovery(
        db_session,
        dispatch_fn=lambda rid: dispatched.append(rid) or f"t-{rid}",
        now_ist=now_11am_ist,
        catchup_policy="recover_and_catchup",
    )
    assert rec_res["recovered"] == 1
    assert rec_res["caught_up"] == 1
    assert len(dispatched) == 2


def test_approval_and_audit_history_models(db_session: Session) -> None:
    """Verify ApprovalRequest and AuditHistory records persist cleanly."""
    c1, _c2, w1, _w2, _w3 = _seed_clients(db_session)
    approval = ApprovalRequest(
        client_id=c1.id,
        website_id=w1.id,
        action_type="publish_meta_update",
        target_url="https://acme.com/pricing",
        proposed_payload={"title": "Acme Pricing"},
        status="pending",
    )
    db_session.add(approval)
    db_session.flush()

    history = AuditHistory(
        client_id=c1.id,
        website_id=w1.id,
        approval_id=approval.id,
        action_type="publish_meta_update",
        target_resource="https://acme.com/pricing",
        before_state={"title": "Pricing"},
        after_state={"title": "Acme Pricing"},
        rollback_supported=True,
    )
    db_session.add(history)
    db_session.commit()

    assert approval.id is not None
    assert history.rollback_supported is True
