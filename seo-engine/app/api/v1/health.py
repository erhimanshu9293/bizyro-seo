"""Healthcheck endpoints for the SEO Engine."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health_check() -> dict[str, str]:
    """Return basic service health status."""
    return {"status": "ok", "service": "bizyro-seo-engine"}
