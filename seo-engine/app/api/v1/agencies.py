"""Agency management endpoints with strict tenant isolation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_db, get_tenant_context
from app.models.agency import Agency
from app.schemas.client import AgencyCreate, AgencyRead, AgencyUpdate

router = APIRouter()


@router.post("", response_model=AgencyRead, status_code=status.HTTP_201_CREATED)
def create_agency(payload: AgencyCreate, db: Session = Depends(get_db)) -> Agency:
    """Create a new agency tenant."""
    agency = Agency(
        external_id=payload.external_id,
        name=payload.name,
        owner_email=payload.owner_email,
    )
    db.add(agency)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Agency external_id already exists",
        )
    db.refresh(agency)
    return agency


@router.get("/{agency_id}", response_model=AgencyRead)
def get_agency(
    agency_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Agency:
    """Get an agency by ID (restricted to the caller's own agency)."""
    if tenant.agency_id != agency_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-agency access denied",
        )
    agency = db.get(Agency, agency_id)
    if agency is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agency not found")
    return agency


@router.patch("/{agency_id}", response_model=AgencyRead)
def update_agency(
    agency_id: int,
    payload: AgencyUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Agency:
    """Update agency metadata (restricted to the caller's own agency)."""
    if tenant.agency_id != agency_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-agency access denied",
        )
    agency = db.get(Agency, agency_id)
    if agency is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agency not found")

    if payload.name is not None:
        agency.name = payload.name
    if payload.owner_email is not None:
        agency.owner_email = payload.owner_email
    if payload.is_active is not None:
        agency.is_active = payload.is_active

    db.commit()
    db.refresh(agency)
    return agency
