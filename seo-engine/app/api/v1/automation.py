"""Automation status and execution log endpoints."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import os
from pathlib import Path
import secrets
from typing import Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
import httpx
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_seo_manager_orchestration
from app.api.deps import get_db
from app.api.v1.connections import (
    PROVIDER_OAUTH_CONFIG,
    _allowed_redirects,
    _exchange_code_for_tokens,
    _hash_state,
    _pkce_challenge,
)
from app.core.config import settings
from app.core.security import encrypt_secret
from app.crawler.spider import SsrfBlockedError, validate_safe_url
from app.models.auth import OAuthState
from app.models.client import Client, Website
from app.models.governance import ApprovalRequest
from app.models.integration import Integration, OAuthCredential
from app.models.operations import WorkflowTask
from app.models.workflow import ExecutionLog, WorkflowRun
from app.scheduler.beat_schedule import CELERY_BEAT_SCHEDULE
from app.scheduler.orchestration import get_ist_today

LOCAL_GOOGLE_OAUTH_CALLBACK_URI = "http://localhost:4000/api/live/google/callback"
_REPO_ENV_PATH = Path(__file__).resolve().parents[4] / ".env"

router = APIRouter()


@router.get("/status")
def get_automation_status(
    run_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Return Celery Beat schedule metadata and today's workflow run statuses."""
    target_date = run_date or get_ist_today()
    runs = db.execute(
        select(WorkflowRun).where(WorkflowRun.run_date == target_date)
    ).scalars().all()

    return {
        "scheduler": "celery-beat",
        "timezone": settings.SCHEDULER_TIMEZONE,
        "runDate": target_date.isoformat(),
        "schedules": list(CELERY_BEAT_SCHEDULE.keys()),
        "workflows": [
            {
                "id": r.id,
                "clientId": r.client_id,
                "websiteId": r.website_id,
                "status": r.status,
                "attempts": r.attempts,
                "lastError": r.last_error,
            }
            for r in runs
        ],
    }


@router.get("/logs")
def get_workflow_logs(
    run_date: Optional[date] = Query(default=None),
    client_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Return execution logs filtered by run_date and optional client_id."""
    target_date = run_date or get_ist_today()
    stmt = select(ExecutionLog).where(ExecutionLog.run_date == target_date)
    if client_id is not None:
        stmt = stmt.where(ExecutionLog.client_id == client_id)

    logs = db.execute(stmt.order_by(ExecutionLog.id)).scalars().all()
    return {
        "runDate": target_date.isoformat(),
        "logs": [
            {
                "id": log.id,
                "clientId": log.client_id,
                "websiteId": log.website_id,
                "stage": log.stage,
                "level": log.level,
                "message": log.message,
                "createdAt": log.created_at.isoformat(),
            }
            for log in logs
        ],
    }


class LiveRunRequest(BaseModel):
    website_id: Optional[int] = None


def _ensure_dev_mode(feature: str) -> None:
    if settings.APP_ENV == "production":
        raise HTTPException(
            status_code=403,
            detail=f"{feature} is disabled in production.",
        )


@router.get("/live-dashboard")
def get_live_dashboard(db: Session = Depends(get_db)) -> dict:
    """Read-only live telemetry from MySQL for the Dark Neon Stadium Dashboard (no secrets)."""
    _ensure_dev_mode("Prototype live-dashboard endpoint")
    clients_rows = db.execute(
        select(Client).where(Client.deleted_at.is_(None)).order_by(Client.id)
    ).scalars().all()
    websites_rows = db.execute(
        select(Website).where(Website.deleted_at.is_(None)).order_by(Website.id)
    ).scalars().all()
    integrations_count = db.execute(
        select(func.count(Integration.id)).where(
            Integration.status != "revoked",
            Integration.revoked_at.is_(None),
        )
    ).scalar() or 0
    gbp_count = db.execute(
        select(func.count(Integration.id)).where(
            Integration.provider == "google_business_profile",
            Integration.status != "revoked",
            Integration.revoked_at.is_(None),
        )
    ).scalar() or 0
    pending_approvals = db.execute(
        select(func.count(ApprovalRequest.id)).where(ApprovalRequest.status == "pending")
    ).scalar() or 0

    latest_run = db.execute(
        select(WorkflowRun).order_by(WorkflowRun.id.desc())
    ).scalar_one_or_none()

    latest_run_payload = None
    if latest_run is not None:
        all_tasks = db.execute(
            select(WorkflowTask)
            .where(WorkflowTask.workflow_run_id == latest_run.id)
            .order_by(WorkflowTask.id)
        ).scalars().all()
        latest_by_agent = {}
        for t in all_tasks:
            latest_by_agent[t.agent_name] = t
        tasks = list(latest_by_agent.values())
        logs = db.execute(
            select(ExecutionLog)
            .where(ExecutionLog.workflow_run_id == latest_run.id)
            .order_by(ExecutionLog.id.desc())
            .limit(12)
        ).scalars().all()
        latest_website = db.get(Website, latest_run.website_id)
        latest_run_payload = {
            "workflow_run_id": latest_run.id,
            "client_id": latest_run.client_id,
            "website_id": latest_run.website_id,
            "domain": latest_website.domain if latest_website else "unknown",
            "status": latest_run.status,
            "run_date": latest_run.run_date.isoformat(),
            "tasks": [
                {
                    "id": t.id,
                    "agent_name": t.agent_name,
                    "task_type": t.task_type,
                    "status": t.status,
                    "depends_on": (t.payload or {}).get("depends_on", []),
                    "result": t.result,
                    "error_message": t.error_message,
                }
                for t in tasks
            ],
            "logs": [
                {
                    "id": l.id,
                    "stage": l.stage,
                    "level": l.level,
                    "message": l.message,
                    "created_at": l.created_at.isoformat(),
                }
                for l in reversed(logs)
            ],
        }

    # Build real workflow history cards (one per client/website latest run)
    workflows_list = []
    for w in websites_rows[:8]:
        c = db.get(Client, w.client_id)
        wr = db.execute(
            select(WorkflowRun)
            .where(WorkflowRun.website_id == w.id)
            .order_by(WorkflowRun.id.desc())
        ).scalar_one_or_none()
        done_count = 0
        total_count = 16
        if wr is not None:
            wtasks = db.execute(
                select(WorkflowTask)
                .where(WorkflowTask.workflow_run_id == wr.id)
                .order_by(WorkflowTask.id)
            ).scalars().all()
            if wtasks:
                latest_w = {}
                for wt in wtasks:
                    latest_w[wt.agent_name] = wt
                total_count = len(latest_w)
                done_count = sum(1 for wt in latest_w.values() if wt.status == "completed")
        workflows_list.append(
            {
                "website_id": w.id,
                "client_id": w.client_id,
                "client_name": c.name if c else "Client",
                "domain": w.domain,
                "status": wr.status if wr else "pending",
                "completed_tasks": done_count,
                "total_tasks": total_count,
                "percent": round((done_count / total_count) * 100) if total_count else 0,
                "run_date": wr.run_date.isoformat() if wr else None,
            }
        )

    # Real daily completion trend from workflow_runs
    recent_runs = db.execute(
        select(WorkflowRun).order_by(WorkflowRun.run_date.desc()).limit(10)
    ).scalars().all()
    trend_points = [
        {
            "date": r.run_date.isoformat(),
            "completed_ratio": 100 if r.status == "completed" else 0,
            "status": r.status,
        }
        for r in reversed(recent_runs)
    ]

    return {
        "counts": {
            "clients": len(clients_rows),
            "websites": len(websites_rows),
            "gmb_locations": gbp_count,
            "integrations": integrations_count,
            "pending_approvals": pending_approvals,
            "active_agents": 16,
        },
        "google_oauth_configured": bool(
            settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET
        ),
        "smtp_configured": bool(
            settings.SMTP_HOST and settings.SMTP_HOST != "smtp.example.com"
        ),
        "scheduler": {
            "timezone": settings.SCHEDULER_TIMEZONE,
            "start": "10:00 AM IST",
            "reconcile": "5:55 PM IST",
            "report": "6:00 PM IST",
        },
        "latest_run": latest_run_payload,
        "workflows": workflows_list,
        "trend": trend_points,
    }


@router.post("/live-run")
def trigger_live_workflow_run(
    payload: Optional[LiveRunRequest] = None,
    db: Session = Depends(get_db),
) -> dict:
    """Trigger a real 16-agent orchestration pass for the target (or pilot) website."""
    if settings.APP_ENV == "production":
        raise HTTPException(
            status_code=403,
            detail="Unauthenticated prototype live-run endpoint is disabled in production.",
        )

    website = None
    if payload and payload.website_id:
        website = db.get(Website, payload.website_id)
    if website is None:
        website = db.execute(
            select(Website).where(Website.deleted_at.is_(None)).order_by(Website.id)
        ).scalar_one_or_none()
    if website is None:
        raise HTTPException(status_code=404, detail="No active website found in MySQL.")

    robots_txt = ""
    try:
        robots_url = validate_safe_url(f"https://{website.domain}/robots.txt")
        with httpx.Client(timeout=6.0, follow_redirects=False) as http:
            r = http.get(robots_url)
        if r.status_code == 200:
            robots_txt = r.text[:4000]
    except (SsrfBlockedError, httpx.HTTPError):
        robots_txt = ""

    run_seo_manager_orchestration(db, website_id=website.id, robots_txt=robots_txt)
    return get_live_dashboard(db)


ALLOWED_CREDENTIAL_KEYS = {
    "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET",
    "ALLOWED_OAUTH_REDIRECT_URIS",
    "GITHUB_CLIENT_ID",
    "GITHUB_CLIENT_SECRET",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "SMTP_FROM_EMAIL",
    "MSGGO_API_URL",
    "MSGGO_API_KEY",
    "OWNER_WHATSAPP_TO",
}


class SaveCredentialsRequest(BaseModel):
    values: dict[str, str]


def _credentials_status_payload() -> dict:
    google_ok = bool(settings.GOOGLE_CLIENT_ID.strip() and settings.GOOGLE_CLIENT_SECRET.strip())
    github_ok = bool(settings.GITHUB_CLIENT_ID.strip() and settings.GITHUB_CLIENT_SECRET.strip())
    smtp_ok = bool(
        settings.SMTP_HOST.strip()
        and settings.SMTP_HOST.strip() != "smtp.example.com"
        and settings.SMTP_USER.strip()
        and settings.SMTP_PASSWORD.strip()
    )
    msggo_ok = bool(settings.MSGGO_API_URL.strip() and settings.MSGGO_API_KEY.strip())
    return {
        "google_oauth": google_ok,
        "gsc": google_ok,
        "ga4": google_ok,
        "gbp": google_ok,
        "github": github_ok,
        "smtp": smtp_ok,
        "msggo": msggo_ok,
        "redirect_uris": settings.ALLOWED_OAUTH_REDIRECT_URIS,
        "local_callback_uri": "http://localhost:4000/api/live/google/callback",
        "smtp_host": settings.SMTP_HOST if settings.SMTP_HOST != "smtp.example.com" else "",
        "smtp_port": str(settings.SMTP_PORT),
    }


@router.get("/credentials-status")
def get_credentials_status() -> dict:
    """Return boolean credential configuration status (never returns any secret value)."""
    _ensure_dev_mode("Credential status endpoint")
    return _credentials_status_payload()


@router.post("/credentials")
def save_credentials(payload: SaveCredentialsRequest) -> dict:
    """Save allowlisted credentials to local repo .env (chmod 600) and update live settings."""
    _ensure_dev_mode("Credential file editor")

    cleaned: dict[str, str] = {}
    for k, v in (payload.values or {}).items():
        key = k.strip()
        if key not in ALLOWED_CREDENTIAL_KEYS:
            continue
        val = (v or "").strip()
        if "\n" in val or "\r" in val:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid newline character in value for {key}.",
            )
        if val:
            cleaned[key] = val

    if not cleaned:
        raise HTTPException(status_code=400, detail="No valid non-empty credential keys provided.")

    env_path = _REPO_ENV_PATH
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    out: list[str] = []
    seen: set[str] = set()
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#") or "=" not in line:
            out.append(line)
            continue
        k = line.split("=", 1)[0].strip()
        if k in cleaned:
            out.append(f"{k}={cleaned[k]}")
            seen.add(k)
        else:
            out.append(line)
    for k, v in cleaned.items():
        if k not in seen:
            out.append(f"{k}={v}")

    env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.chmod(env_path, 0o600)

    # Update running in-memory settings immediately (no restart needed)
    for k, v in cleaned.items():
        if k == "SMTP_PORT":
            try:
                setattr(settings, k, int(v))
            except ValueError:
                pass
        elif hasattr(settings, k):
            setattr(settings, k, v)

    return {
        "saved_keys": sorted(cleaned.keys()),
        "status": _credentials_status_payload(),
    }


@router.post("/credentials/test-google")
def test_google_credentials_live() -> dict:
    """Dry-run check against Google OAuth token endpoint (never returns secrets)."""
    _ensure_dev_mode("Google credential dry-run check")
    cid = settings.GOOGLE_CLIENT_ID.strip()
    csec = settings.GOOGLE_CLIENT_SECRET.strip()
    if not cid or not csec:
        return {"valid": False, "reason": "GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET is missing."}

    redir = settings.ALLOWED_OAUTH_REDIRECT_URIS.split(",")[0].strip()
    try:
        resp = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": cid,
                "client_secret": csec,
                "code": "bizyro_dryrun_invalid_code_check",
                "grant_type": "authorization_code",
                "redirect_uri": redir,
            },
            timeout=15.0,
        )
        body = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {"valid": False, "reason": f"Google OAuth endpoint check failed: {exc}"}

    err = body.get("error")
    if err == "invalid_grant":
        return {
            "valid": True,
            "google_response": "invalid_grant",
            "redirect_uri": redir,
            "message": "Google accepted Client ID & Client Secret (live dry-run check passed).",
        }
    return {
        "valid": False,
        "google_response": err,
        "message": body.get("error_description") or "Google rejected credentials.",
    }


@router.get("/google-oauth/start")
def start_local_google_oauth(
    provider: str = Query(default="google_business_profile"),
    redirect_uri: str = Query(default=LOCAL_GOOGLE_OAUTH_CALLBACK_URI),
    db: Session = Depends(get_db),
) -> dict:
    """Create a single-use PKCE OAuthState in MySQL and return the real Google Sign-In URL."""
    _ensure_dev_mode("Prototype OAuth helper")
    if provider not in PROVIDER_OAUTH_CONFIG or PROVIDER_OAUTH_CONFIG[provider]["family"] != "google":
        raise HTTPException(status_code=400, detail="Unsupported Google OAuth provider.")
    allowed = _allowed_redirects() | {LOCAL_GOOGLE_OAUTH_CALLBACK_URI}
    if redirect_uri not in allowed:
        raise HTTPException(status_code=400, detail="Invalid or unapproved redirect_uri.")
    if not settings.GOOGLE_CLIENT_ID.strip() or not settings.GOOGLE_CLIENT_SECRET.strip():
        raise HTTPException(status_code=503, detail="Google OAuth keys not configured in .env.")

    client = db.execute(
        select(Client).where(Client.deleted_at.is_(None)).order_by(Client.id)
    ).scalar_one_or_none()
    if client is None:
        raise HTTPException(status_code=404, detail="No active client found in MySQL.")

    cfg = PROVIDER_OAUTH_CONFIG[provider]
    raw_state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    now = datetime.now(timezone.utc)

    db.add(
        OAuthState(
            state_hash=_hash_state(raw_state),
            agency_id=client.agency_id,
            client_id=client.id,
            provider=provider,
            redirect_uri=redirect_uri,
            code_verifier=verifier,
            expires_at=now + timedelta(minutes=10),
        )
    )
    db.commit()

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(cfg["scopes"]),
        "state": raw_state,
        "code_challenge": _pkce_challenge(verifier),
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
    }
    return {
        "provider": provider,
        "redirect_uri": redirect_uri,
        "scopes": cfg["scopes"],
        "auth_url": f"{cfg['auth_url']}?{urlencode(params)}",
    }


@router.get("/google-oauth/callback")
def complete_local_google_oauth(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    """Validate single-use PKCE state, exchange code with Google, and encrypt tokens in MySQL."""
    _ensure_dev_mode("Prototype OAuth helper")

    state_row = db.execute(
        select(OAuthState).where(OAuthState.state_hash == _hash_state(state))
    ).scalar_one_or_none()
    if state_row is None:
        raise HTTPException(status_code=400, detail="Invalid OAuth state.")
    if state_row.used_at is not None:
        raise HTTPException(status_code=400, detail="OAuth state already used.")
    expires_at = state_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="OAuth state expired.")

    now = datetime.now(timezone.utc)
    state_row.used_at = now
    db.commit()

    tokens = _exchange_code_for_tokens(
        provider=state_row.provider,
        code=code,
        redirect_uri=state_row.redirect_uri,
        code_verifier=state_row.code_verifier,
    )
    access_token = tokens.get("access_token")
    refresh_token = tokens.get("refresh_token")
    expires_in = tokens.get("expires_in")
    if not access_token:
        raise HTTPException(status_code=502, detail="Google did not return an access_token.")

    scopes = PROVIDER_OAUTH_CONFIG[state_row.provider]["scopes"]
    token_expiry = (
        now + timedelta(seconds=int(expires_in))
        if isinstance(expires_in, (int, float))
        else None
    )

    integ = db.execute(
        select(Integration).where(
            Integration.agency_id == state_row.agency_id,
            Integration.client_id == state_row.client_id,
            Integration.provider == state_row.provider,
        )
    ).scalar_one_or_none()
    if integ is None:
        integ = Integration(
            agency_id=state_row.agency_id,
            client_id=state_row.client_id,
            provider=state_row.provider,
            status="connected",
            granted_scopes=scopes,
            last_synced_at=now,
        )
        db.add(integ)
        db.flush()
    else:
        integ.status = "connected"
        integ.granted_scopes = scopes
        integ.revoked_at = None
        integ.last_synced_at = now

    cred = db.execute(
        select(OAuthCredential).where(OAuthCredential.integration_id == integ.id)
    ).scalar_one_or_none()
    enc_access = encrypt_secret(str(access_token))
    enc_refresh = encrypt_secret(str(refresh_token)) if refresh_token else None
    if cred is None:
        db.add(
            OAuthCredential(
                integration_id=integ.id,
                client_id=state_row.client_id,
                provider=state_row.provider,
                access_token_encrypted=enc_access,
                refresh_token_encrypted=enc_refresh,
                scopes=scopes,
                token_expiry=token_expiry,
            )
        )
    else:
        cred.access_token_encrypted = enc_access
        if enc_refresh is not None:
            cred.refresh_token_encrypted = enc_refresh
        cred.scopes = scopes
        cred.token_expiry = token_expiry
        cred.revoked_at = None
    db.commit()

    return {
        "status": "connected",
        "provider": state_row.provider,
        "integration_id": integ.id,
        "client_id": state_row.client_id,
    }


@router.get("/google-oauth/status")
def get_local_google_oauth_status(db: Session = Depends(get_db)) -> dict:
    """Return whether Google OAuth consent has been completed in MySQL."""
    _ensure_dev_mode("Prototype OAuth status endpoint")
    integs = db.execute(
        select(Integration).where(
            Integration.status == "connected",
            Integration.revoked_at.is_(None),
        )
    ).scalars().all()
    gbp_integs = [i for i in integs if i.provider == "google_business_profile"]
    return {
        "connected_count": len(gbp_integs),
        "authorized": len(gbp_integs) > 0,
        "connected_providers": sorted({i.provider for i in integs}),
    }
