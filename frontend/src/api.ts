import type {
  AgentRunRecord,
  ApprovalDecisionResponse,
  ApprovalProposal,
  ComplianceRule,
  DashboardStats,
  DemoItem,
  ErpPurchaseOrder,
  EvalReport,
  HealthInfo,
  McpCallResponse,
  McpToolDescriptor,
  PlaygroundResponse,
  RetrievalMode,
  SkuCatalogItem,
  TraceSpan,
} from "./types";

const BASE = "/api/v1";

async function reqJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    try {
      const body = await resp.json();
      msg = body.detail || body.error || msg;
    } catch {
      // ignore non-json error body
    }
    throw new Error(msg);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  health: () => reqJson<HealthInfo>(`${BASE}/health`),
  dashboard: () => reqJson<DashboardStats>(`${BASE}/dashboard`),
  demos: () => reqJson<DemoItem[]>(`${BASE}/demos`),
  listRuns: () => reqJson<AgentRunRecord[]>(`${BASE}/runs?limit=50`),
  listApprovals: () => reqJson<ApprovalProposal[]>(`${BASE}/approvals?limit=50`),
  listOrders: () => reqJson<ErpPurchaseOrder[]>(`${BASE}/orders?limit=50`),
  getRun: (runId: string) => reqJson<AgentRunRecord>(`${BASE}/runs/${runId}`),
  startDemoRun: (demo_id: string, retrieval_mode: RetrievalMode, compress_context: boolean) =>
    reqJson<AgentRunRecord>(`${BASE}/runs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ demo_id, retrieval_mode, compress_context }),
    }),
  uploadQuoteFile: (file: File, retrieval_mode: RetrievalMode, compress_context: boolean) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("retrieval_mode", retrieval_mode);
    fd.append("compress_context", String(compress_context));
    return reqJson<AgentRunRecord>(`${BASE}/runs/upload`, { method: "POST", body: fd });
  },
  getProposal: (proposalId: string) => reqJson<ApprovalProposal>(`${BASE}/approvals/${proposalId}`),
  decideProposal: (
    proposalId: string,
    decision: "approve" | "reject",
    expected_payload_hash: string,
    note: string
  ) =>
    reqJson<ApprovalDecisionResponse>(`${BASE}/approvals/${proposalId}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        decision,
        expected_payload_hash,
        reviewer: "procurement-lead",
        note,
      }),
    }),
  catalog: () => reqJson<SkuCatalogItem[]>(`${BASE}/catalog`),
  policies: () => reqJson<ComplianceRule[]>(`${BASE}/policies`),
  playground: (query: string, target: "sku" | "policy", top_k = 5) =>
    reqJson<PlaygroundResponse>(`${BASE}/search/playground`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, target, top_k }),
    }),
  mcpTools: () => reqJson<McpToolDescriptor[]>(`${BASE}/mcp/tools`),
  mcpCall: (tool_name: string, argumentsObj: Record<string, unknown>) =>
    reqJson<McpCallResponse>(`${BASE}/mcp/call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tool_name, arguments: argumentsObj }),
    }),
  traces: (runId?: string) =>
    reqJson<TraceSpan[]>(runId ? `${BASE}/traces?run_id=${encodeURIComponent(runId)}` : `${BASE}/traces`),
  latestEval: () => reqJson<EvalReport>(`${BASE}/eval/latest`),
  runEval: () => reqJson<EvalReport>(`${BASE}/eval/run`, { method: "POST" }),
};
