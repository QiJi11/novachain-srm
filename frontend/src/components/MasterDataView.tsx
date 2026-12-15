import { useEffect, useState } from "react";
import { BookOpen, Search } from "lucide-react";
import { api } from "../api";
import type { PlaygroundResponse, RetrievalResult, SkuCatalogItem } from "../types";

export function MasterDataView() {
  const [skus, setSkus] = useState<SkuCatalogItem[]>([]);
  const [filterText, setFilterText] = useState("");
  const [category, setCategory] = useState("ALL");

  const [showCompare, setShowCompare] = useState(false);
  const [query, setQuery] = useState("直流鼓风机 48V 排风风扇");
  const [pgResult, setPgResult] = useState<PlaygroundResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    void api.catalog().then(setSkus);
  }, []);

  async function runCompare(q: string) {
    if (!q.trim()) return;
    setLoading(true);
    try {
      const res = await api.playground(q, "sku", 5);
      setPgResult(res);
    } finally {
      setLoading(false);
    }
  }

  const categories = ["ALL", ...Array.from(new Set(skus.map((s) => s.category)))];
  const filtered = skus.filter((s) => {
    if (category !== "ALL" && s.category !== category) return false;
    if (filterText.trim()) {
      const kw = filterText.trim().toLowerCase();
      return `${s.sku_id} ${s.name} ${s.spec} ${s.aliases.join(" ")}`.toLowerCase().includes(kw);
    }
    return true;
  });

  function renderHitCol(title: string, res: RetrievalResult) {
    return (
      <div className="card">
        <div className="card-title">
          <span>{title}</span>
          <span className={`tag ${res.empty_recall ? "danger" : "ok"}`}>
            {res.empty_recall ? "未命中(空召回兜底)" : `rel=${res.max_relevance}`}
          </span>
        </div>
        {res.hits.slice(0, 3).map((h, idx) => (
          <div
            key={h.item_id}
            style={{
              padding: 8,
              marginBottom: 6,
              background: "var(--surface-sub)",
              border: "1px solid var(--border)",
              borderRadius: 4,
            }}
          >
            <div className="mono" style={{ display: "flex", justifyContent: "space-between" }}>
              <strong>#{idx + 1} {h.item_id}</strong>
              <span style={{ color: "var(--primary)" }}>bm25={h.bm25_score} / vec={h.vector_score} / rrf={h.rrf_score}</span>
            </div>
            <div style={{ fontWeight: 500, marginTop: 2 }}>{h.title}</div>
          </div>
        ))}
      </div>
    );
  }

  return (
    <div>
      <div className="erp-panel">
        <div className="erp-panel-header">
          <h3 className="erp-panel-title">
            <BookOpen size={16} color="var(--primary)" /> 标准物料与历史基准价目主数据 ({filtered.length}/{skus.length})
          </h3>
          <button
            type="button"
            className="btn"
            onClick={() => {
              const next = !showCompare;
              setShowCompare(next);
              if (next && !pgResult) void runCompare(query);
            }}
          >
            <Search size={14} /> {showCompare ? "收起智能比价测试台" : "历史价目智能比价测试"}
          </button>
        </div>

        {showCompare && (
          <div
            style={{
              padding: 12,
              background: "var(--surface-sub)",
              border: "1px solid var(--border)",
              borderRadius: 4,
              marginBottom: 14,
            }}
          >
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 12 }}>
              <input
                type="text"
                style={{ flex: "1 1 320px" }}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="输入物料简称或规格测试 BM25 / Vector / Hybrid RRF 召回对比..."
              />
              <button
                type="button"
                className="btn btn-primary"
                disabled={loading}
                onClick={() => runCompare(query)}
              >
                执行三路比价对照
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  const q = "量子超导零下200度氦气冷却实验模块 Z-999";
                  setQuery(q);
                  void runCompare(q);
                }}
              >
                测试未入库空召回拦截
              </button>
              {pgResult && (
                <span className={`tag ${pgResult.cache_hit ? "ok" : "info"}`}>
                  {pgResult.cache_hit ? "Redis/TTL Cache HIT" : "Cache MISS (已入缓存)"}
                </span>
              )}
            </div>
            {pgResult && (
              <div className="three-col">
                {renderHitCol("BM25 词法匹配", pgResult.bm25)}
                {renderHitCol("Vector 语义检索", pgResult.vector)}
                {renderHitCol("Hybrid RRF 融合排序", pgResult.hybrid)}
              </div>
            )}
          </div>
        )}

        <div className="erp-toolbar">
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input
              type="text"
              style={{ width: 260 }}
              placeholder="搜索 SKU 编码 / 名称 / 规格 / 别名..."
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
            />
            <select style={{ width: 160 }} value={category} onChange={(e) => setCategory(e.target.value)}>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c === "ALL" ? "全部分类" : c}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>标准物料编码</th>
                <th>物料名称</th>
                <th>分类</th>
                <th>规格参数</th>
                <th>单位</th>
                <th className="num">历史基准价</th>
                <th className="num">浮动容差</th>
                <th className="num">MOQ</th>
                <th className="num">最大交期</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s) => (
                <tr key={s.sku_id}>
                  <td className="mono" style={{ fontWeight: 600, color: "var(--primary)" }}>
                    {s.sku_id}
                  </td>
                  <td>
                    <div style={{ fontWeight: 500 }}>{s.name}</div>
                    <div style={{ fontSize: 11, color: "var(--ink-subtle)" }}>别名: {s.aliases.join(" / ")}</div>
                  </td>
                  <td><span className="tag">{s.category}</span></td>
                  <td style={{ fontSize: 12, color: "var(--ink-muted)" }}>{s.spec}</td>
                  <td>{s.unit}</td>
                  <td className="num mono">¥{s.benchmark_price.toLocaleString()}</td>
                  <td className="num mono">±{s.tolerance_pct}%</td>
                  <td className="num mono">{s.min_order_qty}</td>
                  <td className="num mono">{s.max_lead_time_days} 天</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
