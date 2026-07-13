import asyncio
import json
from time import perf_counter
from typing import Any

import httpx

from ..app.api.activity import activity_hub
from ..app.config import settings
from .circuit_breaker import CircuitBreaker
from .dlq import DeadLetterQueue
from .registry import DEFAULT_SERVERS
from .retry import with_exponential_backoff


class GatewayClient:
    def __init__(self) -> None:
        self.client = httpx.AsyncClient(timeout=45.0)
        self.registry: dict[str, str] = {}
        self.servers = {server.name: server for server in DEFAULT_SERVERS}
        self.breakers: dict[str, CircuitBreaker] = {}
        self.dlq = DeadLetterQueue(settings.dlq_path)
        self._discover_lock = asyncio.Lock()
        self._discovered = False
        self._request_id = 0

    def _discover(self) -> None:
        for server in DEFAULT_SERVERS:
            self.breakers[server.name] = CircuitBreaker()
            for tool in server.tools:
                self.registry[tool] = server.name

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _headers_for_server(self, server_name: str) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        server = self.servers[server_name]
        if server.requires_auth and settings.github_token:
            headers["Authorization"] = f"Bearer {settings.github_token}"
        return headers

    async def _rpc_call(self, server_name: str, method: str, params: dict[str, Any]) -> dict[str, Any]:
        server = self.servers[server_name]
        payload = {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": method,
            "params": params,
        }
        response = await self.client.post(server.url, json=payload, headers=self._headers_for_server(server_name))
        response.raise_for_status()
        body = response.json()
        if body.get("error"):
            raise RuntimeError(f"MCP {method} failed on {server_name}: {body['error']}")
        return body.get("result", {})

    async def _discover_dynamic(self) -> None:
        async with self._discover_lock:
            if self._discovered:
                return

            self._discover()
            for server_name in self.servers:
                try:
                    await self._rpc_call(
                        server_name,
                        "initialize",
                        {
                            "protocolVersion": "2024-11-05",
                            "clientInfo": {"name": "collab-qa-gateway", "version": "0.1.0"},
                            "capabilities": {},
                        },
                    )
                    tools_result = await self._rpc_call(server_name, "tools/list", {})
                    for tool in tools_result.get("tools", []):
                        tool_name = tool.get("name")
                        if tool_name:
                            self.registry[tool_name] = server_name
                except Exception:
                    # Keep static registry and let runtime retries/DLQ handle temporary outages.
                    continue

            self._discovered = True

    @staticmethod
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

    async def call_tool(self, session_id: str, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        await self._discover_dynamic()

        if tool_name not in self.registry:
            raise ValueError(f"Unknown tool: {tool_name}")

        server_name = self.registry[tool_name]
        breaker = self.breakers[server_name]

        if not breaker.can_attempt():
            raise RuntimeError(f"Circuit breaker open for {server_name}")

        await activity_hub.publish(
            session_id,
            {
                "stage": "gateway_dispatch",
                "server": server_name,
                "tool": tool_name,
                "args": args,
            },
        )

        async def operation() -> dict[str, Any]:
            start = perf_counter()
            rpc_result = await self._rpc_call(server_name, "tools/call", {"name": tool_name, "arguments": args})
            result = self._normalize_tool_result(rpc_result)
            elapsed_ms = int((perf_counter() - start) * 1000)
            payload_str = json.dumps(result, default=str)
            truncated = False
            if len(payload_str) > settings.max_tool_result_chars:
                result = {"truncated": True, "preview": payload_str[: settings.max_tool_result_chars]}
                truncated = True

            await activity_hub.publish(
                session_id,
                {
                    "stage": "gateway_result",
                    "server": server_name,
                    "tool": tool_name,
                    "latency_ms": elapsed_ms,
                    "truncated": truncated,
                },
            )
            return result

        try:
            result = await with_exponential_backoff(operation=operation, max_retries=3)
            breaker.on_success()
            return result
        except Exception as exc:  # noqa: BLE001
            breaker.on_failure()
            self.dlq.write(
                {
                    "session_id": session_id,
                    "server": server_name,
                    "tool": tool_name,
                    "args": args,
                    "error": str(exc),
                }
            )
            await activity_hub.publish(
                session_id,
                {
                    "stage": "gateway_dlq",
                    "message": f"[Gateway] {tool_name} failed after retries and was logged to DLQ",
                },
            )
            raise

    async def list_tools_by_server(self) -> dict[str, list[str]]:
        await self._discover_dynamic()
        tools_by_server: dict[str, list[str]] = {name: [] for name in self.servers.keys()}
        for tool_name, server_name in self.registry.items():
            tools_by_server.setdefault(server_name, []).append(tool_name)
        for server_name in list(tools_by_server.keys()):
            tools_by_server[server_name] = sorted(set(tools_by_server[server_name]))
        return tools_by_server


gateway_client = GatewayClient()
