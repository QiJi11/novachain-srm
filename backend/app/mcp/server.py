"""Spec-compliant JSON-RPC 2.0 MCP server (stdio transport + testable handler)."""

from __future__ import annotations

import json
import sys
from typing import Any

from app.config import get_settings
from app.mcp.tools import McpToolRegistry
from app.retrieval.hybrid_retriever import HybridRetriever
from app.storage.sqlite_store import SQLiteStore


class McpJsonRpcServer:
    """Handles MCP initialize, tools/list, and tools/call JSON-RPC 2.0 messages."""

    PROTOCOL_VERSION = "2024-11-05"

    def __init__(self, registry: McpToolRegistry) -> None:
        self.registry = registry

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        req_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}

        if method == "notifications/initialized":
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "quoteflow-mcp-server", "version": "1.0.0"},
                },
            }

        if method == "tools/list":
            tools = [
                {
                    "name": t.name,
                    "description": t.description,
                    "inputSchema": t.input_schema,
                }
                for t in self.registry.list_tools()
            ]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}}

        if method == "tools/call":
            tool_name = params.get("name", "")
            arguments = params.get("arguments") or {}
            res = self.registry.call_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": not res.ok,
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(res.model_dump(), ensure_ascii=False),
                        }
                    ],
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def run_stdio_server() -> None:
    """Run MCP server over stdin/stdout (newline-delimited JSON-RPC 2.0)."""
    settings = get_settings()
    store = SQLiteStore(settings.sqlite_path)
    retriever = HybridRetriever(store.list_skus(), store.list_rules(), settings.empty_recall_threshold)
    server = McpJsonRpcServer(McpToolRegistry(store, retriever))

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            reply = server.handle_message(msg)
        except Exception as exc:
            reply = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    run_stdio_server()
