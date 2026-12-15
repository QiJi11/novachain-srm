import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  FilePlus2,
  RefreshCw,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { api } from "../api";
import type {
  AgentRunRecord,
  ApprovalDecisionResponse,
  ApprovalProposal,
  DemoItem,
  RetrievalMode,
  RiskLevel,
  TraceSpan,
} from "../types";

interface Props {
  runs: AgentRunRecord[];
  proposals: ApprovalProposal[];
  selectedRunId: string | null;
  openImportSignal: number;
  onSelectRun: (runId: string | null) => void;
  onRefreshAll: () => Promise<void>;
}

function formatDate(iso: string): string {
  if (!iso) return "—";
  return iso.replace("T", " ").slice(0, 16);
}

function statusTag(status: ApprovalProposal["status"] | undefined) {
  if (status === "APPROVED") {
    return (
      <span className="tag ok">
        <span className="dot" /> 已转 PO
      </span>
    );
  }
  if (status === "REJECTED") {
    return (
      <span className="tag danger">
        <span className="dot" /> 已驳回
      </span>
    );
  }
  return (
    <span className="tag warn">
      <span className="dot" /> 待复核
    </span>
  );
}

function riskTag(risk: RiskLevel | string) {
  if (risk === "CRITICAL" || risk === "HIGH") {
    return <span className="tag danger">{risk === "CRITICAL" ? "严重拦截" : "高风险"}</span>;
  }
  if (risk === "MEDIUM") {
    return <span className="tag warn">关注</span>;
  }
  return <span className="tag ok">正常</span>;
}

export function QuotesModule({
  runs,
  proposals,
  selectedRunId,
  openImportSignal,
  onSelectRun,
  onRefreshAll,
}: Props) {
  const [statusFilter, setStatusFilter] = useState<"ALL" | "PENDING_APPROVAL" | "APPROVED" | "REJECTED">("ALL");
  const [keyword, setKeyword] = useState("");

  const [detailRun, setDetailRun] = useState<AgentRunRecord | null>(null);
  const [detailProposal, setDetailProposal] = useState<ApprovalProposal | null>(null);
  const [spans, setSpans] = useState<TraceSpan[]>([]);
  const [showAuditTrace, setShowAuditTrace] = useState(false);
  const [decisionRes, setDecisionRes] = useState<ApprovalDecisionResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  const [demos, setDemos] = useState<DemoItem[]>([]);
  const [retrievalMode, setRetrievalMode] = useState<RetrievalMode>("hybrid");
  const [compressContext, setCompressContext] = useState(true);
  const [importing, setImporting] = useState(false);
  const [reviewNote, setReviewNote] = useState("核对基准价与付款条款后准予转采购单");
  const [pendingAction, setPendingAction] = useState<"approve" | "reject">("approve");

  const importDialogRef = useRef<HTMLDialogElement | null>(null);
  const decideDialogRef = useRef<HTMLDialogElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const esRef = useRef<EventSource | null>(null);

  const proposalByRun = new Map<string, ApprovalProposal>();
  for (const p of proposals) {
    proposalByRun.set(p.run_id, p);
  }

  useEffect(() => {
    void api.demos().then(setDemos).catch(() => {});
    return () => {
      esRef.current?.close();
    };
  }, []);

  useEffect(() => {
    if (openImportSignal > 0) {
      importDialogRef.current?.showModal();
    }
  }, [openImportSignal]);

  useEffect(() => {
    if (selectedRunId) {
      void loadDetail(selectedRunId);
    } else {
      setDetailRun(null);
      setDetailProposal(null);
      setSpans([]);
      setDecisionRes(null);
    }
  }, [selectedRunId]);

  async function loadDetail(runId: string) {
    setErrorMsg("");
    setDecisionRes(null);
    const [r, sp] = await Promise.all([api.getRun(runId), api.traces(runId)]);
    setDetailRun(r);
    setSpans(sp);
    if (r.proposal_id) {
      const p = await api.getProposal(r.proposal_id);
      setDetailProposal(p);
    } else {
      setDetailProposal(null);
    }
  }

  function attachStream(runId: string) {
    esRef.current?.close();
    setSpans([]);
    setDecisionRes(null);
    const es = new EventSource(`/api/v1/runs/${runId}/stream`);
    esRef.current = es;

    es.addEventListener("span", (ev) => {
      const sp = JSON.parse((ev as MessageEvent).data) as TraceSpan;
      setSpans((prev) => (prev.some((x) => x.span_id === sp.span_id) ? prev : [...prev, sp]));
    });
    es.addEventListener("approval_required", (ev) => {
      const prop = JSON.parse((ev as MessageEvent).data) as ApprovalProposal;
      setDetailProposal(prop);
    });
    es.addEventListener("done", async () => {
      es.close();
      await onRefreshAll();
      await loadDetail(runId);
      setImporting(false);
    });
    es.addEventListener("error", () => {
      es.close();
      void loadDetail(runId).finally(() => setImporting(false));
    });
  }

  async function handleImportDemo(demoId: string) {
    try {
      setImporting(true);
      setErrorMsg("");
      importDialogRef.current?.close();
      const created = await api.startDemoRun(demoId, retrievalMode, compressContext);
      onSelectRun(created.run_id);
      attachStream(created.run_id);
    } catch (e) {
      setImporting(false);
      setErrorMsg(e instanceof Error ? e.message : "导入失败");
    }
  }

  async function handleFileUpload(file: File | undefined) {
    if (!file) return;
    try {
      setImporting(true);
      setErrorMsg("");
      importDialogRef.current?.close();
      const created = await api.uploadQuoteFile(file, retrievalMode, compressContext);
      onSelectRun(created.run_id);
      attachStream(created.run_id);
    } catch (e) {
      setImporting(false);
      setErrorMsg(e instanceof Error ? e.message : "上传失败");
    }
  }

  async function submitDecision(action: "approve" | "reject", overrideHash?: string) {
    if (!detailProposal) return;
    try {
      setErrorMsg("");
      const res = await api.decideProposal(
        detailProposal.proposal_id,
        action,
        overrideHash ?? detailProposal.payload_hash,
        reviewNote
      );
      setDetailProposal(res.proposal);
      setDecisionRes(res);
      decideDialogRef.current?.close();
      await onRefreshAll();
    } catch (e) {
      decideDialogRef.current?.close();
      setErrorMsg(e instanceof Error ? e.message : "审批处理失败");
    }
  }

  function exportCsv() {
    if (!detailRun?.audit_report) return;
    const rows = [
      ["行号", "报价物料", "规格型号", "匹配SKU", "数量", "单位", "报价单价", "基准价", "偏差(%)", "风险", "核价说明"],
      ...detailRun.audit_report.matched_lines.map((l) => [
        String(l.line_no),
        l.raw_name,
        l.raw_spec,
        l.matched_sku_id ?? "未入库(空召回)",
        String(l.quantity),
        l.unit,
        String(l.quoted_unit_price),
        l.benchmark_price ? String(l.benchmark_price) : "",
        l.variance_pct !== null ? String(l.variance_pct) : "",
        l.risk_level,
        l.findings.join("; "),
      ]),
    ];
    const csv = "\uFEFF" + rows.map((r) => r.map((c) => `"${c.replace(/"/g, '""')}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${detailRun.extracted_quote?.quote_no ?? detailRun.run_id}_核价单.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  // DETAIL VIEW
  if (selectedRunId && detailRun) {
    const q = detailRun.extracted_quote;
    const rep = detailRun.audit_report;
    const pStatus = detailProposal?.status ?? "PENDING_APPROVAL";

    return (
      <div>
        <div className="erp-panel">
          <div className="erp-panel-header" style={{ marginBottom: 14 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <button type="button" className="btn" onClick={() => onSelectRun(null)}>
                <ArrowLeft size={14} /> 返回列表
              </button>
              <strong style={{ fontSize: 16 }}>
                报价核价单：{q?.quote_no ?? detailRun.run_id}
              </strong>
              {statusTag(detailProposal?.status)}
              {rep && riskTag(rep.overall_risk)}
              {detailProposal?.erp_po_number && (
                <span className="tag info mono">ERP订单: {detailProposal.erp_po_number}</span>
              )}
            </div>

            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              <button type="button" className="btn" onClick={exportCsv}>
                <Download size={14} /> 导出核价明细
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => setShowAuditTrace((v) => !v)}
              >
                {showAuditTrace ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                执行轨迹与防重校验
              </button>
              {pStatus === "PENDING_APPROVAL" && (
                <>
                  <button
                    type="button"
                    className="btn btn-danger"
                    onClick={() => {
                      setPendingAction("reject");
                      decideDialogRef.current?.showModal();
                    }}
                  >
                    退回供应商
                  </button>
                  <button
                    type="button"
                    className="btn btn-ok"
                    onClick={() => {
                      setPendingAction("approve");
                      decideDialogRef.current?.showModal();
                    }}
                  >
                    <ShieldCheck size={14} /> 批准转采购单 (PO)
                  </button>
                </>
              )}
            </div>
          </div>

          {errorMsg && (
            <div
              style={{
                padding: "8px 12px",
                marginBottom: 12,
                border: "1px solid #ffa39e",
                background: "var(--danger-soft)",
                color: "var(--danger)",
                borderRadius: 4,
              }}
            >
              <strong>拦截提示：</strong> {errorMsg}
            </div>
          )}

          {decisionRes && (
            <div
              style={{
                padding: "8px 12px",
                marginBottom: 12,
                border: "1px solid #bbf7d0",
                background: decisionRes.idempotent_replay ? "var(--primary-soft)" : "var(--ok-soft)",
                borderRadius: 4,
              }}
            >
              <CheckCircle2 size={14} style={{ verticalAlign: "middle", marginRight: 6 }} />
              {decisionRes.message}
              {decisionRes.idempotent_replay && (
                <strong style={{ marginLeft: 8 }}>（幂等重放命中：零重复建单）</strong>
              )}
            </div>
          )}

          {/* OA 4-Step Workflow */}
          <div className="oa-steps">
            <div className="oa-step done">① 报价单导入与解析</div>
            <div className="oa-step done">② 历史基准价与制度初核</div>
            <div
              className={`oa-step ${
                pStatus === "APPROVED"
                  ? "done"
                  : pStatus === "REJECTED"
                  ? "rejected"
                  : "active"
              }`}
            >
              ③ 采购经理人工复核 {pStatus === "PENDING_APPROVAL" ? "(当前节点)" : ""}
            </div>
            <div className={`oa-step ${pStatus === "APPROVED" ? "done" : ""}`}>
              ④ 下发 ERP 采购单 {detailProposal?.erp_po_number ? `(${detailProposal.erp_po_number})` : ""}
            </div>
          </div>

          {/* 4-column ERP Description Grid */}
          <div className="erp-desc-grid">
            <div className="erp-desc-cell">
              <div className="erp-desc-label">供应商名称</div>
              <div className="erp-desc-val">{q?.supplier_name ?? "—"}</div>
            </div>
            <div className="erp-desc-cell">
              <div className="erp-desc-label">报价单号 / 来源文件</div>
              <div className="erp-desc-val mono">{q?.quote_no ?? detailRun.source_name}</div>
            </div>
            <div className="erp-desc-cell">
              <div className="erp-desc-label">付款条款 / 币种</div>
              <div className="erp-desc-val">
                {q?.payment_terms ?? "—"} · {q?.currency ?? "CNY"}
              </div>
            </div>
            <div className="erp-desc-cell">
              <div className="erp-desc-label">质保期</div>
              <div className="erp-desc-val">{q?.warranty_months ?? 12} 个月</div>
            </div>
            <div className="erp-desc-cell">
              <div className="erp-desc-label">报价含税总额</div>
              <div className="erp-desc-val mono">¥{(rep?.total_quoted_amount ?? 0).toLocaleString()}</div>
            </div>
            <div className="erp-desc-cell">
              <div className="erp-desc-label">标准库基准参考总额</div>
              <div className="erp-desc-val mono">¥{(rep?.total_benchmark_amount ?? 0).toLocaleString()}</div>
            </div>
            <div className="erp-desc-cell">
              <div className="erp-desc-label">可议价核减空间</div>
              <div className="erp-desc-val mono" style={{ color: (rep?.total_savings_potential ?? 0) > 0 ? "var(--warn)" : "var(--ok)" }}>
                ¥{(rep?.total_savings_potential ?? 0).toLocaleString()}
              </div>
            </div>
            <div className="erp-desc-cell">
              <div className="erp-desc-label">复核结论与审批人备注</div>
              <div className="erp-desc-val">{detailProposal?.reviewer_note || rep?.recommended_action || "—"}</div>
            </div>
          </div>

          {rep && (
            <div
              style={{
                padding: "10px 12px",
                background: "var(--surface-sub)",
                border: "1px solid var(--border)",
                borderRadius: 4,
                marginBottom: 14,
              }}
            >
              <strong>核审摘要：</strong>
              {rep.summary}
            </div>
          )}

          {/* Line Items Table */}
          <h4 style={{ margin: "0 0 8px", fontSize: 13 }}>物料核价明细 ({rep?.matched_lines.length ?? 0} 项)</h4>
          <div className="table-wrap" style={{ marginBottom: 14 }}>
            <table>
              <thead>
                <tr>
                  <th>行号</th>
                  <th>报价物料 / 原文位置</th>
                  <th>对应标准 SKU</th>
                  <th className="num">数量</th>
                  <th className="num">报价单价</th>
                  <th className="num">历史基准价</th>
                  <th className="num">偏差率</th>
                  <th>风险</th>
                  <th>核价依据与异常说明</th>
                </tr>
              </thead>
              <tbody>
                {(rep?.matched_lines ?? []).map((l) => (
                  <tr key={l.line_no}>
                    <td className="mono">{l.line_no}</td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{l.raw_name}</div>
                      <div style={{ fontSize: 12, color: "var(--ink-subtle)" }}>{l.raw_spec}</div>
                      <div className="mono" style={{ color: "var(--ink-subtle)" }}>{l.source_anchor}</div>
                    </td>
                    <td>
                      {l.empty_recall ? (
                        <span className="tag danger">未入库（需新建档）</span>
                      ) : (
                        <>
                          <div className="mono" style={{ color: "var(--primary)" }}>{l.matched_sku_id}</div>
                          <div style={{ fontSize: 12 }}>{l.matched_sku_name}</div>
                        </>
                      )}
                    </td>
                    <td className="num mono">
                      {l.quantity} {l.unit}
                    </td>
                    <td className="num mono">¥{l.quoted_unit_price.toLocaleString()}</td>
                    <td className="num mono">{l.benchmark_price ? `¥${l.benchmark_price}` : "—"}</td>
                    <td className="num mono">
                      {l.variance_pct !== null ? (
                        <span style={{ color: l.variance_pct > 8 ? "var(--danger)" : "var(--ok)", fontWeight: 600 }}>
                          {l.variance_pct > 0 ? `+${l.variance_pct}%` : `${l.variance_pct}%`}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>{riskTag(l.risk_level)}</td>
                    <td style={{ fontSize: 12 }}>
                      {l.findings.map((f, i) => (
                        <div key={i}>{f}</div>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Violations */}
          {rep && rep.violations.length > 0 && (
            <div>
              <h4 style={{ margin: "0 0 8px", fontSize: 13 }}>
                <AlertTriangle size={14} color="var(--warn)" style={{ verticalAlign: "middle", marginRight: 4 }} />
                制度合规校验意见 ({rep.violations.length})
              </h4>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>制度编号</th>
                      <th>条款名称</th>
                      <th>级别</th>
                      <th>具体复核意见</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rep.violations.map((v, i) => (
                      <tr key={i}>
                        <td className="mono">[{v.rule_id}]</td>
                        <td style={{ fontWeight: 500 }}>{v.title}</td>
                        <td>{riskTag(v.severity)}</td>
                        <td>{v.detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Collapsible Technical Audit & Idempotency Verification Panel */}
        {showAuditTrace && (
          <div className="erp-panel" style={{ borderColor: "#91caff" }}>
            <div className="erp-panel-header">
              <h3 className="erp-panel-title">智能核审执行日志与防重防篡改校验</h3>
              <span className="tag info mono">
                {detailRun.retrieval_mode} · Token压缩节省 {detailRun.tokens_saved_pct}% · 总耗时 {detailRun.total_latency_ms}ms
              </span>
            </div>

            {detailProposal && (
              <div
                style={{
                  padding: 12,
                  background: "var(--surface-sub)",
                  border: "1px solid var(--border)",
                  borderRadius: 4,
                  marginBottom: 12,
                }}
              >
                <div className="two-col" style={{ marginBottom: 10 }}>
                  <div>
                    <div style={{ fontSize: 11, color: "var(--ink-subtle)" }}>SHA-256 载荷防篡改摘要</div>
                    <div className="mono">{detailProposal.payload_hash}</div>
                  </div>
                  <div>
                    <div style={{ fontSize: 11, color: "var(--ink-subtle)" }}>写库幂等键 (Idempotency Key)</div>
                    <div className="mono">{detailProposal.idempotency_key}</div>
                  </div>
                </div>
                <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                  {pStatus === "PENDING_APPROVAL" && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() => submitDecision("approve", "0".repeat(64))}
                    >
                      模拟 Hash 篡改拦截 (409)
                    </button>
                  )}
                  {pStatus === "APPROVED" && (
                    <button type="button" className="btn btn-primary" onClick={() => submitDecision("approve")}>
                      <RefreshCw size={13} /> 测试重复提交幂等重放保护
                    </button>
                  )}
                </div>
              </div>
            )}

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>状态机节点</th>
                    <th>状态</th>
                    <th className="num">耗时</th>
                    <th className="num">Input / Output Tokens</th>
                    <th>节点详情</th>
                  </tr>
                </thead>
                <tbody>
                  {spans.map((s) => (
                    <tr key={s.span_id}>
                      <td className="mono" style={{ fontWeight: 600 }}>{s.node_name}</td>
                      <td>
                        <span className="tag ok">{s.status}</span>
                      </td>
                      <td className="num mono">{s.latency_ms} ms</td>
                      <td className="num mono">
                        {s.input_tokens} / {s.output_tokens}
                      </td>
                      <td className="mono" style={{ fontSize: 11 }}>
                        {JSON.stringify(s.detail)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Native Decision Dialog */}
        <dialog ref={decideDialogRef} className="erp-dialog">
          <h3 style={{ marginTop: 0 }}>
            {pendingAction === "approve" ? "确认批准并下发 ERP 采购单" : "确认退回当前供应商报价单"}
          </h3>
          <p style={{ fontSize: 13, color: "var(--ink-muted)" }}>
            单据哈希锁：<span className="mono">{detailProposal?.payload_hash.slice(0, 24)}…</span>
          </p>
          <div className="field-group">
            <label htmlFor="erp-review-note">审批意见</label>
            <input
              id="erp-review-note"
              type="text"
              value={reviewNote}
              onChange={(e) => setReviewNote(e.target.value)}
            />
          </div>
          <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
            <button type="button" className="btn" onClick={() => decideDialogRef.current?.close()}>
              取消
            </button>
            <button
              type="button"
              className={pendingAction === "approve" ? "btn btn-ok" : "btn btn-danger"}
              onClick={() => submitDecision(pendingAction)}
            >
              确认提交
            </button>
          </div>
        </dialog>
      </div>
    );
  }

  // LIST VIEW
  const filteredRuns = runs.filter((r) => {
    const prop = proposalByRun.get(r.run_id);
    if (statusFilter !== "ALL" && prop?.status !== statusFilter) return false;
    if (keyword.trim()) {
      const kw = keyword.trim().toLowerCase();
      const haystack = `${r.extracted_quote?.quote_no ?? ""} ${r.extracted_quote?.supplier_name ?? ""} ${r.source_name}`.toLowerCase();
      if (!haystack.includes(kw)) return false;
    }
    return true;
  });

  return (
    <div>
      <div className="erp-panel">
        <div className="erp-toolbar">
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
            <div className="erp-tabs-inline">
              {[
                ["ALL", "全部单据"],
                ["PENDING_APPROVAL", "待经理复核"],
                ["APPROVED", "已转 PO"],
                ["REJECTED", "已驳回"],
              ].map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`erp-tab-seg ${statusFilter === key ? "active" : ""}`}
                  onClick={() => setStatusFilter(key as typeof statusFilter)}
                >
                  {label}
                </button>
              ))}
            </div>
            <input
              type="text"
              style={{ width: 240 }}
              placeholder="按报价单号 / 供应商名称筛选..."
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
            />
          </div>

          <button
            type="button"
            className="btn btn-primary"
            disabled={importing}
            onClick={() => importDialogRef.current?.showModal()}
          >
            <FilePlus2 size={14} /> 导入供应商报价单
          </button>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>报价单号</th>
                <th>供应商名称</th>
                <th>付款条款</th>
                <th className="num">含税总额</th>
                <th className="num">基准总额</th>
                <th className="num">预计核减</th>
                <th>风险等级</th>
                <th>审批状态</th>
                <th>导入时间</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {filteredRuns.map((r) => {
                const prop = proposalByRun.get(r.run_id);
                const rep = r.audit_report;
                return (
                  <tr key={r.run_id}>
                    <td className="mono" style={{ fontWeight: 600 }}>
                      {r.extracted_quote?.quote_no ?? r.run_id}
                    </td>
                    <td>{r.extracted_quote?.supplier_name ?? r.source_name}</td>
                    <td>{r.extracted_quote?.payment_terms ?? "—"}</td>
                    <td className="num mono">¥{(rep?.total_quoted_amount ?? 0).toLocaleString()}</td>
                    <td className="num mono">¥{(rep?.total_benchmark_amount ?? 0).toLocaleString()}</td>
                    <td className="num mono" style={{ color: (rep?.total_savings_potential ?? 0) > 0 ? "var(--warn)" : "var(--ink-subtle)" }}>
                      ¥{(rep?.total_savings_potential ?? 0).toLocaleString()}
                    </td>
                    <td>{riskTag(rep?.overall_risk ?? "LOW")}</td>
                    <td>{statusTag(prop?.status)}</td>
                    <td className="mono" style={{ color: "var(--ink-subtle)" }}>{formatDate(r.created_at)}</td>
                    <td>
                      <button type="button" className="btn-link" onClick={() => onSelectRun(r.run_id)}>
                        查看核价单
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Native Import Quote Modal */}
      <dialog ref={importDialogRef} className="erp-dialog">
        <h3 style={{ marginTop: 0 }}>导入供应商报价单并自动核价</h3>
        <div className="field-group">
          <label>方式一：上传企业报价单文件（.xlsx / .csv / .pdf / .md）</label>
          <input
            ref={fileRef}
            type="file"
            accept=".xlsx,.csv,.pdf,.md,.txt"
            style={{ display: "none" }}
            onChange={(e) => handleFileUpload(e.target.files?.[0])}
          />
          <button type="button" className="btn" onClick={() => fileRef.current?.click()}>
            <Upload size={14} /> 选择本地 Excel / PDF / CSV 文件导入
          </button>
        </div>

        <div className="field-group">
          <label>方式二：导入标准业务测试单据</label>
          {demos.map((d) => (
            <button
              key={d.demo_id}
              type="button"
              className="demo-card"
              onClick={() => handleImportDemo(d.demo_id)}
            >
              <strong style={{ fontSize: 13 }}>{d.title}</strong>
              <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 2 }}>{d.subtitle}</div>
            </button>
          ))}
        </div>

        <details style={{ marginBottom: 12 }}>
          <summary style={{ fontSize: 12, color: "var(--ink-muted)", cursor: "pointer" }}>
            高级核审引擎选项（默认 Hybrid RRF + 上下文压缩）
          </summary>
          <div style={{ paddingTop: 10 }}>
            <div className="field-group">
              <label htmlFor="import-mode-select">物料匹配检索策略</label>
              <select
                id="import-mode-select"
                value={retrievalMode}
                onChange={(e) => setRetrievalMode(e.target.value as RetrievalMode)}
              >
                <option value="hybrid">Hybrid RRF（BM25 + 向量混合推荐）</option>
                <option value="bm25">BM25-Only（纯词法基线）</option>
                <option value="vector">Vector-Only（纯语义向量基线）</option>
              </select>
            </div>
            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12 }}>
              <input
                type="checkbox"
                checked={compressContext}
                onChange={(e) => setCompressContext(e.target.checked)}
              />
              <span>启用上下文压缩降本模式</span>
            </label>
          </div>
        </details>

        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <button type="button" className="btn" onClick={() => importDialogRef.current?.close()}>
            关闭
          </button>
        </div>
      </dialog>
    </div>
  );
}
