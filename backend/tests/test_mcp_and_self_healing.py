"""Tests for MCP tool Pydantic validation, parameter self-healing, and JSON-RPC 2.0 server."""

from __future__ import annotations

from pathlib import Path

from app.mcp.server import McpJsonRpcServer
from app.mcp.tools import McpToolRegistry
from app.retrieval.hybrid_retriever import HybridRetriever
from app.storage.sqlite_store import SQLiteStore


def _make_registry(tmp_path: Path) -> McpToolRegistry:
    store = SQLiteStore(tmp_path / "mcp_test.db")
    retriever = HybridRetriever(store.list_skus(), store.list_rules(), empty_recall_threshold=0.36)
    return McpToolRegistry(store=store, retriever=retriever)


def test_mcp_self_healing_dirty_price_and_whitespace(tmp_path: Path) -> None:
    reg = _make_registry(tmp_path)
    res = reg.call_tool(
        "get_price_benchmark",
        {
            "sku_id": "  std-sku-1003  ",
            "quoted_unit_price": "¥1,280.00元",
            "quantity": " 4 ",
        },
    )
    assert res.ok is True
    assert res.result is not None
    assert res.result["sku_id"] == "STD-SKU-1003"
    assert res.result["quoted_unit_price"] == 1280.0
    assert len(res.self_healed) >= 2


def test_mcp_invalid_args_return_clean_validation_error(tmp_path: Path) -> None:
    reg = _make_registry(tmp_path)
    res = reg.call_tool(
        "get_price_benchmark",
        {"sku_id": "STD-SKU-1001", "quoted_unit_price": "not-a-number", "quantity": 1},
    )
    assert res.ok is False
    assert "Pydantic 参数校验失败" in (res.error or "")


def test_mcp_jsonrpc_server_protocol(tmp_path: Path) -> None:
    reg = _make_registry(tmp_path)
    server = McpJsonRpcServer(reg)

    init_resp = server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "quoteflow-mcp-server"

    list_resp = server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp is not None
    names = [t["name"] for t in list_resp["result"]["tools"]]
    assert names == [
        "parse_quote_document",
        "match_standard_sku",
        "get_price_benchmark",
        "search_compliance_policy",
        "propose_erp_po_writeback",
    ]

    call_resp = server.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "search_compliance_policy",
                "arguments": {"query": "预付 80%", "mode": "hybrid", "top_k": 3},
            },
        }
    )
    assert call_resp is not None
    assert call_resp["result"]["isError"] is False
    assert "POL-03" in call_resp["result"]["content"][0]["text"]
