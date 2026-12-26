"""Celery application configured with Redis broker/backend and Asia/Kolkata Beat schedule."""

from celery import Celery

from app.core.config import settings
from app.scheduler.beat_schedule import CELERY_BEAT_SCHEDULE

celery_app = Celery(
    "bizyro_seo",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.scheduler.tasks.seo_tasks",
        "app.scheduler.tasks.report_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone=settings.SCHEDULER_TIMEZONE,  # Asia/Kolkata
    enable_utc=False,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule=CELERY_BEAT_SCHEDULE,
)
