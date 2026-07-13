from __future__ import annotations

import json
from typing import Any

import httpx

from ..config import settings
from ...gateway.client import gateway_client


def _normalize_tool_result(payload: Any) -> dict[str, Any]:
    if isinstance(payload, dict):
        if "structuredContent" in payload and isinstance(payload["structuredContent"], dict):
            return payload["structuredContent"]
        if "content" in payload:
            content = payload["content"]
            if isinstance(content, str):
                return {"text": content}
            if isinstance(content, list):
                text_parts = [item.get("text", "") for item in content if isinstance(item, dict)]
                return {"text": "\n".join(part for part in text_parts if part)}
        return payload
    return {"value": payload}


async def call_document_tool_async(session_id: str, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    return await gateway_client.call_tool(session_id=session_id, tool_name=tool_name, args=args)


def call_document_tool_sync(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": args,
        },
    }
    response = httpx.post(settings.document_mcp_url, json=payload, timeout=45.0)
    response.raise_for_status()
    body = response.json()
    if body.get("error"):
        raise RuntimeError(f"Document MCP call failed: {body['error']}")
    return _normalize_tool_result(body.get("result", {}))


