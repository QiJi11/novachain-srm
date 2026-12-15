export type RetrievalMode = "hybrid" | "bm25" | "vector";
export type RiskLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface HealthInfo {
  status: string;
  app: string;
  version: string;
  storage_backend: string;
  cache_backend: string;
  llm_mode: string;
  sku_count: number;
  policy_count: number;
  erp_po_count: number;
}

export interface DemoItem {
  demo_id: string;
  title: string;
  subtitle: string;
  filename: string;
  raw_text: string;
}

export interface QuoteLineItem {
  line_no: number;
  raw_name: string;
  raw_spec: string;
  quantity: number;
  unit: string;
  unit_price: number;
  currency: string;
  lead_time_days: number;
  source_anchor: string;
  self_healed_notes: string[];
}

export interface ExtractedQuote {
  supplier_name: string;
  quote_no: string;
  payment_terms: string;
  currency: string;
  warranty_months: number;
  source_filename: string;
  items: QuoteLineItem[];
  parse_warnings: string[];
}

export interface MatchedQuoteLine {
  line_no: number;
  raw_name: string;
  raw_spec: string;
  quantity: number;
  unit: string;
  quoted_unit_price: number;
  matched_sku_id: string | null;
  matched_sku_name: string | null;
  benchmark_price: number | null;
  variance_pct: number | null;
  match_confidence: number;
  empty_recall: boolean;
  risk_level: RiskLevel;
  source_anchor: string;
  findings: string[];
  citations: string[];
}

export interface ComplianceViolation {
  rule_id: string;
  title: string;
  severity: RiskLevel;
  detail: string;
  line_no: number | null;
  verified_citation: boolean;
}

export interface AuditReport {
  overall_risk: RiskLevel;
  recommended_action: string;
  total_quoted_amount: number;
  total_benchmark_amount: number;
  total_savings_potential: number;
  summary: string;
  matched_lines: MatchedQuoteLine[];
  violations: ComplianceViolation[];
  verified_citations: string[];
  stripped_invalid_citations: string[];
  empty_recall_items: number[];
}

export interface ApprovalProposal {
  proposal_id: string;
  run_id: string;
  idempotency_key: string;
  payload_hash: string;
  status: "PENDING_APPROVAL" | "APPROVED" | "REJECTED";
  supplier_name: string;
  quote_no: string;
  total_amount: number;
  risk_level: RiskLevel;
  erp_payload: Record<string, unknown>;
  erp_po_number: string | null;
  reviewer_note: string;
  created_at: string;
  decided_at: string | null;
}

export interface ApprovalDecisionResponse {
  proposal: ApprovalProposal;
  idempotent_replay: boolean;
  message: string;
}

export interface ErpPurchaseOrder {
  erp_po_number: string;
  proposal_id: string;
  idempotency_key: string;
  payload_hash: string;
  supplier_name: string;
  quote_no: string;
  total_amount: number;
  approved_by: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface DashboardStats {
  pending_review_count: number;
  high_risk_pending_count: number;
  approved_po_count: number;
  rejected_count: number;
  total_po_amount: number;
  potential_savings_total: number;
  sku_count: number;
  policy_count: number;
}

export interface AgentRunRecord {
  run_id: string;
  status: "queued" | "running" | "awaiting_approval" | "completed" | "failed";
  source_name: string;
  retrieval_mode: RetrievalMode;
  compress_context: boolean;
  tokens_raw_estimate: number;
  tokens_compressed_actual: number;
  tokens_saved_pct: number;
  total_latency_ms: number;
  extracted_quote: ExtractedQuote | null;
  audit_report: AuditReport | null;
  proposal_id: string | null;
  error_message: string | null;
  created_at: string;
}

export interface TraceSpan {
  span_id: string;
  run_id: string;
  node_name: string;
  status: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  cost_cny: number;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface SkuCatalogItem {
  sku_id: string;
  name: string;
  category: string;
  spec: string;
  unit: string;
  benchmark_price: number;
  tolerance_pct: number;
  min_order_qty: number;
  max_lead_time_days: number;
  aliases: string[];
}

export interface ComplianceRule {
  rule_id: string;
  title: string;
  category: string;
  severity: RiskLevel;
  description: string;
  threshold_value: string;
  keywords: string[];
}

export interface RetrievalHit {
  item_id: string;
  title: string;
  content: string;
  bm25_score: number;
  vector_score: number;
  rrf_score: number;
  matched_terms: string[];
}

export interface RetrievalResult {
  query: string;
  mode: RetrievalMode;
  empty_recall: boolean;
  max_relevance: number;
  hits: RetrievalHit[];
}

export interface PlaygroundResponse {
  query: string;
  target: "sku" | "policy";
  cache_hit: boolean;
  bm25: RetrievalResult;
  vector: RetrievalResult;
  hybrid: RetrievalResult;
}

export interface McpToolDescriptor {
  name: string;
  description: string;
  read_only: boolean;
  input_schema: Record<string, unknown>;
}

export interface McpCallResponse {
  ok: boolean;
  tool_name: string;
  self_healed: string[];
  result: Record<string, unknown> | null;
  error: string | null;
}

export interface EvalModeSummary {
  mode_label: string;
  retrieval_mode: RetrievalMode;
  compress_context: boolean;
  total_cases: number;
  sku_accuracy: number;
  recall_at_5: number;
  mrr: number;
  policy_f1: number;
  citation_validity_rate: number;
  empty_recall_guard_rate: number;
  p95_latency_ms: number;
  avg_input_tokens: number;
  token_reduction_pct: number;
}

export interface EvalCaseResult {
  case_id: string;
  category: string;
  query: string;
  expected_sku_id: string | null;
  predicted_sku_id: string | null;
  sku_hit: boolean;
  policy_f1: number;
  citation_valid: boolean;
  empty_recall_correct: boolean;
  latency_ms: number;
  input_tokens: number;
}

export interface EvalReport {
  eval_id: string;
  generated_at: string;
  dataset_size: number;
  modes: EvalModeSummary[];
  hybrid_case_details: EvalCaseResult[];
}
