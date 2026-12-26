"""FastAPI application entrypoint for the Bizyro SEO Engine."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.db.session import SessionLocal
from app.scheduler.startup_recovery import run_startup_recovery
from app.scheduler.tasks.seo_tasks import execute_single_website_seo

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Run startup recovery on boot (e.g., Colab/ephemeral restarts) when enabled."""
    if settings.STARTUP_RECOVERY_ENABLED and settings.APP_ENV != "test":
        try:
            with SessionLocal() as db:
                summary = run_startup_recovery(
                    db,
                    dispatch_fn=lambda run_id: execute_single_website_seo.delay(run_id).id,
                )
                logger.info("Startup recovery completed: %s", summary)
        except Exception as exc:
            logger.warning("Startup recovery skipped (DB/Broker unavailable): %s", exc)
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        openapi_url="/api/v1/openapi.json",
        lifespan=lifespan,
    )
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
