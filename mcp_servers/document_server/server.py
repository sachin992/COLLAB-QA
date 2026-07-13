from __future__ import annotations

import uvicorn

from mcp_servers.document_server.app.db.session import init_db
from mcp_servers.document_server.app.services.rag.graph import graph_app
from mcp_servers.mcp_http import MCPHttpServer, MCPTool


server = MCPHttpServer("document-rag-server")


def search_docs_handler(args: dict) -> dict:
    query = str(args.get("query", ""))
    top_k = int(args.get("top_k", 4))
    allowed_source_types = args.get("allowed_source_types")
    if not isinstance(allowed_source_types, list) or not allowed_source_types:
        allowed_source_types = ["admin_kb_upload"]

    result = graph_app.invoke(
        {
            "query": query,
            "query_type": "",
            "refined_query": "",
            "route_strategy": "",
            "top_k": top_k,
            "allowed_source_types": allowed_source_types,
            "contexts": [],
        }
    )
    return {"results": result.get("contexts", [])[:top_k]}
server.add_tool(
    MCPTool(
        name="search_docs",
        description="Search indexed documents by semantic similarity.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "minimum": 1, "default": 4},
                "user_id": {"type": "string"},
                "user_role": {"type": "string", "enum": ["user", "admin"]},
                "allowed_source_types": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["query"],
        },
        handler=search_docs_handler,
    )
)

app = server.app


if __name__ == "__main__":
    init_db()
    uvicorn.run(app, host="0.0.0.0", port=9001)
