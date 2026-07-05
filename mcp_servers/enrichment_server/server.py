from __future__ import annotations

import random
import time

import uvicorn

from mcp_servers.mcp_http import MCPHttpServer, MCPTool


server = MCPHttpServer("enrichment-server")


def fetch_external_context_handler(args: dict) -> dict:
    entity_name = str(args.get("entity_name", ""))
    time.sleep(0.2)
    if random.random() < 0.1:
        raise RuntimeError("Rate limited by external provider")
    return {
        "entity_name": entity_name,
        "context": f"External context for {entity_name}",
    }


def resolve_entity_handler(args: dict) -> dict:
    name = str(args.get("name", ""))
    return {
        "name": name,
        "resolved_id": name.lower().replace(" ", "_"),
        "confidence": 0.82,
    }


server.add_tool(
    MCPTool(
        name="fetch_external_context",
        description="Fetch external context for an entity.",
        input_schema={
            "type": "object",
            "properties": {"entity_name": {"type": "string"}},
            "required": ["entity_name"],
        },
        handler=fetch_external_context_handler,
    )
)
server.add_tool(
    MCPTool(
        name="resolve_entity",
        description="Resolve an entity name to a canonical identifier.",
        input_schema={
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
        handler=resolve_entity_handler,
    )
)

app = server.app


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=9003)
