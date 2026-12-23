"""A small MCP client the Genie agent uses to call the SAME tools any external client would.

It talks to our own /mcp endpoint in-process (httpx ASGI transport: no network, no port to guess),
with the user's own bearer token, so the agent gets exactly the same auth, validation and
guardrails as Claude Desktop or MCP Inspector.
"""
import re
from dataclasses import dataclass

import httpx


class McpAuthError(Exception):
    pass


@dataclass
class ToolResult:
    is_error: bool
    data: dict | None = None     # structuredContent on success
    text: str = ""               # error text on failure, e.g. "ALLERGEN_CONFLICT: Cannot add ..."
    code: str | None = None      # parsed error code, if any


_CODE = re.compile(r"(?:Error executing tool \w+:\s*)?([A-Z][A-Z_]{3,}):")


class McpToolClient:
    def __init__(self, token: str):
        self._token = token
        self._id = 0
        self._tools: list[dict] | None = None

    async def _rpc(self, method: str, params: dict | None = None) -> dict:
        from .main import app  # imported lazily: main imports the chat router, which imports this module

        self._id += 1
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        payload = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}}
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://twiggy.internal", timeout=30) as client:
            resp = await client.post("/mcp", json=payload, headers=headers)
        if resp.status_code == 401:
            raise McpAuthError("The bearer token was rejected by the MCP server")
        resp.raise_for_status()
        return resp.json()

    async def list_tools(self) -> list[dict]:
        if self._tools is None:
            self._tools = (await self._rpc("tools/list"))["result"]["tools"]
        return self._tools

    async def call(self, name: str, arguments: dict) -> ToolResult:
        body = await self._rpc("tools/call", {"name": name, "arguments": arguments})
        if "error" in body:  # protocol-level problem, e.g. unknown tool
            text = body["error"].get("message", "tool call failed")
            return ToolResult(True, text=text)
        result = body["result"]
        if result.get("isError"):
            text = " ".join(c.get("text", "") for c in result.get("content", []))
            m = _CODE.search(text)
            return ToolResult(True, text=text, code=m.group(1) if m else None)
        return ToolResult(False, data=result.get("structuredContent") or {})