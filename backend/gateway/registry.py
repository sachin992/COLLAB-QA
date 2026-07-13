from dataclasses import dataclass

from ..app.config import settings


@dataclass
class ServerConfig:
    name: str
    url: str
    tools: list[str]
    requires_auth: bool = False


DEFAULT_SERVERS = [
    ServerConfig(
        name="document",
        url=settings.document_mcp_url,
        tools=[
            "search_docs",
        ],
    ),
    ServerConfig(
        name="github",
        url=settings.github_mcp_url,
        tools=["github_repo_summary", "github_profile_overview"],
        requires_auth=True,
    ),
]
