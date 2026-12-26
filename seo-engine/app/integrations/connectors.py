"""Modular website connectors for WordPress, Laravel, Next.js, React, and Generic REST."""

from __future__ import annotations

from typing import Any, Protocol

from fastapi import HTTPException, status
import httpx


class WebsiteConnector(Protocol):
    """Protocol implemented by all CMS/website publishing connectors."""

    def test_connection(self) -> dict[str, Any]:
        ...

    def retrieve_content(self, limit: int = 10) -> dict[str, Any]:
        ...

    def publish(self, payload: dict[str, Any]) -> dict[str, Any]:
        ...


class _BaseRestConnector:
    provider_name: str = "generic_rest"
    health_path: str = "/api/seo/health"
    content_path: str = "/api/seo/content"
    publish_path: str = "/api/seo/publish"

    def __init__(self, base_url: str, access_token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {access_token}"}

    def test_connection(self) -> dict[str, Any]:
        url = f"{self.base_url}{self.health_path}"
        with httpx.Client(timeout=10.0) as http:
            resp = http.get(url, headers=self.headers)
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"{self.provider_name} connection test failed ({resp.status_code})",
            )
        return {"provider": self.provider_name, "connected": True, "status_code": resp.status_code}

    def retrieve_content(self, limit: int = 10) -> dict[str, Any]:
        url = f"{self.base_url}{self.content_path}"
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(url, params={"limit": limit}, headers=self.headers)
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"{self.provider_name} content retrieval failed ({resp.status_code})",
            )
        return {"provider": self.provider_name, "items": resp.json()}

    def publish(self, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.base_url}{self.publish_path}"
        with httpx.Client(timeout=15.0) as http:
            resp = http.post(url, headers=self.headers, json=payload.get("data", {}))
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"{self.provider_name} publish failed ({resp.status_code})",
            )
        return {"provider": self.provider_name, "remote": resp.json()}


class WordPressConnector(_BaseRestConnector):
    """WordPress REST API (/wp-json/wp/v2) connector."""

    provider_name = "wordpress"
    health_path = "/wp-json/wp/v2/types"
    content_path = "/wp-json/wp/v2/posts"

    def retrieve_content(self, limit: int = 10) -> dict[str, Any]:
        url = f"{self.base_url}/wp-json/wp/v2/posts"
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(url, params={"per_page": limit}, headers=self.headers)
        if resp.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="WordPress content retrieval failed")
        return {"provider": "wordpress", "items": resp.json()}

    def publish(self, payload: dict[str, Any]) -> dict[str, Any]:
        resource = payload.get("resource", "posts")
        url = f"{self.base_url}/wp-json/wp/v2/{resource}"
        with httpx.Client(timeout=15.0) as http:
            resp = http.post(url, headers=self.headers, json=payload.get("data", {}))
        if resp.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="WordPress publish failed")
        return {"provider": "wordpress", "remote": resp.json()}


class LaravelConnector(_BaseRestConnector):
    """Laravel authorized SEO REST API connector."""

    provider_name = "laravel"


class NextJsConnector(_BaseRestConnector):
    """Next.js authorized CMS/revalidation connector."""

    provider_name = "nextjs"


class ReactConnector(_BaseRestConnector):
    """React deployment & headless SEO API connector."""

    provider_name = "react"


class GenericRestConnector(_BaseRestConnector):
    """Generic authorized REST API connector."""

    provider_name = "generic_rest"


CONNECTOR_REGISTRY: dict[str, type[_BaseRestConnector]] = {
    "wordpress": WordPressConnector,
    "laravel": LaravelConnector,
    "nextjs": NextJsConnector,
    "react": ReactConnector,
    "generic_rest": GenericRestConnector,
}


def build_connector(provider: str, base_url: str, access_token: str) -> WebsiteConnector:
    """Factory returning the appropriate website connector."""
    cls = CONNECTOR_REGISTRY.get(provider.lower())
    if cls is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported website connector provider: {provider}",
        )
    return cls(base_url, access_token)
