from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import FastAPI
from pydantic import BaseModel


class MCPRequest(BaseModel):
    jsonrpc: str
    id: int | str | None = None
    method: str
    params: dict[str, Any] | None = None


@dataclass
class MCPTool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[dict[str, Any]], dict[str, Any]]


class MCPHttpServer:
    def __init__(self, server_name: str, version: str = "0.1.0") -> None:
        self.server_name = server_name
        self.version = version
        self.tools: dict[str, MCPTool] = {}
        self.app = FastAPI(title=f"{server_name} MCP")
        self._register_routes()

    def add_tool(self, tool: MCPTool) -> None:
        self.tools[tool.name] = tool

    def _result_payload(self, request_id: int | str | None, result: dict[str, Any]) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "structuredContent": result,
                "content": [{"type": "text", "text": json.dumps(result, default=str)}],
            },
        }

    def _error_payload(self, request_id: int | str | None, code: int, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": code,
                "message": message,
            },
        }

    def _register_routes(self) -> None:
        @self.app.get("/health")
        def health() -> dict[str, str]:
            return {"status": "ok", "server": self.server_name}

        @self.app.post("/mcp")
        def mcp(request: MCPRequest) -> dict[str, Any]:
            params = request.params or {}

            if request.method == "initialize":
                return {
                    "jsonrpc": "2.0",
                    "id": request.id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": self.server_name, "version": self.version},
                        "capabilities": {"tools": {}},
                    },
                }

            if request.method == "tools/list":
                return {
                    "jsonrpc": "2.0",
                    "id": request.id,
                    "result": {
                        "tools": [
                            {
                                "name": tool.name,
                                "description": tool.description,
                                "inputSchema": tool.input_schema,
                            }
                            for tool in self.tools.values()
                        ]
                    },
                }

            if request.method == "tools/call":
                tool_name = params.get("name")
                arguments = params.get("arguments") or {}
                if tool_name not in self.tools:
                    return self._error_payload(request.id, -32601, f"Tool not found: {tool_name}")
                try:
                    result = self.tools[tool_name].handler(arguments)
                    return self._result_payload(request.id, result)
                except Exception as exc:  # noqa: BLE001
                    return self._error_payload(request.id, -32000, f"Tool execution failed: {exc}")

            return self._error_payload(request.id, -32601, f"Method not supported: {request.method}")
