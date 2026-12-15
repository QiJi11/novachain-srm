import { useState } from "react";
import { Download, ShoppingCart } from "lucide-react";
import type { ErpPurchaseOrder } from "../types";

interface Props {
  orders: ErpPurchaseOrder[];
}

export function PurchaseOrdersView({ orders }: Props) {
  const [selectedPo, setSelectedPo] = useState<ErpPurchaseOrder | null>(null);

  function exportOrderCsv(order: ErpPurchaseOrder) {
    const lines = (order.payload.line_items as Array<Record<string, unknown>> | undefined) ?? [];
    const rows = [
      ["ERP采购单号", "来源报价单号", "供应商", "行号", "标准SKU", "物料名称", "数量", "单价", "风险"],
      ...lines.map((l) => [
        order.erp_po_number,
        order.quote_no,
        order.supplier_name,
        String(l.line_no ?? ""),
        String(l.sku_id ?? ""),
        String(l.raw_name ?? ""),
        String(l.quantity ?? ""),
        String(l.unit_price ?? ""),
        String(l.risk_level ?? ""),
      ]),
    ];
    const csv = "\uFEFF" + rows.map((r) => r.map((c) => `"${c.replace(/"/g, '""')}"`).join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${order.erp_po_number}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="erp-panel">
      <div className="erp-panel-header">
        <h3 className="erp-panel-title">
          <ShoppingCart size={16} color="var(--primary)" /> 正式采购订单台账 (ERP Purchase Orders)
        </h3>
        <span className="tag ok">共 {orders.length} 笔已核准下发</span>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ERP 采购单号</th>
              <th>来源报价单号</th>
              <th>供应商名称</th>
              <th className="num">含税订单总额</th>
              <th>审批人</th>
              <th>下发时间</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {orders.map((o) => (
              <tr key={o.erp_po_number}>
                <td className="mono" style={{ fontWeight: 600, color: "var(--primary)" }}>
                  {o.erp_po_number}
                </td>
                <td className="mono">{o.quote_no || "—"}</td>
                <td>{o.supplier_name}</td>
                <td className="num mono">¥{o.total_amount.toLocaleString()}</td>
                <td>{o.approved_by}</td>
                <td className="mono" style={{ color: "var(--ink-subtle)" }}>
                  {o.created_at.replace("T", " ").slice(0, 16)}
                </td>
                <td>
                  <span className="tag ok">
                    <span className="dot" /> 已写入 ERP
                  </span>
                </td>
                <td>
                  <button
                    type="button"
                    className="btn-link"
                    onClick={() => setSelectedPo(selectedPo?.erp_po_number === o.erp_po_number ? null : o)}
                  >
                    {selectedPo?.erp_po_number === o.erp_po_number ? "收起明细" : "查看明细"}
                  </button>
                  <button type="button" className="btn-link" onClick={() => exportOrderCsv(o)}>
                    <Download size={12} style={{ verticalAlign: "middle" }} /> 导出
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selectedPo && (
        <div
          style={{
            marginTop: 14,
            padding: 14,
            background: "var(--surface-sub)",
            border: "1px solid var(--border)",
            borderRadius: 4,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8, flexWrap: "wrap", gap: 8 }}>
            <strong>采购单 {selectedPo.erp_po_number} 幂等落库载荷</strong>
            <span className="mono" style={{ color: "var(--ink-subtle)" }}>
              Idempotency: {selectedPo.idempotency_key} · SHA256: {selectedPo.payload_hash.slice(0, 20)}…
            </span>
          </div>
          <pre className="code-block">{JSON.stringify(selectedPo.payload, null, 2)}</pre>
        </div>
      )}
    </div>
  );
}
