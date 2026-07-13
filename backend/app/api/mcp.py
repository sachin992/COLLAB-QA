from fastapi import APIRouter
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from .activity import activity_hub
from ..config import settings
from ..models import (
    GithubProfileSummaryRequest,
    GithubProfileSummaryResponse,
    MCPToolsResponse,
)
from ...gateway.client import gateway_client


router = APIRouter(prefix="/mcp", tags=["mcp"])

llm = ChatOpenAI(model=settings.openai_model, api_key=settings.openai_api_key, temperature=0)


@router.get("/tools", response_model=MCPToolsResponse)
async def list_discovered_tools() -> MCPToolsResponse:
    tools = await gateway_client.list_tools_by_server()
    return MCPToolsResponse(servers=tools)


@router.post("/github/profile-summary", response_model=GithubProfileSummaryResponse)
async def github_profile_summary(payload: GithubProfileSummaryRequest) -> GithubProfileSummaryResponse:
    await activity_hub.publish(
        payload.session_id,
        {
            "stage": "mcp_profile_summary_request",
            "github_url": payload.github_url,
        },
    )

    profile_data = await gateway_client.call_tool(
        session_id=payload.session_id,
        tool_name="github_profile_overview",
        args={"github_url": payload.github_url},
    )

    prompt = [
        SystemMessage(
            content=(
                "You are an expert technical profile analyst. "
                "Summarize the GitHub profile in a concise, client-ready format with: "
                "1) profile snapshot, 2) strengths, 3) project/repo highlights, 4) suggested positioning."
            )
        ),
        HumanMessage(
            content=(
                f"GitHub URL: {payload.github_url}\n"
                f"Profile data:\n{profile_data}\n\n"
                "Return a crisp summary suitable for a sales/demo context."
            )
        ),
    ]

    response = await llm.ainvoke(prompt)
    summary = response.content if isinstance(response.content, str) else str(response.content)

    await activity_hub.publish(
        payload.session_id,
        {
            "stage": "mcp_profile_summary_done",
            "github_url": payload.github_url,
        },
    )

    return GithubProfileSummaryResponse(
        session_id=payload.session_id,
        github_url=payload.github_url,
        summary=summary,
        profile_data=profile_data,
    )
