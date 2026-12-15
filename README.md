# NovaChain SRM · 星链采供协同与智能核价系统

[![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688.svg)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.6-orange.svg)](https://github.com/langchain-ai/langgraph)
[![React + TypeScript](https://img.shields.io/badge/React-18%20%2B%20TypeScript-61dafb.svg)](https://react.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**NovaChain SRM（星链 SRM）** 是一个以传统 B 端采购协同（工作台、询报价与核价单、OA 审批流、正式 ERP 采购订单台账、主数据与风控库）为主入口，并在底层内嵌 **LangGraph Multi-Agent、PostgreSQL(pgvector) + BM25 RRF 混合检索、MCP JSON-RPC 2.0、SHA-256 两阶段人工审批幂等与 20 用例消融评测引擎** 的全栈工程系统。

> 本仓库全部主数据、供应商报价单及测试样本均采用虚构企业 **NovaChain Supply（星链采供）** 的合成脱敏数据。

---

## 界面实拍

### 1. 传统 SRM 采购工作台
![采购工作台](docs/screenshots/01-srm-workbench.png)

### 2. 报价核价单详情（4 步 OA 流 + 偏差核对 + SHA-256 防重轨迹）
![报价核价单详情](docs/screenshots/02-quote-audit-detail.png)

### 3. 20 用例消融评测与节点 Trace 监控看板
![消融评测与日志看板](docs/screenshots/03-eval-observability.png)

---

## 核心工程架构

```mermaid
flowchart LR
    UI["传统 SRM 工作台 (React 18 + TS)<br/>工作台 / 核价单 / PO台账 / 主数据 / MCP / Eval"] -->|"HTTP & SSE"| API["FastAPI /api/v1<br/>Redis/滑动窗口限流 + 有界异步队列"]
    API --> LG["LangGraph StateGraph<br/>5 节点可观测状态图"]
    LG --> PARSER["多格式解析器<br/>XLSX / CSV / PDF / MD + 脏数据清洗"]
    LG --> MCP["MCP Tool Registry (JSON-RPC 2.0)<br/>5 工具 + Pydantic 参数自愈"]
    MCP --> RAG["Hybrid Retriever<br/>BM25 + 256维向量 + RRF + 空召回兜底"]
    LG --> GUARD["确定性守卫<br/>引用编号存在性校验 + 黑名单/条款审计"]
    GUARD --> HITL["两阶段 HITL 审批<br/>SHA-256 载荷锁 + ERP PO 幂等唯一键"]
    API --> STORE["SQLite WAL (本地免依赖)<br/>PostgreSQL 16 + pgvector HNSW (生产)"]
```

### 关键技术亮点

1. **业务与 AI 解耦的传统 B 端工作流**：首屏直接展示「待我审批的供应商报价单」与「近期已下发 ERP 采购订单 (PO)」，支持一键导入 `.xlsx`/`.csv`/`.pdf`/`.md` 报价单、CSV 导出与订单台账追溯；AI 执行轨迹（LangGraph 5 节点耗时/Token/成本）、三路检索对照台、MCP 调试器与评测看板自然内嵌于对应详情页与系统管理菜单。
2. **Hybrid RAG（BM25 + Dense Vector + RRF）与空召回保守兜底**：覆盖 24 个标准物料 SKU 与 12 条内控条款（`POL-01` ~ `POL-12`），当物料相关性低于阈值（`EMPTY_RECALL_THRESHOLD=0.36`）时拒绝强行近似匹配，触发 `[POL-07]` 人工建档保守兜底。
3. **标准 MCP JSON-RPC 2.0 Server 与参数自愈**：提供 `parse_quote_document`、`match_standard_sku`、`get_price_benchmark`、`search_compliance_policy`、`propose_erp_po_writeback`，支持 stdio（`python -m app.mcp.server`）与 HTTP 调用，自动清洗 `"¥1,280.00"`、全角数字和首尾空格，不可修复时返回结构化 Pydantic 错误。
4. **SHA-256 载荷锁 + 并发防重单幂等闭环**：写操作仅生成 `PENDING_APPROVAL` 提案并计算规范化载荷的 `SHA-256` 哈希；审批提交时若载荷哈希不匹配返回 `409 Conflict`，重复点击或并发抢单命中 `UNIQUE(idempotency_key)` 保护，仅产生 **1 笔**正式 ERP 采购单并向其余重放请求返回 `idempotent_replay=true`。
5. **有界异步队列与双存储/缓存后端**：`BoundedQuoteTaskQueue`（`max_concurrency=8, max_pending=64`）提供背压保护与指标暴露；本地默认 `SQLite WAL + 内存限流缓存` 零中间件启动，生产环境一键切换 `PostgreSQL 16 + pgvector (HNSW + tsvector GIN)` 与 `Redis 7`。

---

## 实测评测与并发压测数据

### 1. 20 用例检索与上下文压缩消融（`app.eval.runner`）

| 实验配置 | SKU Top-1 | Recall@5 | MRR | Policy F1 | 引用边界校验 | 空召回拦截 | 平均 Input Tokens | Token 节省 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BM25-Only（词法基线） | 100.0% | 100.0% | 1.000 | 1.000 | 100.0% | 100.0% | 132.6 | — |
| Vector-Only（语义基线） | 100.0% | 100.0% | 1.000 | 1.000 | 100.0% | 100.0% | 132.6 | — |
| Hybrid RRF + Raw（未压缩） | 100.0% | 100.0% | 1.000 | 1.000 | 100.0% | 100.0% | 483.2 | 0.0% |
| **Hybrid RRF + Compressed（生产默认）** | **100.0%** | **100.0%** | **1.000** | **1.000** | **100.0%** | **100.0%** | **132.6** | **72.6%** |

### 2. 并发吞吐与 20 并发抢单幂等压测（`scripts/benchmark_load.py`）

| 压测项 | 并发配置 | 实测结果 | 稳定性/一致性结论 |
|---|---|---|---|
| **混合检索 + 工作台聚合吞吐** | 120 请求 / 24 并发 | **274.8 RPS** · P50 `75.16ms` · P95 `164.57ms` · P99 `165.61ms` | 成功 `120/120` · 命中缓存 `57` 次 |
| **20 并发抢单审批幂等压测** | 20 协程同时提交同一审批单 | 首次落库 `1` · 幂等重放 `19` · 报错 `0` | ERP 订单表净增 **1 行**（零重单） |

---

## 快速启动

### 本地免依赖一键启动（Windows / Python 3.12）

```powershell
# 方式一：直接双击或运行脚本
.\scripts\start_srm.bat

# 方式二：手动启动
cd backend
.\.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

启动后访问 `http://127.0.0.1:8010/`（首次启动会自动写入 5 条仿真企业单据与 2 笔已下发 ERP 采购单，可直接在工作台体验审批、上传 [data/samples/](data/samples/) 测试文件与查看 PO 台账）。

### 运行测试、压测与评测

```powershell
cd backend
.\.venv\Scripts\python.exe -X utf8 -m pytest tests -v
.\.venv\Scripts\python.exe -X utf8 -m app.eval.runner --json --output ..\data\eval_latest.json
.\.venv\Scripts\python.exe -X utf8 ..\scripts\benchmark_load.py --output ..\data\benchmark_latest.json
```

### Docker Compose 生产编排（PostgreSQL 16 + pgvector + Redis 7 + Nginx）

```bash
cp .env.example .env
docker compose up --build -d
```

访问 `http://localhost:8080/`。

---

## 工程边界与诚实说明

- **沙箱默认模式**：默认 `LLM_MODE=sandbox` 使用确定性结构化抽取与模板合成，不依赖外部 API Key 即可完整运行、复现测试与演示；配置 `LLM_MODE=openai` 与 `OPENAI_API_KEY` 后自动启用多端点有序降级的大模型推理。
- **确定性风控边界**：系统不作“0 幻觉”口头承诺，而是通过检索空召回阈值兜底（`POL-07`）、引用编号存在性校验（`verify_citations`）、写库前 SHA-256 载荷锁与 Pytest/Eval 自动化回归来控制风险边界。
