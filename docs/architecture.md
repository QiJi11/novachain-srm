# NovaChain SRM Architecture

## 1. LangGraph StateGraph Pipeline

```mermaid
stateDiagram-v2
    [*] --> extract_quote
    extract_quote --> match_and_retrieve : ParsedQuote + SelfHealedNotes
    match_and_retrieve --> audit_and_score : Hybrid RRF Top-K + EmptyRecall Guard
    audit_and_score --> verify_citations : Grounded Summary + Violations
    verify_citations --> prepare_hitl_approval : Verified [POL-xx]/[STD-SKU-xxxx]
    prepare_hitl_approval --> [*] : PENDING_APPROVAL (SHA-256 Locked)
```

## 2. Two-Phase HITL Writeback & Concurrency Idempotency

```mermaid
sequenceDiagram
    participant U as 采购经理 (多端并发)
    participant API as FastAPI + BoundedQueue
    participant MCP as propose_erp_po_writeback
    participant DB as ERP Purchase Orders

    MCP->>API: 生成 PENDING_APPROVAL + SHA-256 payload_hash
    API-->>U: SSE approval_required + 展示载荷哈希与偏差
    U->>API: POST /approvals/{id}/decision (expected_payload_hash)
    alt 哈希不匹配
        API-->>U: HTTP 409 Conflict (拒绝写库)
    else 20 并发首个抢占请求
        API->>DB: INSERT UNIQUE(idempotency_key) -> ERP-PO-XXXXXX
        API-->>U: idempotent_replay=false
    else 其余 19 路并发/重复点击
        API-->>U: idempotent_replay=true (返回同一单号，零重复插入)
    end
```

## 3. Storage, Queue & Retrieval Parity

- **Bounded Async Queue**: `backend/app/agent/task_queue.py` (`BoundedQuoteTaskQueue`) bounds concurrent LangGraph executions (`max_concurrency=8, max_pending=64`) and exposes live telemetry via `GET /api/v1/health` (`queue_metrics`).
- **Local Development (`STORAGE_BACKEND=sqlite`)**: Uses SQLite WAL mode (`backend/app/storage/sqlite_store.py`) paired with in-process BM25 + 256-dim deterministic vector RRF fusion (`backend/app/retrieval/hybrid_retriever.py`) and in-memory TTL cache / sliding-window rate limiter (`backend/app/storage/redis_cache.py`).
- **Production (`STORAGE_BACKEND=postgres`)**: Uses PostgreSQL 16 + `pgvector` (`backend/app/storage/init_pgvector.sql` + `postgres_store.py`) with `HNSW (vector_cosine_ops)` and `GIN (tsvector)`, paired with Redis 7.
