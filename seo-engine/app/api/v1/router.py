"""Version 1 API router aggregation with mandatory X-Internal-API-Key protection."""

from fastapi import APIRouter, Depends

from app.api.deps import verify_internal_api_key
from app.api.v1 import (
    aeo,
    agencies,
    agents,
    audits,
    automation,
    clients,
    connections,
    connectors,
    content,
    discovery,
    execution,
    geo,
    github,
    google_local,
    health,
    internal_auth,
    keywords,
    reports,
)

api_router = APIRouter()

# Public health endpoint (exempt from X-Internal-API-Key)
api_router.include_router(health.router, tags=["health"])

# Protected internal & gateway-proxied endpoints
protected_router = APIRouter(dependencies=[Depends(verify_internal_api_key)])
protected_router.include_router(internal_auth.router, prefix="/internal/auth", tags=["internal-auth"])
protected_router.include_router(agencies.router, prefix="/agencies", tags=["agencies"])
protected_router.include_router(clients.router, prefix="/clients", tags=["clients"])
protected_router.include_router(connections.router, prefix="/connections", tags=["connections"])
protected_router.include_router(connectors.router, prefix="/connectors", tags=["connectors"])
protected_router.include_router(github.router, prefix="/github", tags=["github"])
protected_router.include_router(discovery.router, prefix="/discovery", tags=["discovery"])
protected_router.include_router(audits.router, prefix="/audits", tags=["audits"])
protected_router.include_router(keywords.router, prefix="/keywords", tags=["keywords"])
protected_router.include_router(content.router, prefix="/content", tags=["content"])
protected_router.include_router(aeo.router, prefix="/aeo", tags=["aeo"])
protected_router.include_router(geo.router, prefix="/geo", tags=["geo"])
protected_router.include_router(agents.router, prefix="/agents", tags=["agents"])
protected_router.include_router(execution.router, prefix="/execution", tags=["execution"])
protected_router.include_router(google_local.google_router, prefix="/google", tags=["google"])
protected_router.include_router(google_local.local_seo_router, prefix="/local-seo", tags=["local-seo"])
protected_router.include_router(automation.router, prefix="/automation", tags=["automation"])
protected_router.include_router(reports.router, prefix="/reports", tags=["reports"])

api_router.include_router(protected_router)
