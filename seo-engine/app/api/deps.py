"""Shared FastAPI dependencies: DB session, internal API key guard, and tenant/RBAC checks."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import dataclass
import hmac
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rbac import get_permissions_for_role
from app.db.session import SessionLocal
from app.models.client import Client


def get_db() -> Generator[Session, None, None]:
    """Yield a MySQL database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def verify_internal_api_key(
    x_internal_api_key: Optional[str] = Header(default=None, alias="X-Internal-API-Key"),
) -> None:
    """Reject missing or invalid X-Internal-API-Key on all protected /api/v1/* endpoints."""
    if not x_internal_api_key or not hmac.compare_digest(
        x_internal_api_key, settings.SEO_ENGINE_API_KEY
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid internal API key",
        )


@dataclass(frozen=True)
class TenantContext:
    """Verified tenant identity forwarded by the Node.js JWT auth gateway."""

    agency_id: int
    user_id: Optional[int]
    role: str
    permissions: tuple[str, ...]
    allowed_client_id: Optional[int] = None


def get_tenant_context(
    x_agency_id: Optional[int] = Header(default=None, alias="X-Agency-Id"),
    x_user_id: Optional[int] = Header(default=None, alias="X-User-Id"),
    x_user_role: str = Header(default="agency_admin", alias="X-User-Role"),
    x_permissions: Optional[str] = Header(default=None, alias="X-Permissions"),
    x_client_id: Optional[int] = Header(default=None, alias="X-Client-Id"),
) -> TenantContext:
    """Extract verified tenant context forwarded by the Node.js gateway."""
    if x_agency_id is None or x_agency_id <= 0:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid X-Agency-Id tenant header",
        )
    perms = (
        tuple(p.strip() for p in x_permissions.split(",") if p.strip())
        if x_permissions
        else tuple(get_permissions_for_role(x_user_role))
    )
    return TenantContext(
        agency_id=x_agency_id,
        user_id=x_user_id,
        role=x_user_role.lower(),
        permissions=perms,
        allowed_client_id=x_client_id,
    )


def require_permission(permission: str):
    """FastAPI dependency enforcing RBAC permission at the API/service layer."""

    def _checker(tenant: TenantContext = Depends(get_tenant_context)) -> TenantContext:
        if permission not in tenant.permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return tenant

    return _checker


def get_authorized_client(
    db: Session,
    tenant: TenantContext,
    client_id: int,
    *,
    include_deleted: bool = False,
) -> Client:
    """Fetch a client and enforce strict agency + client-level tenant isolation."""
    if tenant.role in ("client", "client_user") and tenant.allowed_client_id != client_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-client access denied",
        )

    stmt = select(Client).where(Client.id == client_id)
    if not include_deleted:
        stmt = stmt.where(Client.deleted_at.is_(None))
    client = db.execute(stmt).scalar_one_or_none()

    if client is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client not found",
        )

    if client.agency_id != tenant.agency_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-agency access denied",
        )

    return client
