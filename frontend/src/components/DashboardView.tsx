import { ArrowRight, FilePlus2, FileText, ShoppingCart } from "lucide-react";
import type {
  AgentRunRecord,
  ApprovalProposal,
  DashboardStats,
  ErpPurchaseOrder,
  RiskLevel,
} from "../types";

interface Props {
  stats: DashboardStats | null;
  runs: AgentRunRecord[];
  proposals: ApprovalProposal[];
  orders: ErpPurchaseOrder[];
  onOpenQuote: (runId: string) => void;
  onGoQuotes: () => void;
  onGoOrders: () => void;
  onOpenImport: () => void;
}

function riskTag(risk: RiskLevel | string) {
  if (risk === "CRITICAL" || risk === "HIGH") {
    return (
      <span className="tag danger">
        <span className="dot" /> {risk === "CRITICAL" ? "严重拦截" : "高风险"}
      </span>
    );
  }
  if (risk === "MEDIUM") {
    return (
      <span className="tag warn">
        <span className="dot" /> 中度关注
      </span>
    );
  }
  return (
    <span className="tag ok">
      <span className="dot" /> 低风险
    </span>
  );
}

export function DashboardView({
  stats,
  runs,
  proposals,
  orders,
  onOpenQuote,
  onGoQuotes,
  onGoOrders,
  onOpenImport,
}: Props) {
  const proposalByRun = new Map<string, ApprovalProposal>();
  for (const p of proposals) {
    proposalByRun.set(p.run_id, p);
  }

  const pendingRuns = runs.filter((r) => {
    const p = r.proposal_id ? proposalByRun.get(r.run_id) : undefined;
    return p?.status === "PENDING_APPROVAL";
  });

  return (
    <div>
      <div className="erp-kpi-grid">
        <div className="erp-kpi">
          <div className="erp-kpi-label">待经理复核报价单</div>
          <div className="erp-kpi-val">{stats?.pending_review_count ?? pendingRuns.length} 笔</div>
          <div className="erp-kpi-sub">
            其中高风险溢价/条款预警 <strong style={{ color: "var(--danger)" }}>{stats?.high_risk_pending_count ?? 0}</strong> 笔
          </div>
        </div>
        <div className="erp-kpi">
          <div className="erp-kpi-label">已转下发正式采购单 (PO)</div>
          <div className="erp-kpi-val">{stats?.approved_po_count ?? orders.length} 单</div>
          <div className="erp-kpi-sub">累计下发金额 ¥{(stats?.total_po_amount ?? 0).toLocaleString()}</div>
        </div>
        <div className="erp-kpi">
          <div className="erp-kpi-label">累计核价可议价空间</div>
          <div className="erp-kpi-val" style={{ color: "var(--warn)" }}>
            ¥{(stats?.potential_savings_total ?? 0).toLocaleString()}
          </div>
          <div className="erp-kpi-sub">按标准库历史基准价自动比对测算</div>
        </div>
        <div className="erp-kpi">
          <div className="erp-kpi-label">合规驳回 / 主数据规模</div>
          <div className="erp-kpi-val">{stats?.rejected_count ?? 0} 退回</div>
          <div className="erp-kpi-sub">
            已纳管 {stats?.sku_count ?? 24} 项标准 SKU · {stats?.policy_count ?? 12} 条制度
          </div>
        </div>
      </div>

      <div className="erp-split">
        <div className="erp-panel">
          <div className="erp-panel-header">
            <h3 className="erp-panel-title">
              <FileText size={16} color="var(--primary)" /> 待我审批的供应商报价单 ({pendingRuns.length})
            </h3>
            <div style={{ display: "flex", gap: 8 }}>
              <button type="button" className="btn btn-primary" onClick={onOpenImport}>
                <FilePlus2 size={14} /> 导入报价单
              </button>
              <button type="button" className="btn" onClick={onGoQuotes}>
                全部报价单 <ArrowRight size={13} />
              </button>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>报价单号</th>
                  <th>供应商名称</th>
                  <th className="num">含税总额</th>
                  <th className="num">预计核减</th>
                  <th>风险评级</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                {pendingRuns.length === 0 ? (
                  <tr>
                    <td colSpan={6} style={{ textAlign: "center", color: "var(--ink-subtle)", padding: 24 }}>
                      当前无待复核单据，可点击右上角「导入报价单」发起新核价流程。
                    </td>
                  </tr>
                ) : (
                  pendingRuns.map((r) => (
                    <tr key={r.run_id}>
                      <td className="mono">{r.extracted_quote?.quote_no ?? r.run_id}</td>
                      <td>
                        <div style={{ fontWeight: 500 }}>{r.extracted_quote?.supplier_name ?? r.source_name}</div>
                        <div style={{ fontSize: 12, color: "var(--ink-subtle)" }}>
                          {r.extracted_quote?.payment_terms ?? "—"} · {r.extracted_quote?.items.length ?? 0} 项物料
                        </div>
                      </td>
                      <td className="num mono">
                        ¥{(r.audit_report?.total_quoted_amount ?? 0).toLocaleString()}
                      </td>
                      <td className="num mono" style={{ color: "var(--warn)" }}>
                        ¥{(r.audit_report?.total_savings_potential ?? 0).toLocaleString()}
                      </td>
                      <td>{riskTag(r.audit_report?.overall_risk ?? "LOW")}</td>
                      <td>
                        <button type="button" className="btn-link" onClick={() => onOpenQuote(r.run_id)}>
                          审批核价
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="erp-panel">
          <div className="erp-panel-header">
            <h3 className="erp-panel-title">
              <ShoppingCart size={16} color="var(--ok)" /> 近期已下发 ERP 采购订单 ({orders.length})
            </h3>
            <button type="button" className="btn" onClick={onGoOrders}>
              订单台账 <ArrowRight size={13} />
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ERP 采购单号</th>
                  <th>供应商</th>
                  <th className="num">订单金额</th>
                  <th>状态</th>
                </tr>
              </thead>
              <tbody>
                {orders.slice(0, 6).map((o) => (
                  <tr key={o.erp_po_number}>
                    <td>
                      <div className="mono" style={{ fontWeight: 600, color: "var(--primary)" }}>
                        {o.erp_po_number}
                      </div>
                      <div className="mono" style={{ color: "var(--ink-subtle)" }}>
                        源: {o.quote_no || o.proposal_id}
                      </div>
                    </td>
                    <td>
                      <div>{o.supplier_name}</div>
                      <div style={{ fontSize: 11, color: "var(--ink-subtle)" }}>审批人: {o.approved_by}</div>
                    </td>
                    <td className="num mono">¥{o.total_amount.toLocaleString()}</td>
                    <td>
                      <span className="tag ok">
                        <span className="dot" /> 已下发
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
