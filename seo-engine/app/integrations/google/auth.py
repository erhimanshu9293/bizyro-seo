"""Google OAuth credential lookup and token access for GSC, GA4, and GBP."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decrypt_secret
from app.models.integration import Integration


def get_google_access_token(db: Session, *, agency_id: int, client_id: int, provider: str) -> str:
    """Return decrypted access token for an active Google integration."""
    integration = db.execute(
        select(Integration).where(
            Integration.agency_id == agency_id,
            Integration.client_id == client_id,
            Integration.provider == provider,
            Integration.status == "connected",
            Integration.revoked_at.is_(None),
        )
    ).scalar_one_or_none()
    if integration is None or integration.credential is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No active '{provider}' connection for this client",
        )
    return decrypt_secret(integration.credential.access_token_encrypted)
