"""Pydantic v2 domain models for QuoteFlow AI."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return ISO-8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


RetrievalMode = Literal["bm25", "vector", "hybrid"]
RiskLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
ApprovalStatus = Literal["PENDING_APPROVAL", "APPROVED", "REJECTED"]


class QuoteLineItem(BaseModel):
    """Single extracted line item from a supplier quote document."""

    line_no: int = Field(ge=1)
    raw_name: str
    raw_spec: str = ""
    quantity: float = Field(gt=0)
    unit: str = "件"
    unit_price: float = Field(ge=0)
    currency: str = "CNY"
    lead_time_days: int = Field(default=7, ge=0)
    source_anchor: str = ""
    self_healed_notes: list[str] = Field(default_factory=list)


class ExtractedQuote(BaseModel):
    """Structured supplier quotation header and lines."""

    supplier_name: str
    quote_no: str
    payment_terms: str = "Net-30"
    currency: str = "CNY"
    warranty_months: int = Field(default=12, ge=0)
    source_filename: str = ""
    items: list[QuoteLineItem] = Field(default_factory=list)
    parse_warnings: list[str] = Field(default_factory=list)


class SkuCatalogItem(BaseModel):
    """Standard catalog SKU with historical benchmark pricing."""

    sku_id: str
    name: str
    category: str
    spec: str
    unit: str
    benchmark_price: float = Field(gt=0)
    tolerance_pct: float = Field(default=8.0, ge=0.0, le=100.0)
    min_order_qty: int = Field(default=1, ge=1)
    max_lead_time_days: int = Field(default=14, ge=1)
    aliases: list[str] = Field(default_factory=list)


class ComplianceRule(BaseModel):
    """Procurement compliance policy rule."""

    rule_id: str
    title: str
    category: str
    severity: RiskLevel
    description: str
    threshold_value: str = ""
    keywords: list[str] = Field(default_factory=list)


class RetrievalHit(BaseModel):
    """Single retrieval candidate with explicit score decomposition."""

    item_id: str
    title: str
    content: str
    bm25_score: float = 0.0
    vector_score: float = 0.0
    rrf_score: float = 0.0
    matched_terms: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    """Result returned by HybridRetriever with empty-recall guard."""

    query: str
    mode: RetrievalMode
    empty_recall: bool = False
    max_relevance: float = 0.0
    hits: list[RetrievalHit] = Field(default_factory=list)


class MatchedQuoteLine(BaseModel):
    """Quote line enriched with matched catalog SKU and price variance."""

    line_no: int
    raw_name: str
    raw_spec: str
    quantity: float
    unit: str
    quoted_unit_price: float
    matched_sku_id: str | None = None
    matched_sku_name: str | None = None
    benchmark_price: float | None = None
    variance_pct: float | None = None
    match_confidence: float = 0.0
    empty_recall: bool = False
    risk_level: RiskLevel = "LOW"
    source_anchor: str = ""
    findings: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)


class ComplianceViolation(BaseModel):
    """Audited compliance breach grounded in retrieved policies."""

    rule_id: str
    title: str
    severity: RiskLevel
    detail: str
    line_no: int | None = None
    verified_citation: bool = True


class AuditReport(BaseModel):
    """Synthesized quote audit result with verified citations."""

    overall_risk: RiskLevel
    recommended_action: Literal["APPROVE_RECOMMENDED", "CONDITIONAL_REVIEW", "BLOCK_OR_RENEGOTIATE"]
    total_quoted_amount: float
    total_benchmark_amount: float
    total_savings_potential: float
    summary: str
    matched_lines: list[MatchedQuoteLine] = Field(default_factory=list)
    violations: list[ComplianceViolation] = Field(default_factory=list)
    verified_citations: list[str] = Field(default_factory=list)
    stripped_invalid_citations: list[str] = Field(default_factory=list)
    empty_recall_items: list[int] = Field(default_factory=list)


class ApprovalProposal(BaseModel):
    """Two-phase HITL ERP purchase-order proposal locked by SHA-256."""

    proposal_id: str
    run_id: str
    idempotency_key: str
    payload_hash: str
    status: ApprovalStatus = "PENDING_APPROVAL"
    supplier_name: str
    quote_no: str
    total_amount: float
    risk_level: RiskLevel
    erp_payload: dict[str, Any]
    erp_po_number: str | None = None
    reviewer_note: str = ""
    created_at: str = Field(default_factory=utc_now_iso)
    decided_at: str | None = None


class ApprovalDecisionRequest(BaseModel):
    """HITL decision payload requiring exact SHA-256 hash match."""

    decision: Literal["approve", "reject"]
    expected_payload_hash: str = Field(min_length=16, max_length=128)
    reviewer: str = Field(default="procurement-lead", min_length=1, max_length=64)
    note: str = Field(default="", max_length=500)


class ApprovalDecisionResponse(BaseModel):
    """Result of HITL approval execution with idempotent replay flag."""

    proposal: ApprovalProposal
    idempotent_replay: bool = False
    message: str


class ErpPurchaseOrder(BaseModel):
    """Committed ERP purchase order generated after HITL approval."""

    erp_po_number: str
    proposal_id: str
    idempotency_key: str
    payload_hash: str
    supplier_name: str
    quote_no: str = ""
    total_amount: float
    approved_by: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class TraceSpan(BaseModel):
    """Structured execution span for observability waterfall."""

    span_id: str
    run_id: str
    node_name: str
    status: Literal["running", "ok", "error", "skipped"]
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_cny: float = 0.0
    detail: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)


class AgentRunCreateRequest(BaseModel):
    """JSON body to start a run from a built-in demo or raw text."""

    demo_id: str | None = None
    raw_text: str | None = None
    filename: str = "inline_quote.md"
    retrieval_mode: RetrievalMode = "hybrid"
    compress_context: bool = True


class AgentRunRecord(BaseModel):
    """Persisted quote audit run."""

    run_id: str
    status: Literal["queued", "running", "awaiting_approval", "completed", "failed"]
    source_name: str
    retrieval_mode: RetrievalMode = "hybrid"
    compress_context: bool = True
    tokens_raw_estimate: int = 0
    tokens_compressed_actual: int = 0
    tokens_saved_pct: float = 0.0
    total_latency_ms: float = 0.0
    extracted_quote: ExtractedQuote | None = None
    audit_report: AuditReport | None = None
    proposal_id: str | None = None
    error_message: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class McpToolDescriptor(BaseModel):
    """MCP tool metadata + JSON Schema."""

    name: str
    description: str
    read_only: bool = True
    input_schema: dict[str, Any]


class McpCallRequest(BaseModel):
    """MCP tool invocation request."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class McpCallResponse(BaseModel):
    """MCP tool invocation response."""

    ok: bool
    tool_name: str
    self_healed: list[str] = Field(default_factory=list)
    result: dict[str, Any] | None = None
    error: str | None = None


class SearchPlaygroundRequest(BaseModel):
    """Interactive Hybrid RAG comparison query."""

    query: str = Field(min_length=1, max_length=300)
    target: Literal["sku", "policy"] = "sku"
    top_k: int = Field(default=5, ge=1, le=15)


class EvalCaseResult(BaseModel):
    """Per-case evaluation outcome."""

    case_id: str
    category: str
    query: str
    expected_sku_id: str | None = None
    predicted_sku_id: str | None = None
    sku_hit: bool
    top5_hit: bool
    reciprocal_rank: float
    expected_violations: list[str] = Field(default_factory=list)
    predicted_violations: list[str] = Field(default_factory=list)
    policy_f1: float
    citation_valid: bool
    empty_recall_correct: bool
    latency_ms: float
    input_tokens: int


class EvalModeSummary(BaseModel):
    """Aggregated ablation metrics for one retrieval/compression configuration."""

    mode_label: str
    retrieval_mode: RetrievalMode
    compress_context: bool
    total_cases: int
    sku_accuracy: float
    recall_at_5: float
    mrr: float
    policy_f1: float
    citation_validity_rate: float
    empty_recall_guard_rate: float
    p95_latency_ms: float
    avg_input_tokens: float
    token_reduction_pct: float = 0.0


class EvalReport(BaseModel):
    """Complete ablation benchmark report across BM25, Vector, and Hybrid RRF."""

    eval_id: str
    generated_at: str = Field(default_factory=utc_now_iso)
    dataset_size: int
    modes: list[EvalModeSummary] = Field(default_factory=list)
    hybrid_case_details: list[EvalCaseResult] = Field(default_factory=list)
