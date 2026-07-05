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
        tools=["search_docs", "get_chunk", "add_document"],
    ),
    ServerConfig(
        name="analysis",
        url=settings.analysis_mcp_url,
        tools=["extract_financials", "summarize_section", "compare_documents"],
    ),
    ServerConfig(
        name="enrichment",
        url=settings.enrichment_mcp_url,
        tools=["fetch_external_context", "resolve_entity"],
    ),
    ServerConfig(
        name="github",
        url=settings.github_mcp_url,
        tools=["github_repo_summary", "github_profile_overview"],
        requires_auth=True,
    ),
]
