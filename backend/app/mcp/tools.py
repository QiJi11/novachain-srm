"""Five supply-chain MCP tools with Pydantic v2 validation and parameter self-healing."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.parsers.document_parser import normalize_numeric_str, parse_quote_text
from app.retrieval.hybrid_retriever import HybridRetriever
from app.schemas import McpCallResponse, McpToolDescriptor, RetrievalMode
from app.storage.sqlite_store import SQLiteStore


class ParseQuoteDocInput(BaseModel):
    raw_text: str = Field(min_length=5, description="原始报价单 Markdown 或文本内容")
    filename: str = Field(default="mcp_quote.md", description="文件名（决定解析锚点格式）")


class MatchStandardSkuInput(BaseModel):
    query: str = Field(min_length=1, description="物料名称或规格型号查询词")
    mode: RetrievalMode = Field(default="hybrid", description="检索模式: bm25 | vector | hybrid")
    top_k: int = Field(default=3, ge=1, le=10)


class GetPriceBenchmarkInput(BaseModel):
    sku_id: str = Field(min_length=3, description="标准物料编码，如 STD-SKU-1001")
    quoted_unit_price: float = Field(ge=0, description="供应商报价单价（支持含¥/逗号字符串自动清洗）")
    quantity: float = Field(default=1.0, gt=0, description="采购数量")

    @field_validator("sku_id", mode="before")
    @classmethod
    def clean_sku(cls, v: Any) -> str:
        return str(v or "").strip().upper()


class SearchCompliancePolicyInput(BaseModel):
    query: str = Field(min_length=1, description="合规条款检索词，如 '预付 80%' 或 '溢价 15%'")
    mode: RetrievalMode = Field(default="hybrid")
    top_k: int = Field(default=4, ge=1, le=10)


class ProposeErpWritebackInput(BaseModel):
    run_id: str = Field(min_length=3)
    supplier_name: str = Field(min_length=1)
    quote_no: str = Field(min_length=1)
    total_amount: float = Field(ge=0)
    risk_level: str = Field(default="LOW")
    line_items: list[dict[str, Any]] = Field(min_length=1)


def _heal_arguments(tool_name: str, raw_args: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Pre-clean common dirty LLM arguments (currency symbols, full-width digits, whitespace)."""
    healed: list[str] = []
    args = dict(raw_args)

    for k, v in list(args.items()):
        if isinstance(v, str):
            trimmed = v.strip()
            if trimmed != v:
                healed.append(f"{k}: 去除首尾空白")
                args[k] = trimmed

    if tool_name == "get_price_benchmark":
        for num_field in ("quoted_unit_price", "quantity"):
            if num_field in args and isinstance(args[num_field], str):
                args[num_field] = normalize_numeric_str(args[num_field], num_field, healed)

    if tool_name == "propose_erp_po_writeback" and "total_amount" in args and isinstance(args["total_amount"], str):
        args["total_amount"] = normalize_numeric_str(args["total_amount"], "total_amount", healed)

    if tool_name in {"match_standard_sku", "search_compliance_policy"} and "top_k" in args and isinstance(args["top_k"], str):
        args["top_k"] = int(normalize_numeric_str(args["top_k"], "top_k", healed))

    return args, healed


class McpToolRegistry:
    """In-process MCP tool registry backed by Storage + HybridRetriever."""

    def __init__(self, store: Any, retriever: HybridRetriever) -> None:
        self.store = store
        self.retriever = retriever
        self._descriptors = [
            McpToolDescriptor(
                name="parse_quote_document",
                description="解析报价单原文并返回结构化行项目、来源锚点及清洗自愈记录",
                read_only=True,
                input_schema=ParseQuoteDocInput.model_json_schema(),
            ),
            McpToolDescriptor(
                name="match_standard_sku",
                description="通过 BM25/向量/RRF 混合检索匹配标准 SKU 物料，含空召回阈值兜底",
                read_only=True,
                input_schema=MatchStandardSkuInput.model_json_schema(),
            ),
            McpToolDescriptor(
                name="get_price_benchmark",
                description="查询指定标准 SKU 的历史基准价、容差上限、MOQ 与报价溢价偏差",
                read_only=True,
                input_schema=GetPriceBenchmarkInput.model_json_schema(),
            ),
            McpToolDescriptor(
                name="search_compliance_policy",
                description="检索采购合规制度条文（POL-01 ~ POL-12）返回带分数的规则依据",
                read_only=True,
                input_schema=SearchCompliancePolicyInput.model_json_schema(),
            ),
            McpToolDescriptor(
                name="propose_erp_po_writeback",
                description="生成待审批 ERP 采购单提案（计算 SHA-256 payload_hash 与幂等键），不直接写正式 ERP 表",
                read_only=False,
                input_schema=ProposeErpWritebackInput.model_json_schema(),
            ),
        ]

    def list_tools(self) -> list[McpToolDescriptor]:
        return self._descriptors

    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> McpCallResponse:
        healed_notes: list[str] = []

        try:
            healed_args, healed_notes = _heal_arguments(tool_name, arguments)
            if tool_name == "parse_quote_document":
                req = ParseQuoteDocInput.model_validate(healed_args)
                parsed = parse_quote_text(req.raw_text, req.filename)
                return McpCallResponse(
                    ok=True,
                    tool_name=tool_name,
                    self_healed=healed_notes,
                    result=parsed.model_dump(),
                )

            if tool_name == "match_standard_sku":
                req = MatchStandardSkuInput.model_validate(healed_args)
                res = self.retriever.search_skus(req.query, mode=req.mode, top_k=req.top_k)
                return McpCallResponse(
                    ok=True,
                    tool_name=tool_name,
                    self_healed=healed_notes,
                    result=res.model_dump(),
                )

            if tool_name == "get_price_benchmark":
                req = GetPriceBenchmarkInput.model_validate(healed_args)
                skus = {s.sku_id: s for s in self.store.list_skus()}
                sku = skus.get(req.sku_id)
                if not sku:
                    return McpCallResponse(
                        ok=False,
                        tool_name=tool_name,
                        self_healed=healed_notes,
                        error=f"未找到标准编码 {req.sku_id}，请先调用 match_standard_sku",
                    )
                variance_pct = ((req.quoted_unit_price - sku.benchmark_price) / sku.benchmark_price) * 100.0
                return McpCallResponse(
                    ok=True,
                    tool_name=tool_name,
                    self_healed=healed_notes,
                    result={
                        "sku_id": sku.sku_id,
                        "name": sku.name,
                        "benchmark_price": sku.benchmark_price,
                        "tolerance_pct": sku.tolerance_pct,
                        "min_order_qty": sku.min_order_qty,
                        "max_lead_time_days": sku.max_lead_time_days,
                        "quoted_unit_price": req.quoted_unit_price,
                        "variance_pct": round(variance_pct, 2),
                        "within_tolerance": variance_pct <= sku.tolerance_pct,
                        "moq_satisfied": req.quantity >= sku.min_order_qty,
                    },
                )

            if tool_name == "search_compliance_policy":
                req = SearchCompliancePolicyInput.model_validate(healed_args)
                res = self.retriever.search_policies(req.query, mode=req.mode, top_k=req.top_k)
                return McpCallResponse(
                    ok=True,
                    tool_name=tool_name,
                    self_healed=healed_notes,
                    result=res.model_dump(),
                )

            if tool_name == "propose_erp_po_writeback":
                req = ProposeErpWritebackInput.model_validate(healed_args)
                canonical = {
                    "supplier_name": req.supplier_name,
                    "quote_no": req.quote_no,
                    "total_amount": round(req.total_amount, 2),
                    "line_items": req.line_items,
                }
                canonical_json = json.dumps(canonical, ensure_ascii=False, sort_keys=True)
                payload_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
                idempotency_key = f"idem-{req.run_id}-{payload_hash[:12]}"
                proposal_id = f"prop-{uuid.uuid4().hex[:10]}"
                return McpCallResponse(
                    ok=True,
                    tool_name=tool_name,
                    self_healed=healed_notes,
                    result={
                        "proposal_id": proposal_id,
                        "idempotency_key": idempotency_key,
                        "payload_hash": payload_hash,
                        "status": "PENDING_APPROVAL",
                        "erp_payload": canonical,
                    },
                )

            return McpCallResponse(
                ok=False,
                tool_name=tool_name,
                self_healed=healed_notes,
                error=f"未知 MCP 工具: {tool_name}",
            )
        except (ValidationError, ValueError) as exc:
            return McpCallResponse(
                ok=False,
                tool_name=tool_name,
                self_healed=healed_notes,
                error=f"Pydantic 参数校验失败: {exc}",
            )
