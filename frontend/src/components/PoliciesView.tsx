import { useEffect, useState } from "react";
import { ShieldAlert } from "lucide-react";
import { api } from "../api";
import type { ComplianceRule } from "../types";

export function PoliciesView() {
  const [policies, setPolicies] = useState<ComplianceRule[]>([]);

  useEffect(() => {
    void api.policies().then(setPolicies);
  }, []);

  return (
    <div className="erp-panel">
      <div className="erp-panel-header">
        <h3 className="erp-panel-title">
          <ShieldAlert size={16} color="var(--primary)" /> 采购风控与内控合规制度库 ({policies.length} 条)
        </h3>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>制度编号</th>
              <th>控制类别</th>
              <th>条款标题</th>
              <th>风险等级</th>
              <th>触发阈值</th>
              <th>制度说明</th>
            </tr>
          </thead>
          <tbody>
            {policies.map((p) => (
              <tr key={p.rule_id}>
                <td className="mono" style={{ fontWeight: 600 }}>{p.rule_id}</td>
                <td><span className="tag">{p.category}</span></td>
                <td style={{ fontWeight: 500 }}>{p.title}</td>
                <td>
                  <span className={`tag ${p.severity === "CRITICAL" || p.severity === "HIGH" ? "danger" : p.severity === "MEDIUM" ? "warn" : "ok"}`}>
                    {p.severity}
                  </span>
                </td>
                <td className="mono">{p.threshold_value}</td>
                <td style={{ fontSize: 12, color: "var(--ink-muted)" }}>{p.description}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
