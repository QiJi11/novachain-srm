import { useEffect, useState } from "react";
import { Activity, BarChart3, Play } from "lucide-react";
import { api } from "../api";
import type { EvalReport, TraceSpan } from "../types";

export function EvalObservabilityTab() {
  const [report, setReport] = useState<EvalReport | null>(null);
  const [traces, setTraces] = useState<TraceSpan[]>([]);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    void api.latestEval().then(setReport);
    void api.traces().then(setTraces);
  }, []);

  async function handleRunEval() {
    setRunning(true);
    try {
      const rep = await api.runEval();
      setReport(rep);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="card">
        <div className="card-title">
          <span>20 条基准评测集消融对照（BM25 vs Vector vs Hybrid RRF + 上下文压缩）</span>
          <button type="button" className="btn btn-primary" disabled={running} onClick={handleRunEval}>
            <Play size={14} /> {running ? "评测运行中..." : "立即复跑全量消融评测"}
          </button>
        </div>
        {report && (
          <>
            <div style={{ fontSize: 12, color: "var(--ink-subtle)", marginBottom: 12 }}>
              评测批次: <span className="mono">{report.eval_id}</span> · 样本量: {report.dataset_size} · 时间:{" "}
              <span className="mono">{report.generated_at}</span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>实验配置</th>
                    <th>SKU Top-1 准确率</th>
                    <th>Recall@5</th>
                    <th>MRR</th>
                    <th>合规 Policy F1</th>
                    <th>引用越界校验</th>
                    <th>空召回拦截率</th>
                    <th>平均 Input Tokens</th>
                    <th>Token 降本</th>
                    <th>P95 延迟</th>
                  </tr>
                </thead>
                <tbody>
                  {report.modes.map((m) => (
                    <tr key={m.mode_label}>
                      <td style={{ fontWeight: 600 }}>{m.mode_label}</td>
                      <td>
                        <div className="mono">{(m.sku_accuracy * 100).toFixed(1)}%</div>
                        <div className="bar-track" style={{ marginTop: 4 }}>
                          <div className="bar-fill" style={{ width: `${m.sku_accuracy * 100}%` }} />
                        </div>
                      </td>
                      <td className="mono">{(m.recall_at_5 * 100).toFixed(1)}%</td>
                      <td className="mono">{m.mrr.toFixed(3)}</td>
                      <td className="mono">{m.policy_f1.toFixed(3)}</td>
                      <td className="mono">{(m.citation_validity_rate * 100).toFixed(1)}%</td>
                      <td className="mono">{(m.empty_recall_guard_rate * 100).toFixed(1)}%</td>
                      <td className="mono">{m.avg_input_tokens}</td>
                      <td>
                        <span className={`pill ${m.token_reduction_pct > 0 ? "ok" : "info"}`}>
                          {m.token_reduction_pct > 0 ? `-${m.token_reduction_pct}%` : "Baseline"}
                        </span>
                      </td>
                      <td className="mono">{m.p95_latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      <div className="card">
        <h3 className="card-title">
          <span>持久化节点 Trace 观测流水 (最近 {traces.length} 条 Span)</span>
          <Activity size={15} color="var(--primary)" />
        </h3>
        <div className="table-wrap" style={{ maxHeight: 360, overflowY: "auto" }}>
          <table>
            <thead>
              <tr>
                <th>Run ID</th>
                <th>节点</th>
                <th>状态</th>
                <th>耗时</th>
                <th>Tokens (In / Out)</th>
                <th>估算成本</th>
              </tr>
            </thead>
            <tbody>
              {traces.map((t) => (
                <tr key={t.span_id}>
                  <td className="mono">{t.run_id}</td>
                  <td className="mono">{t.node_name}</td>
                  <td>
                    <span className={`pill ${t.status === "ok" ? "ok" : "danger"}`}>{t.status}</span>
                  </td>
                  <td className="mono">{t.latency_ms} ms</td>
                  <td className="mono">
                    {t.input_tokens} / {t.output_tokens}
                  </td>
                  <td className="mono">¥{t.cost_cny}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {report && (
        <div className="card">
          <h3 className="card-title">
            <span>Hybrid RRF + Compressed 逐条评测明细</span>
            <BarChart3 size={15} color="var(--primary)" />
          </h3>
          <div className="table-wrap" style={{ maxHeight: 320, overflowY: "auto" }}>
            <table>
              <thead>
                <tr>
                  <th>用例</th>
                  <th>类别</th>
                  <th>查询语句</th>
                  <th>预测 SKU / 空召回</th>
                  <th>Policy F1</th>
                  <th>引用合法</th>
                  <th>耗时</th>
                </tr>
              </thead>
              <tbody>
                {report.hybrid_case_details.map((c) => (
                  <tr key={c.case_id}>
                    <td className="mono">{c.case_id}</td>
                    <td>{c.category}</td>
                    <td>{c.query}</td>
                    <td className="mono">{c.predicted_sku_id ?? "EMPTY_RECALL"}</td>
                    <td className="mono">{c.policy_f1.toFixed(2)}</td>
                    <td>
                      <span className={`pill ${c.citation_valid ? "ok" : "danger"}`}>
                        {c.citation_valid ? "PASS" : "FAIL"}
                      </span>
                    </td>
                    <td className="mono">{c.latency_ms} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
