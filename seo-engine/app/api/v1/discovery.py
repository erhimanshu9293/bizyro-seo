"""Email client discovery: authorized Gmail/Outlook fetching & manual confirmation."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
import httpx
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_db, require_permission
from app.core.security import decrypt_secret
from app.models.auth import DiscoveredClientSuggestion
from app.models.client import Client, Website
from app.models.integration import Integration

router = APIRouter()

DOMAIN_RE = re.compile(r"\b([a-zA-Z0-9-]+\.[a-zA-Z]{2,})\b")
GITHUB_REPO_RE = re.compile(r"github\.com/([a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+)")

GMAIL_MESSAGES_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
OUTLOOK_MESSAGES_URL = "https://graph.microsoft.com/v1.0/me/messages"


class EmailMessageInput(BaseModel):
    subject: str
    sender_name: Optional[str] = None
    body_snippet: str


class EmailScanRequest(BaseModel):
    integration_id: Optional[int] = None
    messages: list[EmailMessageInput]


class FetchEmailDiscoveryRequest(BaseModel):
    integration_id: int
    max_results: int = 10


class ConfirmSuggestionRequest(BaseModel):
    client_name: Optional[str] = None
    client_email: Optional[str] = None
    associate_existing_client_id: Optional[int] = None
    create_website_domain: Optional[str] = None


def _store_suggestions(
    db: Session,
    *,
    agency_id: int,
    integration_id: Optional[int],
    messages: list[EmailMessageInput],
) -> list[int]:
    existing_clients = db.execute(
        select(Client).where(Client.agency_id == agency_id, Client.deleted_at.is_(None))
    ).scalars().all()
    existing_by_name = {c.name.lower(): c.id for c in existing_clients}

    created_ids: list[int] = []
    for msg in messages:
        text = f"{msg.subject} {msg.body_snippet}"
        domain_match = DOMAIN_RE.search(text)
        repo_match = GITHUB_REPO_RE.search(text)
        suggested_name = (
            msg.sender_name or (domain_match.group(1) if domain_match else "New Client")
        ).strip()

        suggestion = DiscoveredClientSuggestion(
            agency_id=agency_id,
            integration_id=integration_id,
            suggested_name=suggested_name,
            suggested_domain=domain_match.group(1).lower() if domain_match else None,
            github_repo_hint=repo_match.group(1) if repo_match else None,
            source_subject=msg.subject[:255],
            duplicate_of_client_id=existing_by_name.get(suggested_name.lower()),
            status="pending",
        )
        db.add(suggestion)
        db.flush()
        created_ids.append(suggestion.id)

    db.commit()
    return created_ids


@router.post("/email/fetch")
def fetch_emails_from_provider(
    payload: FetchEmailDiscoveryRequest,
    tenant: TenantContext = Depends(require_permission("discovery:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Fetch authorized email metadata/snippets from Gmail or Outlook and create pending suggestions."""
    integration = db.execute(
        select(Integration).where(
            Integration.id == payload.integration_id,
            Integration.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if integration is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")
    if integration.status == "revoked" or integration.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot fetch emails from a revoked integration",
        )
    if integration.provider not in ("gmail", "google_workspace", "microsoft_outlook"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Integration provider does not support email discovery",
        )
    if integration.credential is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Missing OAuth credential"
        )

    access_token = decrypt_secret(integration.credential.access_token_encrypted)
    auth_headers = {"Authorization": f"Bearer {access_token}"}
    parsed_messages: list[EmailMessageInput] = []

    try:
        with httpx.Client(timeout=15.0) as http:
            if integration.provider in ("gmail", "google_workspace"):
                list_resp = http.get(
                    GMAIL_MESSAGES_URL,
                    params={"maxResults": min(payload.max_results, 25)},
                    headers=auth_headers,
                )
                if list_resp.status_code >= 400:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Gmail API error: {list_resp.status_code}",
                    )
                for item in list_resp.json().get("messages", []):
                    msg_resp = http.get(
                        f"{GMAIL_MESSAGES_URL}/{item['id']}",
                        params={"format": "metadata", "metadataHeaders": ["Subject", "From"]},
                        headers=auth_headers,
                    )
                    if msg_resp.status_code == 200:
                        msg_json = msg_resp.json()
                        hdrs = {
                            h["name"].lower(): h["value"]
                            for h in msg_json.get("payload", {}).get("headers", [])
                        }
                        parsed_messages.append(
                            EmailMessageInput(
                                subject=hdrs.get("subject", "(No Subject)"),
                                sender_name=hdrs.get("from"),
                                body_snippet=msg_json.get("snippet", ""),
                            )
                        )
            else:
                ms_resp = http.get(
                    OUTLOOK_MESSAGES_URL,
                    params={
                        "$top": min(payload.max_results, 25),
                        "$select": "subject,from,bodyPreview",
                    },
                    headers=auth_headers,
                )
                if ms_resp.status_code >= 400:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Outlook API error: {ms_resp.status_code}",
                    )
                for item in ms_resp.json().get("value", []):
                    sender = item.get("from", {}).get("emailAddress", {}).get("name")
                    parsed_messages.append(
                        EmailMessageInput(
                            subject=item.get("subject", "(No Subject)"),
                            sender_name=sender,
                            body_snippet=item.get("bodyPreview", ""),
                        )
                    )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Email provider network error: {exc}",
        )

    integration.last_synced_at = datetime.now(timezone.utc)
    created_ids = _store_suggestions(
        db,
        agency_id=tenant.agency_id,
        integration_id=integration.id,
        messages=parsed_messages,
    )
    return {
        "messages_scanned": len(parsed_messages),
        "suggestions_created": len(created_ids),
        "suggestion_ids": created_ids,
    }


@router.post("/email/scan")
def scan_emails_for_clients(
    payload: EmailScanRequest,
    tenant: TenantContext = Depends(require_permission("discovery:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Extract candidate client profiles & domain/GitHub hints without auto-creating clients."""
    created_ids = _store_suggestions(
        db,
        agency_id=tenant.agency_id,
        integration_id=payload.integration_id,
        messages=payload.messages,
    )
    return {"suggestions_created": len(created_ids), "suggestion_ids": created_ids}


@router.get("/suggestions")
def list_suggestions(
    tenant: TenantContext = Depends(require_permission("discovery:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List pending/confirmed client discovery suggestions for the agency."""
    rows = db.execute(
        select(DiscoveredClientSuggestion)
        .where(DiscoveredClientSuggestion.agency_id == tenant.agency_id)
        .order_by(DiscoveredClientSuggestion.id)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "suggested_name": r.suggested_name,
            "suggested_domain": r.suggested_domain,
            "github_repo_hint": r.github_repo_hint,
            "duplicate_of_client_id": r.duplicate_of_client_id,
            "confirmed_client_id": r.confirmed_client_id,
            "status": r.status,
        }
        for r in rows
    ]


@router.post("/suggestions/{suggestion_id}/confirm")
def confirm_suggestion(
    suggestion_id: int,
    payload: ConfirmSuggestionRequest,
    tenant: TenantContext = Depends(require_permission("discovery:confirm")),
    db: Session = Depends(get_db),
) -> dict:
    """Confirm a discovered suggestion to create or associate a Client (never auto-associates repos)."""
    suggestion = db.execute(
        select(DiscoveredClientSuggestion).where(
            DiscoveredClientSuggestion.id == suggestion_id,
            DiscoveredClientSuggestion.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if suggestion is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suggestion not found")

    if payload.associate_existing_client_id is not None:
        client = db.execute(
            select(Client).where(
                Client.id == payload.associate_existing_client_id,
                Client.agency_id == tenant.agency_id,
                Client.deleted_at.is_(None),
            )
        ).scalar_one_or_none()
        if client is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target client not found")
    else:
        client = Client(
            agency_id=tenant.agency_id,
            external_id=f"cli-{uuid.uuid4().hex[:10]}",
            name=payload.client_name or suggestion.suggested_name,
            email=payload.client_email or "pending@client.local",
        )
        db.add(client)
        db.flush()

    domain = payload.create_website_domain or suggestion.suggested_domain
    if domain:
        existing_site = db.execute(
            select(Website).where(Website.client_id == client.id, Website.domain == domain.lower())
        ).scalar_one_or_none()
        if existing_site is None:
            db.add(
                Website(
                    agency_id=tenant.agency_id,
                    client_id=client.id,
                    external_id=f"site-{uuid.uuid4().hex[:10]}",
                    domain=domain.lower(),
                )
            )

    suggestion.status = "confirmed"
    suggestion.confirmed_client_id = client.id
    db.commit()
    return {"status": "confirmed", "client_id": client.id}
