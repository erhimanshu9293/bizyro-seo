"""Website connector registration, connection testing, content retrieval, and authorized publishing."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.core.security import decrypt_secret, encrypt_secret
from app.crawler.spider import validate_safe_url
from app.integrations.connectors import CONNECTOR_REGISTRY, build_connector
from app.models.governance import ApprovalRequest, AuditHistory
from app.models.integration import Integration, OAuthCredential
from app.models.operations import AuditSnapshot
from app.schemas.client import IntegrationRead

router = APIRouter()


class ConnectWebsiteCmsRequest(BaseModel):
    client_id: int
    website_id: int
    provider: str  # wordpress | laravel | nextjs | react | generic_rest
    site_url: str
    api_token: str


class CreateApprovalRequest(BaseModel):
    client_id: int
    website_id: int
    action_type: str
    target_url: str
    proposed_payload: dict[str, Any]


class ApprovalDecisionRequest(BaseModel):
    decision: str  # approved | rejected


class PublishRequest(BaseModel):
    approval_id: int
    payload: dict[str, Any]


def _load_active_connector(
    db: Session, tenant: TenantContext, integration_id: int
) -> tuple[Integration, Any]:
    integration = db.execute(
        select(Integration).where(
            Integration.id == integration_id,
            Integration.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if integration is None or integration.status == "revoked":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active integration not found")

    get_authorized_client(db, tenant, integration.client_id)
    site_url = (integration.metadata_json or {}).get("site_url")
    if not site_url or integration.credential is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incomplete connector configuration")

    token = decrypt_secret(integration.credential.access_token_encrypted)
    return integration, build_connector(integration.provider, site_url, token)


@router.post("/cms", response_model=IntegrationRead, status_code=status.HTTP_201_CREATED)
def connect_website_cms(
    payload: ConnectWebsiteCmsRequest,
    tenant: TenantContext = Depends(require_permission("integration:write")),
    db: Session = Depends(get_db),
) -> Integration:
    """Connect WordPress, Laravel, Next.js, React, or Generic REST with SSRF validation."""
    provider = payload.provider.lower()
    if provider not in CONNECTOR_REGISTRY:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported CMS provider")

    validate_safe_url(payload.site_url)
    client = get_authorized_client(db, tenant, payload.client_id)

    integration = Integration(
        agency_id=client.agency_id,
        client_id=client.id,
        website_id=payload.website_id,
        provider=provider,
        status="connected",
        account_label=payload.site_url,
        metadata_json={"site_url": payload.site_url.rstrip("/")},
    )
    db.add(integration)
    db.flush()

    db.add(
        OAuthCredential(
            integration_id=integration.id,
            client_id=client.id,
            provider=provider,
            access_token_encrypted=encrypt_secret(payload.api_token),
        )
    )
    db.commit()
    db.refresh(integration)
    return integration


@router.post("/{integration_id}/test")
def test_website_connection(
    integration_id: int,
    tenant: TenantContext = Depends(require_permission("integration:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Test live connectivity and authorization for a connected website."""
    integration, connector = _load_active_connector(db, tenant, integration_id)
    try:
        res = connector.test_connection()
        integration.last_synced_at = datetime.now(timezone.utc)
        integration.error_log = None
        db.commit()
        return res
    except HTTPException as exc:
        integration.error_log = str(exc.detail)
        db.commit()
        raise


@router.get("/{integration_id}/content")
def retrieve_website_content(
    integration_id: int,
    limit: int = Query(default=10, ge=1, le=50),
    tenant: TenantContext = Depends(require_permission("integration:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Retrieve content items from the connected website CMS/API."""
    _integration, connector = _load_active_connector(db, tenant, integration_id)
    return connector.retrieve_content(limit=limit)


@router.post("/approvals", status_code=status.HTTP_201_CREATED)
def create_approval_request(
    payload: CreateApprovalRequest,
    tenant: TenantContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict:
    get_authorized_client(db, tenant, payload.client_id)
    req = ApprovalRequest(
        client_id=payload.client_id,
        website_id=payload.website_id,
        action_type=payload.action_type,
        target_url=payload.target_url,
        proposed_payload=payload.proposed_payload,
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return {"id": req.id, "status": req.status}


@router.post("/approvals/{approval_id}/decision")
def decide_approval(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    tenant: TenantContext = Depends(require_permission("content:approve")),
    db: Session = Depends(get_db),
) -> dict:
    if payload.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid decision")

    req = db.get(ApprovalRequest, approval_id)
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    get_authorized_client(db, tenant, req.client_id)

    req.status = payload.decision
    req.reviewed_by = f"user:{tenant.user_id}" if tenant.user_id else "agency_reviewer"
    req.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": req.id, "status": req.status}


@router.post("/{integration_id}/publish")
def publish_authorized_change(
    integration_id: int,
    payload: PublishRequest,
    tenant: TenantContext = Depends(require_permission("content:approve")),
    db: Session = Depends(get_db),
) -> dict:
    """Publish content/changes only after explicit approval."""
    integration, connector = _load_active_connector(db, tenant, integration_id)

    approval = db.get(ApprovalRequest, payload.approval_id)
    if approval is None or approval.client_id != integration.client_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if approval.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Publishing blocked: approval request must be approved first",
        )

    publish_result = connector.publish(payload.payload)

    if integration.website_id is not None:
        db.add(
            AuditSnapshot(
                client_id=integration.client_id,
                website_id=integration.website_id,
                snapshot_type="pre_publish",
                data_json={"proposed_payload": approval.proposed_payload},
            )
        )
    db.add(
        AuditHistory(
            client_id=integration.client_id,
            website_id=integration.website_id,
            approval_id=approval.id,
            action_type="authorized_publish",
            target_resource=approval.target_url,
            before_state=None,
            after_state=publish_result,
            rollback_supported=True,
        )
    )
    db.commit()
    return {"status": "published", "result": publish_result}
