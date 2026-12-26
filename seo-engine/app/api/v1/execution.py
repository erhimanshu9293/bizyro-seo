"""Approval, Execution, Verification, and Rollback API endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.automation.change_applier import (
    execute_approved_change,
    prepare_fix_proposal,
    rollback_executed_change,
    verify_deployed_change,
)
from app.models.client import Website
from app.models.governance import ApprovalRequest, AuditHistory
from app.models.integration import Integration

router = APIRouter()


class PrepareFixRequest(BaseModel):
    website_id: int
    action_type: str
    target_url: str
    proposed_payload: dict[str, Any]
    before_state: Optional[dict[str, Any]] = None


class DecisionRequest(BaseModel):
    decision: str  # approved | rejected


class ExecuteApprovalRequest(BaseModel):
    integration_id: int


class VerifyChangeRequest(BaseModel):
    expected_substring: str


class RollbackRequest(BaseModel):
    integration_id: int


@router.post("/prepare", status_code=status.HTTP_201_CREATED)
def prepare_fix(
    payload: PrepareFixRequest,
    tenant: TenantContext = Depends(require_permission("content:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Prepare a recommended SEO fix and request approval when required."""
    website = db.execute(
        select(Website).where(
            Website.id == payload.website_id,
            Website.agency_id == tenant.agency_id,
            Website.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if website is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")
    get_authorized_client(db, tenant, website.client_id)

    approval = prepare_fix_proposal(
        db,
        client_id=website.client_id,
        website_id=website.id,
        action_type=payload.action_type,
        target_url=payload.target_url,
        proposed_payload=payload.proposed_payload,
        before_state=payload.before_state,
    )
    return {
        "approval_id": approval.id,
        "status": approval.status,
        "action_type": approval.action_type,
        "target_url": approval.target_url,
    }


@router.post("/approvals/{approval_id}/decide")
def decide_fix_approval(
    approval_id: int,
    payload: DecisionRequest,
    tenant: TenantContext = Depends(require_permission("content:approve")),
    db: Session = Depends(get_db),
) -> dict:
    if payload.decision not in ("approved", "rejected"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid decision")
    approval = db.get(ApprovalRequest, approval_id)
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    get_authorized_client(db, tenant, approval.client_id)

    approval.status = payload.decision
    approval.reviewed_by = f"user:{tenant.user_id}" if tenant.user_id else "agency_reviewer"
    approval.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    return {"approval_id": approval.id, "status": approval.status}


@router.post("/approvals/{approval_id}/execute")
def execute_approval(
    approval_id: int,
    payload: ExecuteApprovalRequest,
    tenant: TenantContext = Depends(require_permission("content:approve")),
    db: Session = Depends(get_db),
) -> dict:
    """Execute an approved change on the client's connected website."""
    approval = db.get(ApprovalRequest, approval_id)
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    get_authorized_client(db, tenant, approval.client_id)

    integration = db.execute(
        select(Integration).where(
            Integration.id == payload.integration_id,
            Integration.client_id == approval.client_id,
            Integration.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if integration is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")

    history = execute_approved_change(db, approval=approval, integration=integration)
    return {
        "status": "executed",
        "audit_history_id": history.id,
        "rollback_supported": history.rollback_supported,
    }


@router.post("/approvals/{approval_id}/verify")
def verify_approval_deployment(
    approval_id: int,
    payload: VerifyChangeRequest,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Verify the executed change is actually present on the live website."""
    approval = db.get(ApprovalRequest, approval_id)
    if approval is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
    get_authorized_client(db, tenant, approval.client_id)

    return verify_deployed_change(
        target_url=approval.target_url,
        expected_substring=payload.expected_substring,
    )


@router.post("/history/{audit_id}/rollback")
def rollback_change(
    audit_id: int,
    payload: RollbackRequest,
    tenant: TenantContext = Depends(require_permission("content:approve")),
    db: Session = Depends(get_db),
) -> dict:
    """Roll back an executed change using its before_state snapshot."""
    history = db.get(AuditHistory, audit_id)
    if history is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit history not found")
    get_authorized_client(db, tenant, history.client_id)

    integration = db.execute(
        select(Integration).where(
            Integration.id == payload.integration_id,
            Integration.client_id == history.client_id,
            Integration.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if integration is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")

    return rollback_executed_change(db, history=history, integration=integration)


@router.get("/clients/{client_id}/history")
def list_client_audit_history(
    client_id: int,
    tenant: TenantContext = Depends(require_permission("seo:read")),
    db: Session = Depends(get_db),
) -> dict:
    """List audit and rollback history for a client."""
    get_authorized_client(db, tenant, client_id)
    rows = db.execute(
        select(AuditHistory)
        .where(AuditHistory.client_id == client_id)
        .order_by(AuditHistory.id.desc())
    ).scalars().all()
    return {
        "client_id": client_id,
        "history": [
            {
                "id": r.id,
                "action_type": r.action_type,
                "target_resource": r.target_resource,
                "rollback_supported": r.rollback_supported,
                "rolled_back_at": r.rolled_back_at.isoformat() if r.rolled_back_at else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }
