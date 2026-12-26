"""GitHub organization/repo selection, mapping, framework detection, code analysis, and PR workflow."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, get_authorized_client, get_db, require_permission
from app.core.security import decrypt_secret
from app.integrations.github import (
    GitHubClient,
    analyze_source_files_for_seo,
    detect_framework_from_files,
)
from app.models.governance import ApprovalRequest, AuditHistory
from app.models.integration import Integration, Repository
from app.models.seo_data import AuditResult
from app.schemas.client import RepositoryRead

router = APIRouter()


def _get_active_github_client(db: Session, tenant: TenantContext, client_id: int) -> GitHubClient:
    get_authorized_client(db, tenant, client_id)
    integration = db.execute(
        select(Integration).where(
            Integration.client_id == client_id,
            Integration.agency_id == tenant.agency_id,
            Integration.provider == "github",
            Integration.status == "connected",
            Integration.revoked_at.is_(None),
        )
    ).scalar_one_or_none()
    if integration is None or integration.credential is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active GitHub connection found for this client",
        )
    token = decrypt_secret(integration.credential.access_token_encrypted)
    return GitHubClient(token)


class MapRepositoryRequest(BaseModel):
    website_id: Optional[int] = None
    owner: str
    name: str
    default_branch: str = "main"


class CreateOptimizationPrRequest(BaseModel):
    file_path: str
    file_content: str
    commit_message: str
    pr_title: str
    pr_body: str = "Automated SEO optimization proposed by Bizyro AI."


@router.get("/orgs")
def list_github_orgs(
    client_id: int = Query(...),
    tenant: TenantContext = Depends(require_permission("repository:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    gh = _get_active_github_client(db, tenant, client_id)
    return gh.list_orgs()


@router.get("/repos")
def list_github_repos(
    client_id: int = Query(...),
    org: Optional[str] = Query(default=None),
    tenant: TenantContext = Depends(require_permission("repository:read")),
    db: Session = Depends(get_db),
) -> list[dict]:
    gh = _get_active_github_client(db, tenant, client_id)
    return gh.list_repos(org=org)


@router.post(
    "/clients/{client_id}/repositories/map",
    response_model=RepositoryRead,
    status_code=status.HTTP_201_CREATED,
)
def map_repository_with_framework_detection(
    client_id: int,
    payload: MapRepositoryRequest,
    tenant: TenantContext = Depends(require_permission("repository:write")),
    db: Session = Depends(get_db),
) -> Repository:
    """Map a selected GitHub repo to a client/website and auto-detect its framework."""
    gh = _get_active_github_client(db, tenant, client_id)
    file_names, pkg_json = gh.get_root_tree(payload.owner, payload.name)
    stack = detect_framework_from_files(file_names, pkg_json)

    repo = Repository(
        agency_id=tenant.agency_id,
        client_id=client_id,
        website_id=payload.website_id,
        provider="github",
        owner=payload.owner,
        name=payload.name,
        full_name=f"{payload.owner}/{payload.name}",
        default_branch=payload.default_branch,
        detected_stack=stack,
    )
    db.add(repo)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Repository already mapped to this client",
        )
    db.refresh(repo)
    return repo


@router.post("/repositories/{repo_id}/analyze")
def analyze_repository_source(
    repo_id: int,
    paths: list[str] = Query(default=["src/app/layout.tsx", "public/robots.txt"]),
    tenant: TenantContext = Depends(require_permission("seo:run")),
    db: Session = Depends(get_db),
) -> dict:
    """Fetch key source files from GitHub and run static technical SEO analysis."""
    repo = db.execute(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    gh = _get_active_github_client(db, tenant, repo.client_id)
    files: dict[str, str] = {}
    for p in paths[:10]:
        content = gh.fetch_file_text(repo.owner, repo.name, p)
        if content is not None:
            files[p] = content

    issues = analyze_source_files_for_seo(files, repo.detected_stack or "unknown")
    if repo.website_id is not None:
        db.add(
            AuditResult(
                client_id=repo.client_id,
                website_id=repo.website_id,
                overall_score=max(0.0, 100.0 - len(issues) * 15.0),
                issues_count=len(issues),
                findings_json={"source": "github_code_analysis", "issues": issues},
            )
        )
        db.commit()

    return {
        "repository_id": repo.id,
        "full_name": repo.full_name,
        "detected_stack": repo.detected_stack,
        "files_analyzed": list(files.keys()),
        "issues": issues,
    }


@router.post("/repositories/{repo_id}/pull-requests", status_code=status.HTTP_201_CREATED)
def create_optimization_pull_request(
    repo_id: int,
    payload: CreateOptimizationPrRequest,
    tenant: TenantContext = Depends(require_permission("repository:write")),
    db: Session = Depends(get_db),
) -> dict:
    """Create a dedicated branch and Pull Request (never modifying default branch directly)."""
    repo = db.execute(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    gh = _get_active_github_client(db, tenant, repo.client_id)
    branch_name = f"bizyro-seo/opt-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    pr_info = gh.create_branch_and_pr(
        owner=repo.owner,
        repo=repo.name,
        base_branch=repo.default_branch,
        branch_name=branch_name,
        file_path=payload.file_path,
        file_content=payload.file_content,
        commit_message=payload.commit_message,
        pr_title=payload.pr_title,
        pr_body=payload.pr_body,
    )

    approval = None
    if repo.website_id is not None:
        approval = ApprovalRequest(
            client_id=repo.client_id,
            website_id=repo.website_id,
            action_type="merge_pull_request",
            target_url=pr_info.get("pr_url") or repo.full_name,
            proposed_payload={"branch": branch_name, "pr_number": pr_info.get("pr_number")},
            status="pending",
        )
        db.add(approval)
        db.flush()

    db.add(
        AuditHistory(
            client_id=repo.client_id,
            website_id=repo.website_id,
            approval_id=approval.id if approval else None,
            action_type="create_pull_request",
            target_resource=f"github:{repo.full_name}",
            before_state={"base_branch": repo.default_branch},
            after_state=pr_info,
            rollback_supported=True,
        )
    )
    db.commit()
    return {
        **pr_info,
        "approval_id": approval.id if approval else None,
        "approval_status": "pending",
    }


@router.get("/repositories/{repo_id}/technology-report")
def get_technology_detection_report(
    repo_id: int,
    tenant: TenantContext = Depends(require_permission("repository:read")),
    db: Session = Depends(get_db),
) -> dict:
    """Return technology detection report including detected framework, languages, and root files."""
    repo = db.execute(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    gh = _get_active_github_client(db, tenant, repo.client_id)
    file_names, pkg_json = gh.get_root_tree(repo.owner, repo.name)
    languages = gh.list_languages(repo.owner, repo.name)
    stack = detect_framework_from_files(file_names, pkg_json)

    return {
        "repository_id": repo.id,
        "full_name": repo.full_name,
        "default_branch": repo.default_branch,
        "detected_framework": stack,
        "languages": languages,
        "root_files": sorted(file_names),
    }


class MergePrRequest(BaseModel):
    approval_id: int


@router.post("/repositories/{repo_id}/pull-requests/{pr_number}/merge")
def merge_authorized_pull_request(
    repo_id: int,
    pr_number: int,
    payload: MergePrRequest,
    tenant: TenantContext = Depends(require_permission("content:approve")),
    db: Session = Depends(get_db),
) -> dict:
    """Merge an optimization Pull Request only after explicit approval."""
    repo = db.execute(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.agency_id == tenant.agency_id,
        )
    ).scalar_one_or_none()
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    get_authorized_client(db, tenant, repo.client_id)
    approval = db.get(ApprovalRequest, payload.approval_id)
    if approval is None or approval.client_id != repo.client_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if approval.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Merge blocked: Pull Request approval is required before merging",
        )

    gh = _get_active_github_client(db, tenant, repo.client_id)
    merge_res = gh.merge_pull_request(owner=repo.owner, repo=repo.name, pr_number=pr_number)

    db.add(
        AuditHistory(
            client_id=repo.client_id,
            website_id=repo.website_id,
            approval_id=approval.id,
            action_type="merge_pull_request",
            target_resource=f"github:{repo.full_name}#PR-{pr_number}",
            before_state={"status": "open"},
            after_state={"status": "merged", "result": merge_res},
            rollback_supported=True,
        )
    )
    db.commit()
    return {"status": "merged", "pr_number": pr_number, "merge": merge_res}
