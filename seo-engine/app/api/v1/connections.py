"""Account Connection Manager: Live OAuth 2.0 code exchange, PKCE, single-use state, refresh & revoke."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
import httpx
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.core.config import settings
from app.core.security import decrypt_secret, encrypt_secret
from app.models.auth import OAuthState
from app.models.governance import AuditHistory
from app.models.integration import Integration, OAuthCredential
from app.schemas.client import IntegrationRead

router = APIRouter()

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
MICROSOFT_TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"

PROVIDER_OAUTH_CONFIG: dict[str, dict] = {
    "gmail": {
        "family": "google",
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": GOOGLE_TOKEN_URL,
        "pkce": True,
        "scopes": ["https://www.googleapis.com/auth/gmail.readonly"],
    },
    "google_workspace": {
        "family": "google",
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": GOOGLE_TOKEN_URL,
        "pkce": True,
        "scopes": ["https://www.googleapis.com/auth/gmail.readonly"],
    },
    "github": {
        "family": "github",
        "auth_url": "https://github.com/login/oauth/authorize",
        "token_url": GITHUB_TOKEN_URL,
        "pkce": False,
        "scopes": ["read:user", "repo"],
    },
    "microsoft_outlook": {
        "family": "microsoft",
        "auth_url": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_url": MICROSOFT_TOKEN_URL,
        "pkce": True,
        "scopes": ["Mail.Read", "offline_access"],
    },
    "google_search_console": {
        "family": "google",
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": GOOGLE_TOKEN_URL,
        "pkce": True,
        "scopes": ["https://www.googleapis.com/auth/webmasters.readonly"],
    },
    "google_analytics_4": {
        "family": "google",
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": GOOGLE_TOKEN_URL,
        "pkce": True,
        "scopes": ["https://www.googleapis.com/auth/analytics.readonly"],
    },
    "google_business_profile": {
        "family": "google",
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": GOOGLE_TOKEN_URL,
        "pkce": True,
        "scopes": ["https://www.googleapis.com/auth/business.manage"],
    },
}


def _hash_state(raw_state: str) -> str:
    return hashlib.sha256(raw_state.encode("utf-8")).hexdigest()


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _allowed_redirects() -> set[str]:
    return {
        uri.strip()
        for uri in settings.ALLOWED_OAUTH_REDIRECT_URIS.split(",")
        if uri.strip()
    }


def _get_provider_credentials(family: str) -> tuple[str, str]:
    if family == "google":
        return settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET
    if family == "github":
        return settings.GITHUB_CLIENT_ID, settings.GITHUB_CLIENT_SECRET
    if family == "microsoft":
        return settings.MICROSOFT_CLIENT_ID, settings.MICROSOFT_CLIENT_SECRET
    return "", ""


def _exchange_code_for_tokens(
    *,
    provider: str,
    code: str,
    redirect_uri: str,
    code_verifier: Optional[str],
) -> dict:
    cfg = PROVIDER_OAUTH_CONFIG[provider]
    client_id, client_secret = _get_provider_credentials(cfg["family"])
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"OAuth client credentials for '{provider}' are not configured",
        )

    data = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    if cfg["pkce"] and code_verifier:
        data["code_verifier"] = code_verifier

    headers = {"Accept": "application/json"}
    try:
        with httpx.Client(timeout=15.0) as http:
            resp = http.post(cfg["token_url"], data=data, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"OAuth token exchange network error: {exc}",
        )

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"OAuth token exchange failed with status {resp.status_code}",
        )

    payload = resp.json()
    if "error" in payload or "access_token" not in payload:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"OAuth provider rejected code exchange: {payload.get('error', 'missing access_token')}",
        )
    return payload


class OAuthStartRequest(BaseModel):
    client_id: int
    website_id: Optional[int] = None
    redirect_uri: str


class OAuthCallbackRequest(BaseModel):
    state: str
    code: str
    redirect_uri: Optional[str] = None
    account_label: Optional[str] = None


@router.post("/{provider}/oauth/start")
def start_oauth(
    provider: str,
    payload: OAuthStartRequest,
    tenant: TenantContext = Depends(require_permission("integration:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Generate a single-use, expiring OAuth state with PKCE and validate redirect_uri."""
    if provider not in PROVIDER_OAUTH_CONFIG:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported provider")

    if payload.redirect_uri not in _allowed_redirects():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or unapproved redirect_uri",
        )

    get_authorized_client(db, tenant, payload.client_id)
    cfg = PROVIDER_OAUTH_CONFIG[provider]
    raw_state = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(48) if cfg["pkce"] else None
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    db.add(
        OAuthState(
            state_hash=_hash_state(raw_state),
            agency_id=tenant.agency_id,
            client_id=payload.client_id,
            website_id=payload.website_id,
            provider=provider,
            redirect_uri=payload.redirect_uri,
            code_verifier=code_verifier,
            expires_at=expires_at,
        )
    )
    db.commit()

    client_id, _ = _get_provider_credentials(cfg["family"])
    params: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": payload.redirect_uri,
        "scope": " ".join(cfg["scopes"]),
        "state": raw_state,
        "response_type": "code",
    }
    if cfg["family"] == "google":
        params["access_type"] = "offline"
        params["prompt"] = "consent"
    if cfg["pkce"] and code_verifier:
        params["code_challenge"] = _pkce_challenge(code_verifier)
        params["code_challenge_method"] = "S256"

    return {
        "provider": provider,
        "authorization_url": f"{cfg['auth_url']}?{urlencode(params)}",
        "state": raw_state,
        "scopes": cfg["scopes"],
        "pkce_enabled": cfg["pkce"],
    }


@router.post("/{provider}/oauth/callback", response_model=IntegrationRead, status_code=status.HTTP_201_CREATED)
def oauth_callback(
    provider: str,
    payload: OAuthCallbackRequest,
    tenant: TenantContext = Depends(require_permission("integration:write")),
    db: Session = Depends(get_db),
) -> Integration:
    """Validate single-use OAuth state, exchange authorization code, and store encrypted tokens."""
    if provider not in PROVIDER_OAUTH_CONFIG:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported provider")

    state_record = db.execute(
        select(OAuthState).where(OAuthState.state_hash == _hash_state(payload.state))
    ).scalar_one_or_none()

    if state_record is None or state_record.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already-used OAuth state",
        )

    now = datetime.now(timezone.utc)
    exp = state_record.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OAuth state has expired",
        )

    if state_record.provider != provider or state_record.agency_id != tenant.agency_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="OAuth state tenant or provider mismatch",
        )

    if payload.redirect_uri and payload.redirect_uri != state_record.redirect_uri:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Redirect URI mismatch",
        )

    # Persist state consumption immediately before external network call to enforce single-use
    state_record.used_at = now
    db.commit()

    token_data = _exchange_code_for_tokens(
        provider=provider,
        code=payload.code,
        redirect_uri=state_record.redirect_uri,
        code_verifier=state_record.code_verifier,
    )

    client = get_authorized_client(db, tenant, state_record.client_id)
    scopes = PROVIDER_OAUTH_CONFIG[provider]["scopes"]
    expires_in = token_data.get("expires_in")
    token_expiry = (
        now + timedelta(seconds=int(expires_in))
        if isinstance(expires_in, (int, float))
        else None
    )

    integration = Integration(
        agency_id=client.agency_id,
        client_id=client.id,
        website_id=state_record.website_id,
        provider=provider,
        status="connected",
        account_label=payload.account_label,
        granted_scopes=scopes,
    )
    db.add(integration)
    db.flush()

    db.add(
        OAuthCredential(
            integration_id=integration.id,
            client_id=client.id,
            provider=provider,
            access_token_encrypted=encrypt_secret(str(token_data["access_token"])),
            refresh_token_encrypted=(
                encrypt_secret(str(token_data["refresh_token"]))
                if token_data.get("refresh_token")
                else None
            ),
            scopes=scopes,
            token_expiry=token_expiry,
        )
    )
    db.add(
        AuditHistory(
            client_id=client.id,
            website_id=integration.website_id,
            action_type="connect_integration",
            target_resource=f"integration:{integration.id}:{provider}",
            before_state=None,
            after_state={"status": "connected", "provider": provider},
            rollback_supported=False,
        )
    )
    db.commit()
    db.refresh(integration)
    return integration


@router.post("/{integration_id}/refresh", response_model=IntegrationRead)
def refresh_connection_token(
    integration_id: int,
    tenant: TenantContext = Depends(require_permission("integration:write")),
    db: Session = Depends(get_db),
) -> Integration:
    """Refresh an active integration's OAuth access token using its encrypted refresh token."""
    integration = db.execute(
        select(Integration).where(
            Integration.id == integration_id,
            Integration.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if integration is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")
    if integration.status == "revoked" or integration.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Integration is revoked")

    cred = integration.credential
    if cred is None or not cred.refresh_token_encrypted:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No refresh token stored")

    cfg = PROVIDER_OAUTH_CONFIG.get(integration.provider)
    if not cfg:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported provider")

    client_id, client_secret = _get_provider_credentials(cfg["family"])
    refresh_token = decrypt_secret(cred.refresh_token_encrypted)

    try:
        with httpx.Client(timeout=15.0) as http:
            resp = http.post(
                cfg["token_url"],
                data={
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                headers={"Accept": "application/json"},
            )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Refresh error: {exc}")

    if resp.status_code >= 400 or "access_token" not in resp.json():
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Token refresh failed")

    token_data = resp.json()
    cred.access_token_encrypted = encrypt_secret(str(token_data["access_token"]))
    if token_data.get("refresh_token"):
        cred.refresh_token_encrypted = encrypt_secret(str(token_data["refresh_token"]))
    if isinstance(token_data.get("expires_in"), (int, float)):
        cred.token_expiry = datetime.now(timezone.utc) + timedelta(seconds=int(token_data["expires_in"]))

    integration.last_synced_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(integration)
    return integration


@router.get("", response_model=list[IntegrationRead])
def list_connections(
    client_id: Optional[int] = Query(default=None),
    tenant: TenantContext = Depends(require_permission("integration:read")),
    db: Session = Depends(get_db),
) -> list[Integration]:
    """List integrations scoped to the authenticated agency (and optional client_id)."""
    stmt = select(Integration).where(Integration.agency_id == tenant.agency_id)
    if client_id is not None:
        get_authorized_client(db, tenant, client_id)
        stmt = stmt.where(Integration.client_id == client_id)
    return list(db.execute(stmt.order_by(Integration.id)).scalars().all())


@router.post("/{integration_id}/revoke", response_model=IntegrationRead)
def revoke_connection(
    integration_id: int,
    tenant: TenantContext = Depends(require_permission("integration:revoke")),
    db: Session = Depends(get_db),
) -> Integration:
    """Revoke an integration remotely (where supported) and in DB."""
    integration = db.execute(
        select(Integration).where(
            Integration.id == integration_id,
            Integration.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if integration is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found")

    cfg = PROVIDER_OAUTH_CONFIG.get(integration.provider)
    if cfg and cfg["family"] == "google" and integration.credential is not None:
        try:
            raw_token = decrypt_secret(integration.credential.access_token_encrypted)
            with httpx.Client(timeout=10.0) as http:
                http.post(GOOGLE_REVOKE_URL, params={"token": raw_token})
        except Exception:
            pass  # Local revocation always proceeds

    now = datetime.now(timezone.utc)
    prev_status = integration.status
    integration.status = "revoked"
    integration.revoked_at = now
    if integration.credential is not None:
        integration.credential.revoked_at = now

    db.add(
        AuditHistory(
            client_id=integration.client_id,
            website_id=integration.website_id,
            action_type="revoke_integration",
            target_resource=f"integration:{integration.id}:{integration.provider}",
            before_state={"status": prev_status},
            after_state={"status": "revoked", "revoked_at": now.isoformat()},
            rollback_supported=False,
        )
    )
    db.commit()
    db.refresh(integration)
    return integration
