"""Minimal MCP client interface with allowlists and permission gating (Part C1 & G1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from backend.core.errors import NovaOSError
from backend.tools.network import validate_safe_url


class MCPConfigurationError(NovaOSError):
    """Raised when an MCP server is unconfigured or blocked."""


@dataclass(frozen=True)
class MCPServerConfig:
    name: str
    endpoint_url: str
    allowed_tools: frozenset[str] = field(default_factory=frozenset)
    status: str = "AWAITING_CONFIGURATION"


class MCPClient:
    """HTTP JSON-RPC MCP client validating allowed servers/tools and SSRF safety."""

    def __init__(
        self,
        servers: dict[str, MCPServerConfig] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.servers = servers or {}
        self._transport = transport

    def list_servers(self) -> list[dict[str, Any]]:
        return [
            {
                "name": s.name,
                "endpoint_url": s.endpoint_url,
                "allowed_tools": sorted(s.allowed_tools),
                "status": s.status,
            }
            for s in sorted(self.servers.values(), key=lambda x: x.name)
        ]

    def call_tool(
        self,
        *,
        server_name: str,
        tool_name: str,
        arguments: dict[str, Any],
        timeout_seconds: float = 15.0,
    ) -> dict[str, Any]:
        cfg = self.servers.get(server_name)
        if cfg is None:
            raise MCPConfigurationError(f"MCP server '{server_name}' is not configured.")
        if cfg.status != "READY":
            raise MCPConfigurationError(
                f"MCP server '{server_name}' is '{cfg.status}', not READY."
            )
        if cfg.allowed_tools and tool_name not in cfg.allowed_tools:
            raise MCPConfigurationError(
                f"Tool '{tool_name}' is not allowlisted on MCP server '{server_name}'."
            )
        validate_safe_url(cfg.endpoint_url)
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
        with httpx.Client(timeout=timeout_seconds, transport=self._transport) as client:
            resp = client.post(cfg.endpoint_url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else {"result": data}
