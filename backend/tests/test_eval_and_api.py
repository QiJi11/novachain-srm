"""Tests for Eval ablation runner and FastAPI integration endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient


SAMPLES_DIR = Path(__file__).resolve().parents[2] / "data" / "samples"


def test_eval_ablation_metrics_and_token_reduction(client: TestClient) -> None:
    resp = client.post("/api/v1/eval/run")
    assert resp.status_code == 200
    data = resp.json()
    assert data["dataset_size"] == 20
    modes = {m["mode_label"]: m for m in data["modes"]}
    hyb = modes["Hybrid RRF + Compressed (生产默认)"]
    assert hyb["sku_accuracy"] >= 0.90
    assert hyb["citation_validity_rate"] == 1.0
    assert hyb["empty_recall_guard_rate"] == 1.0
    assert hyb["token_reduction_pct"] >= 50.0


def test_upload_real_xlsx_and_playground_cache(client: TestClient) -> None:
    xlsx_path = SAMPLES_DIR / "sample_compliant_quote.xlsx"
    with xlsx_path.open("rb") as f:
        up_resp = client.post(
            "/api/v1/runs/upload",
            files={
                "file": (
                    xlsx_path.name,
                    f,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={"retrieval_mode": "hybrid", "compress_context": "true"},
        )
    assert up_resp.status_code == 200
    run_id = up_resp.json()["run_id"]
    run_detail = client.get(f"/api/v1/runs/{run_id}").json()
    assert run_detail["status"] == "awaiting_approval"
    assert run_detail["audit_report"]["overall_risk"] == "LOW"

    pg1 = client.post(
        "/api/v1/search/playground",
        json={"query": "48V 无刷风机", "target": "sku", "top_k": 3},
    ).json()
    assert pg1["cache_hit"] is False
    assert pg1["hybrid"]["hits"][0]["item_id"] == "STD-SKU-1001"

    pg2 = client.post(
        "/api/v1/search/playground",
        json={"query": "48V 无刷风机", "target": "sku", "top_k": 3},
    ).json()
    assert pg2["cache_hit"] is True


def test_enterprise_seed_orders_and_dashboard(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from app.config import Settings
    from app.main import create_app

    seeded_settings = Settings(
        storage_backend="sqlite",
        sqlite_path=str(tmp_path / "seeded.db"),
        redis_url="",
        llm_mode="sandbox",
        seed_demo_records=True,
    )
    with TestClient(create_app(seeded_settings)) as tc:
        dash = tc.get("/api/v1/dashboard").json()
        assert dash["approved_po_count"] == 2
        assert dash["pending_review_count"] == 2
        assert dash["rejected_count"] == 1
        orders = tc.get("/api/v1/orders").json()
        assert len(orders) == 2
        assert all(o["erp_po_number"].startswith("ERP-PO-") for o in orders)
