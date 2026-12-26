"""GitHub integration: org/repo discovery, framework detection, code analysis, branch & PR workflow."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
from typing import Any, Optional

from fastapi import HTTPException, status
import httpx

GITHUB_API_BASE = "https://api.github.com"


def detect_framework_from_files(file_names: set[str], package_json: Optional[dict[str, Any]] = None) -> str:
    """Detect web framework from repository root files and package.json dependencies."""
    lowered = {f.lower() for f in file_names}
    if any(f.startswith("next.config.") for f in lowered):
        return "nextjs"
    if "artisan" in lowered and "composer.json" in lowered:
        return "laravel"
    if "wp-config.php" in lowered or "wp-content" in lowered:
        return "wordpress"

    if package_json:
        deps = {
            **package_json.get("dependencies", {}),
            **package_json.get("devDependencies", {}),
        }
        if "next" in deps:
            return "nextjs"
        if "react" in deps:
            return "react"
        if "express" in deps:
            return "nodejs"

    if "composer.json" in lowered:
        return "php"
    if "index.html" in lowered:
        return "html"
    return "unknown"


def analyze_source_files_for_seo(files: dict[str, str], framework: str) -> list[dict[str, Any]]:
    """Analyze repository source files for common technical SEO issues."""
    issues: list[dict[str, Any]] = []
    paths_lower = {p.lower(): p for p in files}

    if not any("robots.txt" in p for p in paths_lower):
        issues.append({
            "code": "MISSING_ROBOTS_TXT",
            "severity": "medium",
            "message": "No robots.txt found in repository.",
        })

    if not any("sitemap" in p for p in paths_lower):
        issues.append({
            "code": "MISSING_SITEMAP",
            "severity": "medium",
            "message": "No sitemap configuration or sitemap.xml found in repository.",
        })

    for path, content in files.items():
        low_content = content.lower()
        if "noindex" in low_content:
            issues.append({
                "code": "NOINDEX_DIRECTIVE_FOUND",
                "severity": "high",
                "file": path,
                "message": f"Found 'noindex' directive in {path}; verify this is intentional.",
            })
        if framework == "nextjs" and path.endswith(("layout.tsx", "layout.js")) and "metadata" not in low_content and "<title" not in low_content:
            issues.append({
                "code": "MISSING_NEXTJS_METADATA",
                "severity": "high",
                "file": path,
                "message": f"Next.js layout {path} does not export metadata or define <title>.",
            })
        if path.endswith((".html", ".blade.php", ".tsx", ".jsx")) and "og:title" not in low_content and "opengraph" not in low_content:
            issues.append({
                "code": "MISSING_OPEN_GRAPH",
                "severity": "low",
                "file": path,
                "message": f"No Open Graph metadata detected in {path}.",
            })
        if path.endswith((".html", ".blade.php", ".tsx", ".jsx")) and "application/ld+json" not in low_content:
            issues.append({
                "code": "MISSING_STRUCTURED_DATA",
                "severity": "low",
                "file": path,
                "message": f"No JSON-LD structured data detected in {path}.",
            })

    return issues


class GitHubClient:
    """Thin, testable GitHub REST API client using an encrypted OAuth token."""

    def __init__(self, access_token: str) -> None:
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def list_orgs(self) -> list[dict[str, Any]]:
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(f"{GITHUB_API_BASE}/user/orgs", headers=self.headers)
        if resp.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="GitHub orgs fetch failed")
        return [{"login": o["login"], "id": o["id"]} for o in resp.json()]

    def list_repos(self, org: Optional[str] = None) -> list[dict[str, Any]]:
        url = f"{GITHUB_API_BASE}/orgs/{org}/repos" if org else f"{GITHUB_API_BASE}/user/repos"
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(url, params={"per_page": 50}, headers=self.headers)
        if resp.status_code >= 400:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="GitHub repos fetch failed")
        return [
            {
                "id": r["id"],
                "owner": r["owner"]["login"],
                "name": r["name"],
                "full_name": r["full_name"],
                "default_branch": r.get("default_branch", "main"),
                "private": r.get("private", False),
            }
            for r in resp.json()
        ]

    def get_root_tree(self, owner: str, repo: str) -> tuple[set[str], Optional[dict[str, Any]]]:
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents", headers=self.headers)
            if resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to read repository root")
            entries = resp.json()
            names = {e["name"] for e in entries if isinstance(e, dict) and "name" in e}

            pkg_json = None
            if "package.json" in names:
                pkg_resp = http.get(
                    f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/package.json",
                    headers=self.headers,
                )
                if pkg_resp.status_code == 200 and pkg_resp.json().get("content"):
                    raw = base64.b64decode(pkg_resp.json()["content"]).decode("utf-8", errors="ignore")
                    pkg_json = json.loads(raw)
        return names, pkg_json

    def fetch_file_text(self, owner: str, repo: str, path: str) -> Optional[str]:
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}", headers=self.headers)
        if resp.status_code != 200:
            return None
        content = resp.json().get("content")
        if not content:
            return None
        return base64.b64decode(content).decode("utf-8", errors="ignore")

    def create_branch_and_pr(
        self,
        *,
        owner: str,
        repo: str,
        base_branch: str,
        branch_name: str,
        file_path: str,
        file_content: str,
        commit_message: str,
        pr_title: str,
        pr_body: str,
    ) -> dict[str, Any]:
        with httpx.Client(timeout=15.0) as http:
            ref_resp = http.get(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/ref/heads/{base_branch}",
                headers=self.headers,
            )
            if ref_resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to get base branch SHA")
            base_sha = ref_resp.json()["object"]["sha"]

            branch_resp = http.post(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/refs",
                headers=self.headers,
                json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
            )
            if branch_resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to create branch")

            encoded = base64.b64encode(file_content.encode("utf-8")).decode("ascii")
            put_resp = http.put(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{file_path}",
                headers=self.headers,
                json={
                    "message": commit_message,
                    "content": encoded,
                    "branch": branch_name,
                },
            )
            if put_resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to commit file to branch")

            pr_resp = http.post(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls",
                headers=self.headers,
                json={
                    "title": pr_title,
                    "body": pr_body,
                    "head": branch_name,
                    "base": base_branch,
                },
            )
            if pr_resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Failed to open Pull Request")
            pr = pr_resp.json()
            return {
                "branch": branch_name,
                "pr_number": pr.get("number"),
                "pr_url": pr.get("html_url"),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }

    def list_languages(self, owner: str, repo: str) -> dict[str, int]:
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(f"{GITHUB_API_BASE}/repos/{owner}/{repo}/languages", headers=self.headers)
        if resp.status_code != 200:
            return {}
        return resp.json()

    def merge_pull_request(self, *, owner: str, repo: str, pr_number: int) -> dict[str, Any]:
        with httpx.Client(timeout=15.0) as http:
            resp = http.put(
                f"{GITHUB_API_BASE}/repos/{owner}/{repo}/pulls/{pr_number}/merge",
                headers=self.headers,
                json={"merge_method": "squash"},
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"GitHub PR merge failed ({resp.status_code})",
            )
        return resp.json()
