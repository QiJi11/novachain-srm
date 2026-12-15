import { useEffect, useState } from "react";
import {
  Activity,
  BookOpen,
  FileText,
  LayoutDashboard,
  ShieldAlert,
  ShoppingCart,
  Wrench,
} from "lucide-react";
import { api } from "./api";
import { DashboardView } from "./components/DashboardView";
import { EvalObservabilityTab } from "./components/EvalObservabilityTab";
import { MasterDataView } from "./components/MasterDataView";
import { McpRegistryTab } from "./components/McpRegistryTab";
import { PoliciesView } from "./components/PoliciesView";
import { PurchaseOrdersView } from "./components/PurchaseOrdersView";
import { QuotesModule } from "./components/QuotesModule";
import type {
  AgentRunRecord,
  ApprovalProposal,
  DashboardStats,
  ErpPurchaseOrder,
  HealthInfo,
} from "./types";

type MenuId = "dashboard" | "quotes" | "orders" | "catalog" | "policies" | "mcp" | "eval";

const MENU_META: Record<MenuId, { group: string; label: string }> = {
  dashboard: { group: "采购业务", label: "采购工作台" },
  quotes: { group: "采购业务", label: "询报价与核价单" },
  orders: { group: "采购业务", label: "采购订单 (PO)" },
  catalog: { group: "主数据与风控", label: "物料与历史价目" },
  policies: { group: "主数据与风控", label: "采购合规制度" },
  mcp: { group: "系统集成与监控", label: "开放接口 (MCP)" },
  eval: { group: "系统集成与监控", label: "质检评测与日志" },
};

export default function App() {
  const [menu, setMenu] = useState<MenuId>("dashboard");
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [openImportSignal, setOpenImportSignal] = useState(0);

  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [runs, setRuns] = useState<AgentRunRecord[]>([]);
  const [proposals, setProposals] = useState<ApprovalProposal[]>([]);
  const [orders, setOrders] = useState<ErpPurchaseOrder[]>([]);

  async function refreshAll() {
    const [h, d, r, p, o] = await Promise.all([
      api.health().catch(() => null),
      api.dashboard().catch(() => null),
      api.listRuns().catch(() => []),
      api.listApprovals().catch(() => []),
      api.listOrders().catch(() => []),
    ]);
    if (h) setHealth(h);
    if (d) setStats(d);
    setRuns(r);
    setProposals(p);
    setOrders(o);
  }

  useEffect(() => {
    void refreshAll();
  }, []);

  function openQuoteDetail(runId: string) {
    setSelectedRunId(runId);
    setMenu("quotes");
  }

  function triggerImportQuote() {
    setSelectedRunId(null);
    setMenu("quotes");
    setOpenImportSignal((n) => n + 1);
  }

  const pendingCount = stats?.pending_review_count ?? 0;
  const meta = MENU_META[menu];

  return (
    <div className="erp-shell">
      <aside className="erp-sidebar">
        <div className="erp-logo">
          <div className="erp-logo-badge">星链</div>
          <div>
            <div className="erp-logo-text">星链 SRM</div>
            <div className="erp-logo-ver">采供协同与核价系统 v2.4</div>
          </div>
        </div>

        <nav className="erp-menu" aria-label="系统菜单">
          <div className="erp-menu-group">采购业务</div>
          <button
            type="button"
            className={`erp-menu-item ${menu === "dashboard" ? "active" : ""}`}
            onClick={() => setMenu("dashboard")}
          >
            <span className="erp-menu-left">
              <LayoutDashboard size={15} /> 采购工作台
            </span>
          </button>
          <button
            type="button"
            className={`erp-menu-item ${menu === "quotes" ? "active" : ""}`}
            onClick={() => {
              setSelectedRunId(null);
              setMenu("quotes");
            }}
          >
            <span className="erp-menu-left">
              <FileText size={15} /> 询报价与核价单
            </span>
            {pendingCount > 0 && <span className="erp-menu-badge">{pendingCount}</span>}
          </button>
          <button
            type="button"
            className={`erp-menu-item ${menu === "orders" ? "active" : ""}`}
            onClick={() => setMenu("orders")}
          >
            <span className="erp-menu-left">
              <ShoppingCart size={15} /> 采购订单 (PO)
            </span>
          </button>

          <div className="erp-menu-group">主数据与风控</div>
          <button
            type="button"
            className={`erp-menu-item ${menu === "catalog" ? "active" : ""}`}
            onClick={() => setMenu("catalog")}
          >
            <span className="erp-menu-left">
              <BookOpen size={15} /> 物料与历史价目
            </span>
          </button>
          <button
            type="button"
            className={`erp-menu-item ${menu === "policies" ? "active" : ""}`}
            onClick={() => setMenu("policies")}
          >
            <span className="erp-menu-left">
              <ShieldAlert size={15} /> 采购合规制度
            </span>
          </button>

          <div className="erp-menu-group">系统集成与监控</div>
          <button
            type="button"
            className={`erp-menu-item ${menu === "mcp" ? "active" : ""}`}
            onClick={() => setMenu("mcp")}
          >
            <span className="erp-menu-left">
              <Wrench size={15} /> 开放接口 (MCP)
            </span>
          </button>
          <button
            type="button"
            className={`erp-menu-item ${menu === "eval" ? "active" : ""}`}
            onClick={() => setMenu("eval")}
          >
            <span className="erp-menu-left">
              <Activity size={15} /> 质检评测与日志
            </span>
          </button>
        </nav>

        <div className="erp-sidebar-footer">
          <div>节点存储: {health ? health.storage_backend.toUpperCase() : "—"}</div>
          <div>缓存限流: {health ? health.cache_backend : "—"}</div>
        </div>
      </aside>

      <div className="erp-main">
        <header className="erp-topbar">
          <div className="erp-breadcrumb">
            <span>星链 SRM</span>
            <span>/</span>
            <span>{meta.group}</span>
            <span>/</span>
            <strong>{meta.label}</strong>
          </div>

          <div className="erp-userbar">
            <span className="tag">组织：华东制造事业部</span>
            <span className="tag info">张敏 · 采购经理</span>
          </div>
        </header>

        <main className="erp-workspace">
          {menu === "dashboard" && (
            <DashboardView
              stats={stats}
              runs={runs}
              proposals={proposals}
              orders={orders}
              onOpenQuote={openQuoteDetail}
              onGoQuotes={() => {
                setSelectedRunId(null);
                setMenu("quotes");
              }}
              onGoOrders={() => setMenu("orders")}
              onOpenImport={triggerImportQuote}
            />
          )}

          {menu === "quotes" && (
            <QuotesModule
              runs={runs}
              proposals={proposals}
              selectedRunId={selectedRunId}
              openImportSignal={openImportSignal}
              onSelectRun={setSelectedRunId}
              onRefreshAll={refreshAll}
            />
          )}

          {menu === "orders" && <PurchaseOrdersView orders={orders} />}
          {menu === "catalog" && <MasterDataView />}
          {menu === "policies" && <PoliciesView />}
          {menu === "mcp" && <McpRegistryTab />}
          {menu === "eval" && <EvalObservabilityTab />}
        </main>
      </div>
    </div>
  );
}
