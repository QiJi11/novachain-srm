import { useEffect, useState } from "react";
import { Play, Wrench } from "lucide-react";
import { api } from "../api";
import type { McpCallResponse, McpToolDescriptor } from "../types";

const PRESETS: Record<string, Record<string, unknown>> = {
  get_price_benchmark: {
    sku_id: "  std-sku-1003  ",
    quoted_unit_price: "¥1,390.00元",
    quantity: "4",
  },
  match_standard_sku: {
    query: "BLDC 直流无刷鼓风机 48V",
    mode: "hybrid",
    top_k: 3,
  },
  search_compliance_policy: {
    query: "预付 80% 账期",
    mode: "hybrid",
    top_k: 3,
  },
  parse_quote_document: {
    filename: "quick.md",
    raw_text:
      "供应商: 测试精密制造\n报价单号: Q-99\n| 行号 | 物料名称 | 规格型号 | 数量 | 单位 | 含税单价 | 交期(天) |\n| --- | --- | --- | --- | --- | --- | --- |\n| 1 | 6205-2RS轴承 | 25x52mm | 120 | 只 | ￥19.80 | 5 |\n",
  },
  propose_erp_po_writeback: {
    run_id: "run-demo-mcp",
    supplier_name: "苏州精工智控科技有限公司",
    quote_no: "Q-20261215-001",
    total_amount: "¥18,900.00",
    risk_level: "LOW",
    line_items: [{ line_no: 1, sku_id: "STD-SKU-1001", quantity: 20, unit_price: 695.0 }],
  },
};

export function McpRegistryTab() {
  const [tools, setTools] = useState<McpToolDescriptor[]>([]);
  const [selectedTool, setSelectedTool] = useState("get_price_benchmark");
  const [argsJson, setArgsJson] = useState(JSON.stringify(PRESETS.get_price_benchmark, null, 2));
  const [result, setResult] = useState<McpCallResponse | null>(null);

  useEffect(() => {
    void api.mcpTools().then(setTools);
  }, []);

  function selectTool(name: string) {
    setSelectedTool(name);
    setArgsJson(JSON.stringify(PRESETS[name] ?? {}, null, 2));
    setResult(null);
  }

  async function executeTool() {
    try {
      const parsed = JSON.parse(argsJson) as Record<string, unknown>;
      const res = await api.mcpCall(selectedTool, parsed);
      setResult(res);
    } catch (e) {
      setResult({
        ok: false,
        tool_name: selectedTool,
        self_healed: [],
        result: null,
        error: e instanceof Error ? e.message : "JSON 解析错误",
      });
    }
  }

  const stdioSnippet = JSON.stringify(
    {
      mcpServers: {
        "quoteflow-supply-chain": {
          command: "python",
          args: ["-m", "app.mcp.server"],
          cwd: "./backend",
        },
      },
    },
    null,
    2
  );

  return (
    <div className="two-col">
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="card">
          <h3 className="card-title">
            <span>MCP 工具注册中心 ({tools.length} Tools)</span>
            <Wrench size={15} color="var(--primary)" />
          </h3>
          {tools.map((t) => (
            <button
              key={t.name}
              type="button"
              className="demo-card"
              style={{ borderColor: selectedTool === t.name ? "var(--primary)" : undefined }}
              onClick={() => selectTool(t.name)}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <strong className="mono">{t.name}</strong>
                <span className={`pill ${t.read_only ? "ok" : "warn"}`}>
                  {t.read_only ? "Read-Only" : "Write-Propose Only"}
                </span>
              </div>
              <p style={{ marginTop: 4 }}>{t.description}</p>
            </button>
          ))}
        </div>

        <div className="card">
          <h3 className="card-title">
            <span>标准 MCP Stdio 接入配置（JSON-RPC 2.0）</span>
          </h3>
          <pre className="code-block">{stdioSnippet}</pre>
        </div>
      </div>

      <div className="card">
        <h3 className="card-title">
          <span>在线参数自愈与 Schema 调试器：{selectedTool}</span>
        </h3>
        <div className="field-group">
          <label htmlFor="mcp-args-editor">请求参数 JSON（预设含脏字符 ¥1,390.00元 与大小写空格以演示 Pydantic 自愈）</label>
          <textarea
            id="mcp-args-editor"
            className="mono"
            rows={9}
            value={argsJson}
            onChange={(e) => setArgsJson(e.target.value)}
          />
        </div>
        <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
          <button type="button" className="btn btn-primary" onClick={executeTool}>
            <Play size={14} /> 调用 MCP 工具
          </button>
          <button
            type="button"
            className="btn"
            onClick={() =>
              setArgsJson(
                JSON.stringify({ sku_id: "STD-SKU-1001", quoted_unit_price: "bad-value", quantity: 1 }, null, 2)
              )
            }
          >
            注入非法参数验证拦截
          </button>
        </div>

        {result && (
          <div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 8 }}>
              <span className={`pill ${result.ok ? "ok" : "danger"}`}>{result.ok ? "CALL OK" : "VALIDATION ERROR"}</span>
              {result.self_healed.map((note, idx) => (
                <span key={idx} className="pill info mono">
                  自愈: {note}
                </span>
              ))}
            </div>
            <pre className="code-block">{JSON.stringify(result, null, 2)}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
