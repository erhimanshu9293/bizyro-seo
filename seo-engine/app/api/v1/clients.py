"""Multi-tenant Client, Member, Website, Repository, Integration, and SEO data endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, get_tenant_context
from app.core.security import encrypt_secret
from app.models.client import Client, ClientMember, Website
from app.models.governance import AuditHistory
from app.models.integration import Integration, OAuthCredential, Repository
from app.models.seo_data import AuditResult, SeoMetric
from app.models.workflow import WorkflowRun
from app.schemas.client import (
    ClientCreate,
    ClientMemberCreate,
    ClientMemberRead,
    ClientRead,
    ClientUpdate,
    IntegrationCreate,
    IntegrationRead,
    RepositoryCreate,
    RepositoryRead,
    WebsiteCreate,
    WebsiteRead,
    WebsiteUpdate,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Client CRUD (with soft delete preserving historical SEO records)
# ---------------------------------------------------------------------------
@router.post("", response_model=ClientRead, status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Client:
    """Create a client scoped to the authenticated agency."""
    if tenant.role == "client":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")

    client = Client(
        agency_id=tenant.agency_id,
        external_id=payload.external_id,
        name=payload.name,
        email=payload.email,
    )
    db.add(client)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Client external_id already exists",
        )
    db.refresh(client)
    return client


@router.get("", response_model=list[ClientRead])
def list_clients(
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> list[Client]:
    """List active, non-deleted clients belonging to the authenticated agency."""
    stmt = select(Client).where(
        Client.agency_id == tenant.agency_id,
        Client.deleted_at.is_(None),
    )
    if tenant.role == "client" and tenant.allowed_client_id is not None:
        stmt = stmt.where(Client.id == tenant.allowed_client_id)
    return list(db.execute(stmt.order_by(Client.id)).scalars().all())


@router.get("/{client_id}", response_model=ClientRead)
def get_client(
    client_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Client:
    return get_authorized_client(db, tenant, client_id)


@router.patch("/{client_id}", response_model=ClientRead)
def update_client(
    client_id: int,
    payload: ClientUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Client:
    client = get_authorized_client(db, tenant, client_id)
    if payload.name is not None:
        client.name = payload.name
    if payload.email is not None:
        client.email = payload.email
    if payload.is_active is not None:
        client.is_active = payload.is_active
    db.commit()
    db.refresh(client)
    return client


@router.delete("/{client_id}", status_code=status.HTTP_200_OK)
def soft_delete_client(
    client_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> dict:
    """Soft-delete a client and its websites while preserving historical SEO & workflow data."""
    if tenant.role == "client":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
    client = get_authorized_client(db, tenant, client_id)
    now = datetime.now(timezone.utc)
    client.is_active = False
    client.deleted_at = now

    websites = db.execute(
        select(Website).where(Website.client_id == client.id, Website.deleted_at.is_(None))
    ).scalars().all()
    for site in websites:
        site.is_active = False
        site.deleted_at = now

    db.commit()
    return {"status": "soft_deleted", "client_id": client.id}


# ---------------------------------------------------------------------------
# Client Member Management
# ---------------------------------------------------------------------------
@router.post(
    "/{client_id}/members",
    response_model=ClientMemberRead,
    status_code=status.HTTP_201_CREATED,
)
def add_client_member(
    client_id: int,
    payload: ClientMemberCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> ClientMember:
    client = get_authorized_client(db, tenant, client_id)
    member = ClientMember(
        client_id=client.id,
        user_id=payload.user_id,
        role_name=payload.role_name,
    )
    db.add(member)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this client",
        )
    db.refresh(member)
    return member


@router.get("/{client_id}/members", response_model=list[ClientMemberRead])
def list_client_members(
    client_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> list[ClientMember]:
    client = get_authorized_client(db, tenant, client_id)
    return list(
        db.execute(select(ClientMember).where(ClientMember.client_id == client.id))
        .scalars()
        .all()
    )


# ---------------------------------------------------------------------------
# Website CRUD (multiple websites per client, duplicate domain prevented)
# ---------------------------------------------------------------------------
@router.post(
    "/{client_id}/websites",
    response_model=WebsiteRead,
    status_code=status.HTTP_201_CREATED,
)
def create_website(
    client_id: int,
    payload: WebsiteCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Website:
    client = get_authorized_client(db, tenant, client_id)
    website = Website(
        agency_id=client.agency_id,
        client_id=client.id,
        external_id=payload.external_id,
        domain=payload.domain.lower().strip(),
    )
    db.add(website)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate website domain or external_id for this client",
        )
    db.refresh(website)
    return website


@router.get("/{client_id}/websites", response_model=list[WebsiteRead])
def list_websites(
    client_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> list[Website]:
    client = get_authorized_client(db, tenant, client_id)
    return list(
        db.execute(
            select(Website).where(
                Website.client_id == client.id,
                Website.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )


@router.patch("/{client_id}/websites/{website_id}", response_model=WebsiteRead)
def update_website(
    client_id: int,
    website_id: int,
    payload: WebsiteUpdate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Website:
    client = get_authorized_client(db, tenant, client_id)
    site = db.execute(
        select(Website).where(
            Website.id == website_id,
            Website.client_id == client.id,
            Website.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")

    if payload.domain is not None:
        site.domain = payload.domain.lower().strip()
    if payload.is_active is not None:
        site.is_active = payload.is_active
    db.commit()
    db.refresh(site)
    return site


@router.delete("/{client_id}/websites/{website_id}")
def soft_delete_website(
    client_id: int,
    website_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> dict:
    client = get_authorized_client(db, tenant, client_id)
    site = db.execute(
        select(Website).where(
            Website.id == website_id,
            Website.client_id == client.id,
            Website.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Website not found")

    site.is_active = False
    site.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "soft_deleted", "website_id": site.id}


# ---------------------------------------------------------------------------
# Repository Association
# ---------------------------------------------------------------------------
@router.post(
    "/{client_id}/repositories",
    response_model=RepositoryRead,
    status_code=status.HTTP_201_CREATED,
)
def associate_repository(
    client_id: int,
    payload: RepositoryCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Repository:
    client = get_authorized_client(db, tenant, client_id)
    full_name = f"{payload.owner}/{payload.name}"
    repo = Repository(
        agency_id=client.agency_id,
        client_id=client.id,
        website_id=payload.website_id,
        provider=payload.provider,
        owner=payload.owner,
        name=payload.name,
        full_name=full_name,
        default_branch=payload.default_branch,
        detected_stack=payload.detected_stack,
    )
    db.add(repo)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Repository already associated with this client",
        )
    db.refresh(repo)
    return repo


@router.get("/{client_id}/repositories", response_model=list[RepositoryRead])
def list_repositories(
    client_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> list[Repository]:
    client = get_authorized_client(db, tenant, client_id)
    return list(
        db.execute(select(Repository).where(Repository.client_id == client.id))
        .scalars()
        .all()
    )


# ---------------------------------------------------------------------------
# Integration Management (encrypted OAuth credentials + revocation + audit)
# ---------------------------------------------------------------------------
@router.post(
    "/{client_id}/integrations",
    response_model=IntegrationRead,
    status_code=status.HTTP_201_CREATED,
)
def connect_integration(
    client_id: int,
    payload: IntegrationCreate,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Integration:
    """Connect an external service and store encrypted OAuth tokens at rest."""
    client = get_authorized_client(db, tenant, client_id)
    integration = Integration(
        agency_id=client.agency_id,
        client_id=client.id,
        website_id=payload.website_id,
        provider=payload.provider,
        status="connected",
        account_label=payload.account_label,
        granted_scopes=payload.granted_scopes,
        metadata_json=payload.metadata_json,
    )
    db.add(integration)
    db.flush()

    credential = OAuthCredential(
        integration_id=integration.id,
        client_id=client.id,
        provider=payload.provider,
        access_token_encrypted=encrypt_secret(payload.access_token),
        refresh_token_encrypted=(
            encrypt_secret(payload.refresh_token) if payload.refresh_token else None
        ),
        scopes=payload.granted_scopes,
        token_expiry=payload.token_expiry,
    )
    db.add(credential)
    db.commit()
    db.refresh(integration)
    return integration


@router.get("/{client_id}/integrations", response_model=list[IntegrationRead])
def list_integrations(
    client_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> list[Integration]:
    """List client integrations (tokens are never returned)."""
    client = get_authorized_client(db, tenant, client_id)
    return list(
        db.execute(select(Integration).where(Integration.client_id == client.id))
        .scalars()
        .all()
    )


@router.post("/{client_id}/integrations/{integration_id}/revoke", response_model=IntegrationRead)
def revoke_integration(
    client_id: int,
    integration_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> Integration:
    """Revoke an integration and its stored OAuth credentials, recording audit history."""
    client = get_authorized_client(db, tenant, client_id)
    integration = db.execute(
        select(Integration).where(
            Integration.id == integration_id,
            Integration.client_id == client.id,
        )
    ).scalar_one_or_none()
    if integration is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Integration not found"
        )

    now = datetime.now(timezone.utc)
    prev_status = integration.status
    integration.status = "revoked"
    integration.revoked_at = now
    if integration.credential is not None:
        integration.credential.revoked_at = now

    db.add(
        AuditHistory(
            client_id=client.id,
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


# ---------------------------------------------------------------------------
# Client-Specific SEO Data Access
# ---------------------------------------------------------------------------
@router.get("/{client_id}/seo-data")
def get_client_seo_data(
    client_id: int,
    tenant: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> dict:
    """Return tenant-isolated SEO metrics, audits, and workflow history for a client."""
    client = get_authorized_client(db, tenant, client_id)
    workflows = db.execute(
        select(WorkflowRun).where(WorkflowRun.client_id == client.id)
    ).scalars().all()
    audits = db.execute(
        select(AuditResult).where(AuditResult.client_id == client.id)
    ).scalars().all()
    metrics = db.execute(
        select(SeoMetric).where(SeoMetric.client_id == client.id)
    ).scalars().all()

    return {
        "client_id": client.id,
        "agency_id": client.agency_id,
        "workflow_runs": [
            {"id": w.id, "website_id": w.website_id, "run_date": w.run_date.isoformat(), "status": w.status}
            for w in workflows
        ],
        "audit_results": [
            {"id": a.id, "website_id": a.website_id, "overall_score": a.overall_score, "issues_count": a.issues_count}
            for a in audits
        ],
        "seo_metrics": [
            {"id": m.id, "website_id": m.website_id, "metric_date": m.metric_date.isoformat(), "clicks": m.clicks}
            for m in metrics
        ],
    }
