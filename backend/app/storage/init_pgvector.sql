-- QuoteFlow AI Production Schema: PostgreSQL 16 + pgvector
-- Enables hybrid BM25 (tsvector GIN) + Dense Vector (HNSW cosine) retrieval
-- and strict two-phase HITL ERP purchase-order idempotency.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS sku_catalog (
    sku_id          TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    category        TEXT NOT NULL,
    spec            TEXT NOT NULL,
    unit            TEXT NOT NULL,
    benchmark_price NUMERIC(12, 2) NOT NULL,
    tolerance_pct   NUMERIC(5, 2) NOT NULL DEFAULT 8.0,
    min_order_qty   INTEGER NOT NULL DEFAULT 1,
    max_lead_days   INTEGER NOT NULL DEFAULT 14,
    aliases_json    JSONB NOT NULL DEFAULT '[]'::jsonb,
    search_text     TEXT NOT NULL,
    search_tsv      TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', search_text)) STORED,
    embedding       VECTOR(256) NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sku_catalog_tsv
    ON sku_catalog USING GIN (search_tsv);

CREATE INDEX IF NOT EXISTS idx_sku_catalog_embedding_hnsw
    ON sku_catalog USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS compliance_rules (
    rule_id         TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    category        TEXT NOT NULL,
    severity        TEXT NOT NULL,
    description     TEXT NOT NULL,
    threshold_value TEXT NOT NULL DEFAULT '',
    keywords_json   JSONB NOT NULL DEFAULT '[]'::jsonb,
    search_text     TEXT NOT NULL,
    search_tsv      TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', search_text)) STORED,
    embedding       VECTOR(256) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rules_tsv
    ON compliance_rules USING GIN (search_tsv);

CREATE INDEX IF NOT EXISTS idx_rules_embedding_hnsw
    ON compliance_rules USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS agent_runs (
    run_id                    TEXT PRIMARY KEY,
    status                    TEXT NOT NULL,
    source_name               TEXT NOT NULL,
    retrieval_mode            TEXT NOT NULL DEFAULT 'hybrid',
    compress_context          BOOLEAN NOT NULL DEFAULT TRUE,
    tokens_raw_estimate       INTEGER NOT NULL DEFAULT 0,
    tokens_compressed_actual  INTEGER NOT NULL DEFAULT 0,
    tokens_saved_pct          NUMERIC(6, 2) NOT NULL DEFAULT 0.0,
    total_latency_ms          NUMERIC(10, 2) NOT NULL DEFAULT 0.0,
    extracted_quote_json      JSONB,
    audit_report_json         JSONB,
    proposal_id               TEXT,
    error_message             TEXT,
    created_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS approval_proposals (
    proposal_id      TEXT PRIMARY KEY,
    run_id           TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE CASCADE,
    idempotency_key  TEXT NOT NULL UNIQUE,
    payload_hash     TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'PENDING_APPROVAL',
    supplier_name    TEXT NOT NULL,
    quote_no         TEXT NOT NULL,
    total_amount     NUMERIC(14, 2) NOT NULL,
    risk_level       TEXT NOT NULL,
    erp_payload_json JSONB NOT NULL,
    erp_po_number    TEXT,
    reviewer_note    TEXT NOT NULL DEFAULT '',
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at       TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS erp_purchase_orders (
    erp_po_number    TEXT PRIMARY KEY,
    proposal_id      TEXT NOT NULL UNIQUE REFERENCES approval_proposals(proposal_id),
    idempotency_key  TEXT NOT NULL UNIQUE,
    payload_hash     TEXT NOT NULL,
    supplier_name    TEXT NOT NULL,
    total_amount     NUMERIC(14, 2) NOT NULL,
    approved_by      TEXT NOT NULL,
    payload_json     JSONB NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS trace_spans (
    span_id          TEXT PRIMARY KEY,
    run_id           TEXT NOT NULL REFERENCES agent_runs(run_id) ON DELETE CASCADE,
    node_name        TEXT NOT NULL,
    status           TEXT NOT NULL,
    latency_ms       NUMERIC(10, 2) NOT NULL DEFAULT 0.0,
    input_tokens     INTEGER NOT NULL DEFAULT 0,
    output_tokens    INTEGER NOT NULL DEFAULT 0,
    cost_cny         NUMERIC(10, 5) NOT NULL DEFAULT 0.0,
    detail_json      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_trace_spans_run_id
    ON trace_spans (run_id, created_at);

CREATE TABLE IF NOT EXISTS eval_runs (
    eval_id          TEXT PRIMARY KEY,
    dataset_size     INTEGER NOT NULL,
    report_json      JSONB NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
