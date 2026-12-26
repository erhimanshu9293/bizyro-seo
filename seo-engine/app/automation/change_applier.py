"""Authorized change execution, post-deploy verification, and rollback engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.automation.rules import requires_human_approval
from app.core.security import decrypt_secret
from app.crawler.spider import validate_safe_url
from app.integrations.connectors import build_connector
from app.models.governance import ApprovalRequest, AuditHistory
from app.models.integration import Integration
from app.models.operations import AuditSnapshot


def prepare_fix_proposal(
    db: Session,
    *,
    client_id: int,
    website_id: int,
    action_type: str,
    target_url: str,
    proposed_payload: dict[str, Any],
    before_state: Optional[dict[str, Any]] = None,
    requested_by: str = "seo-manager-agent",
) -> ApprovalRequest:
    """Create a pending ApprovalRequest and optional pre-change snapshot."""
    if before_state is not None:
        db.add(
            AuditSnapshot(
                client_id=client_id,
                website_id=website_id,
                snapshot_type="before_change",
                data_json={"target_url": target_url, "before_state": before_state},
            )
        )

    approval = ApprovalRequest(
        client_id=client_id,
        website_id=website_id,
        action_type=action_type,
        target_url=target_url,
        proposed_payload={"before_state": before_state, "after_state": proposed_payload},
        status="pending" if requires_human_approval(action_type) else "approved",
        requested_by=requested_by,
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return approval


def execute_approved_change(
    db: Session,
    *,
    approval: ApprovalRequest,
    integration: Integration,
) -> AuditHistory:
    """Execute an approved change via the website connector and record AuditHistory."""
    if approval.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Execution blocked: human approval is required before modifying client website",
        )
    if integration.status == "revoked" or integration.credential is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Active website integration with credentials is required",
        )

    site_url = (integration.metadata_json or {}).get("site_url")
    if not site_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Connector missing site_url")

    before_state = approval.proposed_payload.get("before_state")
    after_payload = approval.proposed_payload.get("after_state", approval.proposed_payload)

    if approval.website_id is not None:
        db.add(
            AuditSnapshot(
                client_id=approval.client_id,
                website_id=approval.website_id,
                snapshot_type="pre_execution",
                data_json={"approval_id": approval.id, "before_state": before_state},
            )
        )

    token = decrypt_secret(integration.credential.access_token_encrypted)
    connector = build_connector(integration.provider, site_url, token)
    remote_result = connector.publish({"data": after_payload})

    history = AuditHistory(
        client_id=approval.client_id,
        website_id=approval.website_id,
        approval_id=approval.id,
        action_type=approval.action_type,
        target_resource=approval.target_url,
        before_state=before_state,
        after_state={"payload": after_payload, "remote": remote_result},
        rollback_supported=before_state is not None,
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return history


def verify_deployed_change(
    *,
    target_url: str,
    expected_substring: str,
) -> dict[str, Any]:
    """Verify an executed change is actually present on the live target URL."""
    safe_url = validate_safe_url(target_url)
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as http:
            resp = http.get(safe_url)
    except httpx.HTTPError as exc:
        return {
            "verified": False,
            "target_url": safe_url,
            "status_code": None,
            "reason": f"Network error during verification: {exc}",
        }

    found = resp.status_code == 200 and expected_substring.lower() in resp.text.lower()
    return {
        "verified": found,
        "target_url": safe_url,
        "status_code": resp.status_code,
        "expected_substring": expected_substring,
        "reason": "verified_live" if found else "expected_change_not_found_on_live_page",
    }


def rollback_executed_change(
    db: Session,
    *,
    history: AuditHistory,
    integration: Integration,
) -> dict[str, Any]:
    """Roll back an executed change using its recorded before_state."""
    if not history.rollback_supported or history.before_state is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rollback is not supported for this change (no before_state snapshot)",
        )
    if history.rolled_back_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Change has already been rolled back",
        )
    if integration.status == "revoked" or integration.credential is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Active integration required to execute rollback",
        )

    site_url = (integration.metadata_json or {}).get("site_url")
    token = decrypt_secret(integration.credential.access_token_encrypted)
    connector = build_connector(integration.provider, site_url, token)
    restore_result = connector.publish({"data": history.before_state})

    now = datetime.now(timezone.utc)
    history.rolled_back_at = now
    if history.approval_id is not None:
        approval = db.get(ApprovalRequest, history.approval_id)
        if approval is not None:
            approval.status = "rolled_back"

    db.add(
        AuditHistory(
            client_id=history.client_id,
            website_id=history.website_id,
            approval_id=history.approval_id,
            action_type=f"rollback:{history.action_type}",
            target_resource=history.target_resource,
            before_state=history.after_state,
            after_state={"restored": history.before_state, "remote": restore_result},
            rollback_supported=False,
        )
    )
    db.commit()
    return {
        "status": "rolled_back",
        "audit_history_id": history.id,
        "rolled_back_at": now.isoformat(),
        "restored_state": history.before_state,
    }
