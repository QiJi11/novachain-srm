"""End-to-end live FastAPI HTTP + SRM Dashboard/Orders + SSE + HITL + MCP smoke verification script."""

from __future__ import annotations

import argparse
from pathlib import Path

import httpx


SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"


def run_smoke(base_url: str) -> None:
    base = base_url.rstrip("/")
    with httpx.Client(timeout=20.0) as client:
        # 1. Verify frontend static HTML & API health + queue metrics
        root_resp = client.get(f"{base}/")
        assert root_resp.status_code == 200, f"GET / failed: {root_resp.status_code}"
        assert '<div id="root"></div>' in root_resp.text

        health = client.get(f"{base}/api/v1/health").json()
        assert health["status"] == "ok"
        assert "queue_metrics" in health
        print(
            f"[1/7] HEALTH OK: storage={health['storage_backend']}, skus={health['sku_count']}, "
            f"queue_cap={health['queue_metrics']['max_concurrency']}"
        )

        # 2. Verify SRM dashboard & ERP purchase order ledger
        dash = client.get(f"{base}/api/v1/dashboard").json()
        orders = client.get(f"{base}/api/v1/orders").json()
        assert dash["approved_po_count"] >= 2
        assert len(orders) >= 2
        print(f"[2/7] SRM DASHBOARD & ORDERS OK: po_count={len(orders)}, pending={dash['pending_review_count']}")

        # 3. Upload real .xlsx high-risk quote
        xlsx = SAMPLES_DIR / "sample_high_risk_quote.xlsx"
        with xlsx.open("rb") as f:
            up = client.post(
                f"{base}/api/v1/runs/upload",
                files={
                    "file": (
                        xlsx.name,
                        f,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
                data={"retrieval_mode": "hybrid", "compress_context": "true"},
            )
        assert up.status_code == 200, up.text
        run_id = up.json()["run_id"]
        print(f"[3/7] UPLOAD XLSX OK: run_id={run_id}")

        # 4. Consume SSE stream
        events: list[str] = []
        with client.stream("GET", f"{base}/api/v1/runs/{run_id}/stream") as sse:
            assert sse.status_code == 200
            for line in sse.iter_lines():
                if line.startswith("event: "):
                    events.append(line[7:])
        assert "span" in events and "approval_required" in events and "done" in events, events
        print(f"[4/7] SSE STREAM OK: events={events}")

        # 5. Verify run details, empty-recall guard, and HITL SHA-256 lock + idempotency
        detail = client.get(f"{base}/api/v1/runs/{run_id}").json()
        assert detail["audit_report"]["overall_risk"] == "HIGH"
        assert detail["audit_report"]["empty_recall_items"] == [4]
        proposal_id = detail["proposal_id"]
        prop = client.get(f"{base}/api/v1/approvals/{proposal_id}").json()

        bad_decide = client.post(
            f"{base}/api/v1/approvals/{proposal_id}/decision",
            json={"decision": "approve", "expected_payload_hash": "a" * 64, "reviewer": "smoke"},
        )
        assert bad_decide.status_code == 409

        ok_decide = client.post(
            f"{base}/api/v1/approvals/{proposal_id}/decision",
            json={
                "decision": "approve",
                "expected_payload_hash": prop["payload_hash"],
                "reviewer": "smoke",
            },
        )
        assert ok_decide.status_code == 200
        d1 = ok_decide.json()
        assert d1["idempotent_replay"] is False
        po_num = d1["proposal"]["erp_po_number"]

        replay_decide = client.post(
            f"{base}/api/v1/approvals/{proposal_id}/decision",
            json={
                "decision": "approve",
                "expected_payload_hash": prop["payload_hash"],
                "reviewer": "smoke",
            },
        )
        assert replay_decide.status_code == 200
        d2 = replay_decide.json()
        assert d2["idempotent_replay"] is True
        assert d2["proposal"]["erp_po_number"] == po_num
        print(f"[5/7] HITL SHA-256 + IDEMPOTENT REPLAY OK: {po_num}")

        # 6. MCP self-healing dirty input test
        mcp_resp = client.post(
            f"{base}/api/v1/mcp/call",
            json={
                "tool_name": "get_price_benchmark",
                "arguments": {"sku_id": " std-sku-1001 ", "quoted_unit_price": "¥1,280.00", "quantity": "10"},
            },
        ).json()
        assert mcp_resp["ok"] is True
        assert mcp_resp["result"]["quoted_unit_price"] == 1280.0
        assert len(mcp_resp["self_healed"]) >= 2
        print(f"[6/7] MCP SELF-HEALING OK: {mcp_resp['self_healed']}")

        # 7. Eval benchmark endpoint
        eval_resp = client.post(f"{base}/api/v1/eval/run").json()
        assert eval_resp["dataset_size"] == 20
        print(f"[7/7] EVAL BENCHMARK OK: eval_id={eval_resp['eval_id']}, dataset={eval_resp['dataset_size']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8010")
    args = parser.parse_args()
    run_smoke(args.base_url)
    print("ALL E2E SMOKE CHECKS PASSED")
