"""End-to-end tests for LangGraph workflow, SSE stream, citation guard, and HITL idempotency."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from app.agent.workflow import QuoteAuditWorkflow
from app.llm.client import LLMClient
from app.mcp.tools import McpToolRegistry
from app.observability.tracer import RunObservabilityBroker
from app.retrieval.hybrid_retriever import HybridRetriever
from app.storage.sqlite_store import SQLiteStore


def test_langgraph_high_risk_demo_and_citation_guard(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "wf.db")
    retriever = HybridRetriever(store.list_skus(), store.list_rules(), empty_recall_threshold=0.36)
    mcp = McpToolRegistry(store, retriever)
    llm = LLMClient(mode="sandbox")
    broker = RunObservabilityBroker(store)
    wf = QuoteAuditWorkflow(store, retriever, mcp, llm, broker)

    from app.storage.seed_data import DEMO_QUOTES

    demo = DEMO_QUOTES["demo_high_risk"]
    run = asyncio.run(
        wf.execute_run(
            run_id="run-test-hr",
            filename=demo["filename"],
            retrieval_mode="hybrid",
            compress_context=True,
            raw_text=demo["raw_text"],
        )
    )
    assert run.status == "awaiting_approval"
    assert run.audit_report is not None
    assert run.audit_report.overall_risk == "HIGH"
    assert run.audit_report.empty_recall_items == [4]
    assert run.audit_report.stripped_invalid_citations == []
    assert "POL-02" in run.audit_report.verified_citations or any(
        v.rule_id == "POL-02" for v in run.audit_report.violations
    )
    assert run.tokens_saved_pct > 25.0
    assert store.count_erp_orders() == 0


def test_api_run_sse_and_hitl_sha256_idempotency(client: TestClient) -> None:
    create_resp = client.post(
        "/api/v1/runs",
        json={"demo_id": "demo_compliant", "retrieval_mode": "hybrid", "compress_context": True},
    )
    assert create_resp.status_code == 200
    run_id = create_resp.json()["run_id"]

    # Stream SSE until done
    with client.stream("GET", f"/api/v1/runs/{run_id}/stream") as sse_resp:
        assert sse_resp.status_code == 200
        body = "".join(chunk for chunk in sse_resp.iter_text())
    assert "event: span" in body
    assert "event: approval_required" in body
    assert "event: done" in body

    run_detail = client.get(f"/api/v1/runs/{run_id}").json()
    proposal_id = run_detail["proposal_id"]
    proposal = client.get(f"/api/v1/approvals/{proposal_id}").json()
    assert proposal["status"] == "PENDING_APPROVAL"

    # Tampered SHA-256 hash must return 409 Conflict
    bad_resp = client.post(
        f"/api/v1/approvals/{proposal_id}/decision",
        json={
            "decision": "approve",
            "expected_payload_hash": "0" * 64,
            "reviewer": "qa-tester",
        },
    )
    assert bad_resp.status_code == 409

    # First valid approve commits ERP PO
    ok_resp = client.post(
        f"/api/v1/approvals/{proposal_id}/decision",
        json={
            "decision": "approve",
            "expected_payload_hash": proposal["payload_hash"],
            "reviewer": "qa-tester",
            "note": "符合基准",
        },
    )
    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()
    assert ok_data["idempotent_replay"] is False
    po_number = ok_data["proposal"]["erp_po_number"]
    assert po_number.startswith("ERP-PO-")

    # Second duplicate approve returns idempotent_replay=True with exact same PO
    replay_resp = client.post(
        f"/api/v1/approvals/{proposal_id}/decision",
        json={
            "decision": "approve",
            "expected_payload_hash": proposal["payload_hash"],
            "reviewer": "qa-tester",
        },
    )
    assert replay_resp.status_code == 200
    replay_data = replay_resp.json()
    assert replay_data["idempotent_replay"] is True
    assert replay_data["proposal"]["erp_po_number"] == po_number

    health = client.get("/api/v1/health").json()
    assert health["erp_po_count"] == 1
