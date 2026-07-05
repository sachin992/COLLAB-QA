from __future__ import annotations

import os
from urllib.parse import urlparse

import requests
import uvicorn

from mcp_servers.mcp_http import MCPHttpServer, MCPTool


server = MCPHttpServer("github-mcp-server")


def github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "collab-qa-mcp",
    }
    token = os.getenv("GITHUB_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def github_repo_summary_handler(args: dict) -> dict:
    owner = str(args.get("owner", "")).strip()
    repo = str(args.get("repo", "")).strip()
    if not owner or not repo:
        repository = str(args.get("repository", "")).strip()
        if "/" in repository:
            owner, repo = repository.split("/", 1)

    if not owner or not repo:
        raise ValueError("owner and repo are required")

    base_url = f"https://api.github.com/repos/{owner}/{repo}"
    response = requests.get(base_url, headers=github_headers(), timeout=20)
    response.raise_for_status()
    repo_data = response.json()

    languages_resp = requests.get(f"{base_url}/languages", headers=github_headers(), timeout=20)
    languages = languages_resp.json() if languages_resp.ok else {}

    return {
        "repository": f"{owner}/{repo}",
        "repo": {
            "name": repo_data.get("name", ""),
            "full_name": repo_data.get("full_name", f"{owner}/{repo}"),
            "description": repo_data.get("description", ""),
            "default_branch": repo_data.get("default_branch", ""),
            "stargazers_count": repo_data.get("stargazers_count", 0),
            "forks_count": repo_data.get("forks_count", 0),
            "open_issues_count": repo_data.get("open_issues_count", 0),
            "watchers_count": repo_data.get("watchers_count", 0),
            "subscribers_count": repo_data.get("subscribers_count", 0),
            "size": repo_data.get("size", 0),
            "topics": repo_data.get("topics") or [],
            "visibility": repo_data.get("visibility", ""),
            "language": repo_data.get("language", ""),
            "created_at": repo_data.get("created_at", ""),
            "updated_at": repo_data.get("updated_at", ""),
            "pushed_at": repo_data.get("pushed_at", ""),
            "html_url": repo_data.get("html_url", ""),
            "license": (repo_data.get("license") or {}).get("spdx_id", "N/A"),
            "owner": {
                "login": (repo_data.get("owner") or {}).get("login", ""),
                "html_url": (repo_data.get("owner") or {}).get("html_url", ""),
            },
        },
        "languages": languages,
        "raw_repo": repo_data,
    }


def github_profile_overview_handler(args: dict) -> dict:
    username = str(args.get("username", "")).strip()
    github_url = str(args.get("github_url", "")).strip()

    if not username and github_url:
        parsed = urlparse(github_url)
        username = parsed.path.strip("/").split("/")[0] if parsed.path.strip("/") else ""

    if not username:
        raise ValueError("username or github_url is required")

    user_resp = requests.get(f"https://api.github.com/users/{username}", headers=github_headers(), timeout=20)
    user_resp.raise_for_status()
    user_data = user_resp.json()

    repos_resp = requests.get(
        f"https://api.github.com/users/{username}/repos",
        headers=github_headers(),
        timeout=20,
        params={"sort": "updated", "per_page": 50},
    )
    repos_resp.raise_for_status()
    repos = repos_resp.json()

    repos_payload = [
        {
            "name": repo.get("name", ""),
            "full_name": repo.get("full_name", ""),
            "description": repo.get("description", ""),
            "stars": repo.get("stargazers_count", 0),
            "forks": repo.get("forks_count", 0),
            "open_issues": repo.get("open_issues_count", 0),
            "language": repo.get("language", ""),
            "default_branch": repo.get("default_branch", ""),
            "topics": repo.get("topics") or [],
            "url": repo.get("html_url", ""),
            "created_at": repo.get("created_at", ""),
            "updated_at": repo.get("updated_at", ""),
            "pushed_at": repo.get("pushed_at", ""),
        }
        for repo in repos
    ]

    return {
        "username": username,
        "profile": user_data,
        "repositories": repos_payload,
        "raw_repositories": repos,
    }


server.add_tool(
    MCPTool(
        name="github_repo_summary",
        description="Fetch a high-level GitHub repository summary.",
        input_schema={
            "type": "object",
            "properties": {
                "owner": {"type": "string"},
                "repo": {"type": "string"},
                "repository": {"type": "string"},
            },
        },
        handler=github_repo_summary_handler,
    )
)

server.add_tool(
    MCPTool(
        name="github_profile_overview",
        description="Fetch GitHub user profile and top repositories.",
        input_schema={
            "type": "object",
            "properties": {
                "username": {"type": "string"},
                "github_url": {"type": "string"},
            },
        },
        handler=github_profile_overview_handler,
    )
)

app = server.app


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=9004)
