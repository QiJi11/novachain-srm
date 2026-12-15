"""Concurrency throughput and 20-way parallel HITL approval idempotency race benchmark."""

from __future__ import annotations

import argparse
import asyncio
import gc
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.main import _seed_initial_enterprise_records, create_app  # noqa: E402


async def run_load_benchmark() -> dict:
    with tempfile.TemporaryDirectory(prefix="novachain_bench_", ignore_cleanup_errors=True) as tmp_dir:
        settings = Settings(
            storage_backend="sqlite",
            sqlite_path=str(Path(tmp_dir) / "bench.db"),
            redis_url="",
            llm_mode="sandbox",
            rate_limit_per_min=1000,
            seed_demo_records=True,
        )
        app = create_app(settings)
        # Ensure startup seed runs explicitly under ASGI transport
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://bench.local") as client:
                # 1. Concurrency throughput test: 120 requests with 24-way concurrency
                sem = asyncio.Semaphore(24)
                latencies_ms: list[float] = []
                cache_hits = 0
                ok_count = 0

                async def hit_endpoint(idx: int) -> None:
                    nonlocal cache_hits, ok_count
                    async with sem:
                        t0 = time.perf_counter()
                        if idx % 2 == 0:
                            r = await client.post(
                                "/api/v1/search/playground",
                                json={"query": f"48V 离心风机 #{idx % 6}", "target": "sku", "top_k": 3},
                            )
                            if r.status_code == 200 and r.json().get("cache_hit"):
                                cache_hits += 1
                        else:
                            r = await client.get("/api/v1/dashboard")
                        elapsed = (time.perf_counter() - t0) * 1000.0
                        if r.status_code == 200:
                            ok_count += 1
                        latencies_ms.append(elapsed)

                t_start = time.perf_counter()
                await asyncio.gather(*(hit_endpoint(i) for i in range(120)))
                total_sec = time.perf_counter() - t_start

                sorted_lat = sorted(latencies_ms)
                n = len(sorted_lat)
                p50 = sorted_lat[min(n - 1, math.floor(0.50 * n))]
                p95 = sorted_lat[min(n - 1, math.ceil(0.95 * n) - 1)]
                p99 = sorted_lat[min(n - 1, math.ceil(0.99 * n) - 1)]
                rps = round(n / max(1e-6, total_sec), 1)

                # 2. 20-way parallel HITL approval race test (must produce exact 1 PO row)
                before_orders = len((await client.get("/api/v1/orders")).json())
                proposals = (await client.get("/api/v1/approvals")).json()
                pending = next(p for p in proposals if p["status"] == "PENDING_APPROVAL")

                async def race_approve(worker_id: int) -> tuple[int, bool, str]:
                    resp = await client.post(
                        f"/api/v1/approvals/{pending['proposal_id']}/decision",
                        json={
                            "decision": "approve",
                            "expected_payload_hash": pending["payload_hash"],
                            "reviewer": f"concurrent-mgr-{worker_id}",
                            "note": "并发抢单幂等压测",
                        },
                    )
                    body = resp.json()
                    return (
                        resp.status_code,
                        bool(body.get("idempotent_replay", False)),
                        str((body.get("proposal") or {}).get("erp_po_number") or ""),
                    )

                race_results = await asyncio.gather(*(race_approve(i) for i in range(20)))
                after_orders = len((await client.get("/api/v1/orders")).json())

                fresh_commits = sum(1 for sc, rep, _ in race_results if sc == 200 and not rep)
                replays = sum(1 for sc, rep, _ in race_results if sc == 200 and rep)
                errors = sum(1 for sc, _, _ in race_results if sc != 200)
                unique_pos = sorted({po for _, _, po in race_results if po})

                assert ok_count == 120, f"Expected 120 ok, got {ok_count}"
                assert fresh_commits == 1, f"Expected 1 fresh commit, got {fresh_commits}"
                assert replays == 19, f"Expected 19 replays, got {replays}"
                assert errors == 0, f"Expected 0 errors, got {errors}"
                assert after_orders - before_orders == 1, "Duplicate ERP PO row created!"
                assert len(unique_pos) == 1

                res = {
                    "throughput": {
                        "total_requests": n,
                        "concurrency": 24,
                        "success_requests": ok_count,
                        "elapsed_sec": round(total_sec, 3),
                        "rps": rps,
                        "p50_ms": round(p50, 2),
                        "p95_ms": round(p95, 2),
                        "p99_ms": round(p99, 2),
                        "cache_hits_on_search": cache_hits,
                    },
                    "hitl_race_20way": {
                        "concurrent_workers": 20,
                        "fresh_commits": fresh_commits,
                        "idempotent_replays": replays,
                        "errors": errors,
                        "erp_orders_before": before_orders,
                        "erp_orders_after": after_orders,
                        "unique_po_numbers": unique_pos,
                    },
                }
        del app
        gc.collect()
        return res


def main() -> None:
    parser = argparse.ArgumentParser(description="NovaChain SRM Load & Idempotency Race Benchmark")
    parser.add_argument("--output", type=str, default="", help="Optional path to save JSON report")
    args = parser.parse_args()

    result = asyncio.run(run_load_benchmark())
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    tp = result["throughput"]
    rc = result["hitl_race_20way"]
    print(
        f"LOAD_OK | 120 reqs @24c: RPS={tp['rps']}, P50={tp['p50_ms']}ms, P95={tp['p95_ms']}ms, "
        f"P99={tp['p99_ms']}ms, CacheHits={tp['cache_hits_on_search']}"
    )
    print(
        f"RACE_OK | 20-way HITL race: fresh={rc['fresh_commits']}, replay={rc['idempotent_replays']}, "
        f"errors={rc['errors']}, PO_delta={rc['erp_orders_after'] - rc['erp_orders_before']} ({rc['unique_po_numbers'][0]})"
    )


if __name__ == "__main__":
    main()
