"""Tests for Redis/memory cache rate limiter and PostgreSQL+pgvector DDL schema."""

from __future__ import annotations

from pathlib import Path
import asyncio

import pytest

from app.agent.task_queue import BoundedQuoteTaskQueue, QueueBackpressureError
from app.storage.redis_cache import CacheAndRateLimiter


def test_cache_ttl_and_sliding_window_rate_limiter() -> None:
    cache = CacheAndRateLimiter(redis_url="", default_ttl_sec=60)
    assert cache.backend_type == "memory_fallback"

    cache.set_json("k1", {"hello": "world"}, ttl_sec=30)
    assert cache.get_json("k1") == {"hello": "world"}

    assert cache.allow_request("client-a", limit=2, window_sec=60)[0] is True
    assert cache.allow_request("client-a", limit=2, window_sec=60)[0] is True
    allowed, remaining = cache.allow_request("client-a", limit=2, window_sec=60)
    assert allowed is False
    assert remaining == 0


def test_pgvector_ddl_contains_required_indexes_and_constraints() -> None:
    ddl_path = Path(__file__).resolve().parents[1] / "app" / "storage" / "init_pgvector.sql"
    sql = ddl_path.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector;" in sql
    assert "USING hnsw (embedding vector_cosine_ops)" in sql
    assert "USING GIN (search_tsv)" in sql
    assert "idempotency_key  TEXT NOT NULL UNIQUE" in sql
    assert "VECTOR(256)" in sql


def test_bounded_task_queue_concurrency_and_telemetry() -> None:
    async def _run() -> None:
        q = BoundedQuoteTaskQueue(max_concurrency=2, max_pending=4)
        peak = 0
        running = 0

        async def work(val: int) -> int:
            nonlocal peak, running
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(0.02)
            running -= 1
            return val * 2

        results = await asyncio.gather(*(q.submit(work, i) for i in range(4)))
        assert results == [0, 2, 4, 6]
        assert peak <= 2
        m = q.metrics()
        assert m["completed_tasks"] == 4
        assert m["active_tasks"] == 0

        # Saturation check
        q2 = BoundedQuoteTaskQueue(max_concurrency=1, max_pending=1)
        assert q2.try_reserve_slot() is True
        assert q2.try_reserve_slot() is False
        assert q2.metrics()["rejected_backpressure"] == 1

    asyncio.run(_run())
