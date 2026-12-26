"""Internal auth persistence endpoints (protected by X-Internal-API-Key, used by Node.js gateway)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_db, get_tenant_context
from app.core.rbac import get_permissions_for_role
from app.models.agency import Agency, Role, User
from app.models.auth import PasswordResetToken, UserSession

router = APIRouter()


class RegisterUserRequest(BaseModel):
    agency_name: str
    email: str
    full_name: str
    password_hash: str
    role: str = "agency_owner"


class CreateSessionRequest(BaseModel):
    user_id: int
    agency_id: int
    refresh_token_hash: str
    expires_at: datetime


class RotateSessionRequest(BaseModel):
    old_refresh_token_hash: str
    new_refresh_token_hash: str
    new_expires_at: datetime


class RevokeSessionRequest(BaseModel):
    refresh_token_hash: str


class CreateResetTokenRequest(BaseModel):
    email: str
    token_hash: str
    expires_at: datetime


class ConfirmResetTokenRequest(BaseModel):
    token_hash: str
    new_password_hash: str


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_agency_and_user(payload: RegisterUserRequest, db: Session = Depends(get_db)) -> dict:
    """Create an agency, role (if needed), and initial user."""
    agency = Agency(
        external_id=f"ag-{uuid.uuid4().hex[:12]}",
        name=payload.agency_name,
        owner_email=payload.email,
    )
    db.add(agency)
    db.flush()

    role_obj = db.execute(select(Role).where(Role.name == payload.role)).scalar_one_or_none()
    if role_obj is None:
        role_obj = Role(name=payload.role, description=f"{payload.role} role")
        db.add(role_obj)
        db.flush()

    user = User(
        agency_id=agency.id,
        role_id=role_obj.id,
        email=payload.email.lower().strip(),
        full_name=payload.full_name,
        password_hash=payload.password_hash,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    return {
        "user_id": user.id,
        "agency_id": agency.id,
        "email": user.email,
        "role": payload.role,
        "permissions": get_permissions_for_role(payload.role),
    }


@router.get("/user-by-email")
def get_user_by_email(email: str, db: Session = Depends(get_db)) -> dict:
    """Fetch user auth record by email for Node.js password verification."""
    user = db.execute(
        select(User).where(User.email == email.lower().strip(), User.is_active.is_(True))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    role_obj = db.get(Role, user.role_id) if user.role_id else None
    role_name = role_obj.name if role_obj else "agency_admin"
    return {
        "user_id": user.id,
        "agency_id": user.agency_id,
        "email": user.email,
        "full_name": user.full_name,
        "password_hash": user.password_hash,
        "role": role_name,
        "permissions": get_permissions_for_role(role_name),
    }


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
def create_session(payload: CreateSessionRequest, db: Session = Depends(get_db)) -> dict:
    session = UserSession(
        user_id=payload.user_id,
        agency_id=payload.agency_id,
        refresh_token_hash=payload.refresh_token_hash,
        expires_at=payload.expires_at,
    )
    db.add(session)
    db.commit()
    return {"session_id": session.id}


@router.post("/sessions/rotate")
def rotate_session(payload: RotateSessionRequest, db: Session = Depends(get_db)) -> dict:
    """Verify active refresh token, revoke it, and issue a new session row."""
    existing = db.execute(
        select(UserSession).where(
            UserSession.refresh_token_hash == payload.old_refresh_token_hash
        )
    ).scalar_one_or_none()
    if existing is None or existing.is_revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token invalid or revoked")

    now = datetime.now(timezone.utc)
    exp = existing.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    existing.is_revoked = True
    existing.revoked_at = now

    user = db.get(User, existing.user_id)
    if user is None or not user.is_active:
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive")

    role_obj = db.get(Role, user.role_id) if user.role_id else None
    role_name = role_obj.name if role_obj else "agency_admin"

    new_session = UserSession(
        user_id=user.id,
        agency_id=user.agency_id,
        refresh_token_hash=payload.new_refresh_token_hash,
        expires_at=payload.new_expires_at,
    )
    db.add(new_session)
    db.commit()
    return {
        "user_id": user.id,
        "agency_id": user.agency_id,
        "role": role_name,
        "permissions": get_permissions_for_role(role_name),
    }


@router.post("/sessions/revoke")
def revoke_session(payload: RevokeSessionRequest, db: Session = Depends(get_db)) -> dict:
    session = db.execute(
        select(UserSession).where(UserSession.refresh_token_hash == payload.refresh_token_hash)
    ).scalar_one_or_none()
    if session is not None and not session.is_revoked:
        session.is_revoked = True
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"status": "revoked"}


@router.post("/password-reset/request")
def create_password_reset(payload: CreateResetTokenRequest, db: Session = Depends(get_db)) -> dict:
    user = db.execute(
        select(User).where(User.email == payload.email.lower().strip())
    ).scalar_one_or_none()
    if user is None:
        return {"status": "ok"}

    token = PasswordResetToken(
        user_id=user.id,
        token_hash=payload.token_hash,
        expires_at=payload.expires_at,
    )
    db.add(token)
    db.commit()
    return {"status": "ok", "user_id": user.id}


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: ConfirmResetTokenRequest, db: Session = Depends(get_db)) -> dict:
    record = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == payload.token_hash)
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if record is None or record.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token")

    exp = record.expires_at if record.expires_at.tzinfo else record.expires_at.replace(tzinfo=timezone.utc)
    if exp <= now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token expired")

    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user.password_hash = payload.new_password_hash
    record.used_at = now

    # Revoke all active sessions on password reset
    sessions = db.execute(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.is_revoked.is_(False))
    ).scalars().all()
    for s in sessions:
        s.is_revoked = True
        s.revoked_at = now

    db.commit()
    return {"status": "password_updated"}


class UpdateUserRoleRequest(BaseModel):
    role: str


@router.post("/users/{user_id}/role")
def update_user_role_and_invalidate_sessions(
    user_id: int,
    payload: UpdateUserRoleRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> dict:
    """Update a user's RBAC role within the caller's agency and revoke active sessions."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.agency_id != tenant.agency_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-agency role update denied",
        )

    role_obj = db.execute(select(Role).where(Role.name == payload.role)).scalar_one_or_none()
    if role_obj is None:
        role_obj = Role(name=payload.role, description=f"{payload.role} role")
        db.add(role_obj)
        db.flush()

    user.role_id = role_obj.id
    now = datetime.now(timezone.utc)
    sessions = db.execute(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.is_revoked.is_(False))
    ).scalars().all()
    for s in sessions:
        s.is_revoked = True
        s.revoked_at = now

    db.commit()
    return {
        "user_id": user.id,
        "role": payload.role,
        "permissions": get_permissions_for_role(payload.role),
        "sessions_revoked": len(sessions),
    }
