"""Pydantic schemas for agencies, clients, websites, repositories, and integrations."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class AgencyCreate(BaseModel):
    external_id: str
    name: str
    owner_email: str


class AgencyUpdate(BaseModel):
    name: Optional[str] = None
    owner_email: Optional[str] = None
    is_active: Optional[bool] = None


class AgencyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    external_id: str
    name: str
    owner_email: str
    is_active: bool
    created_at: datetime


class ClientCreate(BaseModel):
    external_id: str
    name: str
    email: str


class ClientUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    is_active: Optional[bool] = None


class ClientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: Optional[int]
    external_id: str
    name: str
    email: str
    is_active: bool
    deleted_at: Optional[datetime]
    created_at: datetime


class ClientMemberCreate(BaseModel):
    user_id: int
    role_name: str = "viewer"


class ClientMemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    user_id: int
    role_name: str
    created_at: datetime


class WebsiteCreate(BaseModel):
    external_id: str
    domain: str


class WebsiteUpdate(BaseModel):
    domain: Optional[str] = None
    is_active: Optional[bool] = None


class WebsiteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: Optional[int]
    client_id: int
    external_id: str
    domain: str
    is_active: bool
    deleted_at: Optional[datetime]
    created_at: datetime


class RepositoryCreate(BaseModel):
    website_id: Optional[int] = None
    provider: str = "github"
    owner: str
    name: str
    default_branch: str = "main"
    detected_stack: Optional[str] = None


class RepositoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    client_id: int
    website_id: Optional[int]
    provider: str
    owner: str
    name: str
    full_name: str
    default_branch: str
    detected_stack: Optional[str]
    is_active: bool
    created_at: datetime


class IntegrationCreate(BaseModel):
    website_id: Optional[int] = None
    provider: str
    account_label: Optional[str] = None
    granted_scopes: list[str] = Field(default_factory=list)
    metadata_json: Optional[dict[str, Any]] = None
    access_token: str
    refresh_token: Optional[str] = None
    token_expiry: Optional[datetime] = None


class IntegrationRead(BaseModel):
    """Safe integration representation; NEVER exposes access or refresh tokens."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    agency_id: int
    client_id: int
    website_id: Optional[int]
    provider: str
    status: str
    account_label: Optional[str]
    granted_scopes: Optional[list[str]]
    metadata_json: Optional[dict[str, Any]]
    last_synced_at: Optional[datetime]
    error_log: Optional[str]
    revoked_at: Optional[datetime]
    created_at: datetime
