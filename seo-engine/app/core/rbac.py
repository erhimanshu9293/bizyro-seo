"""RBAC role and permission definitions."""

from __future__ import annotations

ROLE_PERMISSIONS: dict[str, list[str]] = {
    "super_admin": [
        "agency:read", "agency:write",
        "client:read", "client:write", "client:delete",
        "website:read", "website:write", "website:delete",
        "repository:read", "repository:write",
        "integration:read", "integration:write", "integration:revoke",
        "discovery:read", "discovery:confirm",
        "seo:read", "seo:run",
        "content:read", "content:write", "content:approve",
        "billing:read", "billing:write",
    ],
    "agency_owner": [
        "agency:read", "agency:write",
        "client:read", "client:write", "client:delete",
        "website:read", "website:write", "website:delete",
        "repository:read", "repository:write",
        "integration:read", "integration:write", "integration:revoke",
        "discovery:read", "discovery:confirm",
        "seo:read", "seo:run",
        "content:read", "content:write", "content:approve",
        "billing:read", "billing:write",
    ],
    "agency_admin": [
        "agency:read", "agency:write",
        "client:read", "client:write", "client:delete",
        "website:read", "website:write", "website:delete",
        "repository:read", "repository:write",
        "integration:read", "integration:write", "integration:revoke",
        "discovery:read", "discovery:confirm",
        "seo:read", "seo:run",
        "content:read", "content:write", "content:approve",
    ],
    "agency_manager": [
        "agency:read",
        "client:read", "client:write",
        "website:read", "website:write",
        "repository:read", "repository:write",
        "integration:read", "integration:write",
        "discovery:read", "discovery:confirm",
        "seo:read", "seo:run",
        "content:read", "content:write",
    ],
    "seo_manager": [
        "client:read",
        "website:read", "website:write",
        "repository:read",
        "integration:read",
        "seo:read", "seo:run",
        "content:read", "content:write", "content:approve",
    ],
    "seo_executive": [
        "client:read",
        "website:read",
        "seo:read", "seo:run",
        "content:read", "content:write",
    ],
    "content_manager": [
        "client:read",
        "website:read",
        "seo:read",
        "content:read", "content:write", "content:approve",
    ],
    "client_user": [
        "client:read",
        "website:read",
        "seo:read",
        "content:read",
    ],
}


def get_permissions_for_role(role: str) -> list[str]:
    """Return granted permission codes for a role name."""
    return ROLE_PERMISSIONS.get(role.lower(), [])
