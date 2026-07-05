from __future__ import annotations

from pathlib import Path

import uvicorn

from backend.app.vector_store import vector_service
from mcp_servers.mcp_http import MCPHttpServer, MCPTool


server = MCPHttpServer("document-rag-server")


def search_docs_handler(args: dict) -> dict:
    query = str(args.get("query", ""))
    top_k = int(args.get("top_k", 4))
    user_id = args.get("user_id")
    user_role = str(args.get("user_role", "user")).lower()
    allowed_source_types = args.get("allowed_source_types")

    source_filter: dict | None = None
    if isinstance(allowed_source_types, list) and allowed_source_types:
        if len(allowed_source_types) == 1:
            source_filter = {"source_type": str(allowed_source_types[0])}
        else:
            source_filter = {"source_type": {"$in": [str(item) for item in allowed_source_types]}}

    def compose_filter(*clauses: dict | None) -> dict | None:
        valid = [clause for clause in clauses if clause]
        if not valid:
            return None
        if len(valid) == 1:
            return valid[0]
        return {"$and": valid}

    result_pool: list[dict] = []

    if user_role == "admin":
        kb_filter = compose_filter({"visibility_scope": "kb_global"}, source_filter)
        result_pool.extend(vector_service.hybrid_search(query=query, top_k=top_k, metadata_filter=kb_filter))

        if user_id:
            private_filter = compose_filter({"visibility_scope": "private"}, {"user_id": str(user_id)}, source_filter)
            result_pool.extend(
                vector_service.hybrid_search(query=query, top_k=top_k, metadata_filter=private_filter)
            )
    else:
        kb_filter = compose_filter({"visibility_scope": "kb_global"}, source_filter)
        result_pool.extend(vector_service.hybrid_search(query=query, top_k=top_k, metadata_filter=kb_filter))

        private_filter_visibility: dict = {"visibility_scope": "private"}
        private_filter_user: dict | None = {"user_id": str(user_id)} if user_id else None
        result_pool.extend(
            vector_service.hybrid_search(
                query=query,
                top_k=top_k,
                metadata_filter=compose_filter(private_filter_visibility, private_filter_user, source_filter),
            )
        )

    deduped: dict[str, dict] = {}
    for hit in result_pool:
        key = str(hit.get("chunk_id") or hit.get("doc_id"))
        if key not in deduped or float(hit.get("rerank_score", 0.0)) > float(deduped[key].get("rerank_score", 0.0)):
            deduped[key] = hit

    ranked = sorted(deduped.values(), key=lambda item: float(item.get("rerank_score", 0.0)), reverse=True)
    return {"results": ranked[:top_k]}


def get_chunk_handler(args: dict) -> dict:
    return {
        "doc_id": str(args.get("doc_id", "")),
        "chunk_id": str(args.get("chunk_id", "")),
        "text": "Chunk retrieval placeholder",
    }


def add_document_handler(args: dict) -> dict:
    file_path = Path(str(args.get("file_path", "")))
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    text = file_path.read_text(encoding="utf-8", errors="ignore")
    doc_id = file_path.stem
    chunks = vector_service.ingest_text(doc_id=doc_id, source_path=file_path, text=text)
    return {"status": "indexed", "doc_id": doc_id, "chunks": chunks, "path": str(file_path)}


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
server.add_tool(
    MCPTool(
        name="get_chunk",
        description="Get a specific chunk from a document.",
        input_schema={
            "type": "object",
            "properties": {
                "doc_id": {"type": "string"},
                "chunk_id": {"type": "string"},
            },
            "required": ["doc_id", "chunk_id"],
        },
        handler=get_chunk_handler,
    )
)
server.add_tool(
    MCPTool(
        name="add_document",
        description="Ingest a document into the vector database.",
        input_schema={
            "type": "object",
            "properties": {"file_path": {"type": "string"}},
            "required": ["file_path"],
        },
        handler=add_document_handler,
    )
)

app = server.app


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=9001)
