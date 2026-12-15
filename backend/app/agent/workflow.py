"""LangGraph StateGraph multi-step quote compliance audit & HITL proposal pipeline."""

from __future__ import annotations

import re
import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.llm.client import LLMClient, estimate_tokens
from app.mcp.tools import McpToolRegistry
from app.observability.tracer import RunObservabilityBroker
from app.parsers.document_parser import parse_quote_bytes, parse_quote_text
from app.retrieval.hybrid_retriever import HybridRetriever
from app.schemas import (
    AgentRunRecord,
    ApprovalProposal,
    AuditReport,
    ComplianceViolation,
    ExtractedQuote,
    MatchedQuoteLine,
    RetrievalMode,
    RiskLevel,
)
from app.storage.seed_data import BLACKLISTED_SUPPLIERS


class QuoteAuditState(TypedDict, total=False):
    run_id: str
    raw_bytes: bytes | None
    raw_text: str | None
    filename: str
    retrieval_mode: RetrievalMode
    compress_context: bool
    extracted_quote: ExtractedQuote
    matched_lines: list[MatchedQuoteLine]
    violations: list[ComplianceViolation]
    retrieved_rule_ids: list[str]
    retrieved_sku_ids: list[str]
    raw_context_text: str
    compressed_context_text: str
    tokens_raw_estimate: int
    tokens_compressed_actual: int
    overall_risk: RiskLevel
    summary_raw: str
    audit_report: AuditReport
    proposal: ApprovalProposal
    start_ts: float


_RISK_RANK: dict[RiskLevel, int] = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


def _max_risk(a: RiskLevel, b: RiskLevel) -> RiskLevel:
    return a if _RISK_RANK[a] >= _RISK_RANK[b] else b


class QuoteAuditWorkflow:
    """Orchestrates parsing, Hybrid RAG matching, compliance audit, citation guard, and HITL."""

    def __init__(
        self,
        store: Any,
        retriever: HybridRetriever,
        mcp_registry: McpToolRegistry,
        llm_client: LLMClient,
        broker: RunObservabilityBroker,
        context_compress_max_chars: int = 2400,
    ) -> None:
        self.store = store
        self.retriever = retriever
        self.mcp = mcp_registry
        self.llm = llm_client
        self.broker = broker
        self.context_compress_max_chars = context_compress_max_chars
        self._graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(QuoteAuditState)
        graph.add_node("extract_quote", self._node_extract_quote)
        graph.add_node("match_and_retrieve", self._node_match_and_retrieve)
        graph.add_node("audit_and_score", self._node_audit_and_score)
        graph.add_node("verify_citations", self._node_verify_citations)
        graph.add_node("prepare_hitl_approval", self._node_prepare_hitl_approval)

        graph.add_edge(START, "extract_quote")
        graph.add_edge("extract_quote", "match_and_retrieve")
        graph.add_edge("match_and_retrieve", "audit_and_score")
        graph.add_edge("audit_and_score", "verify_citations")
        graph.add_edge("verify_citations", "prepare_hitl_approval")
        graph.add_edge("prepare_hitl_approval", END)
        return graph.compile()

    async def _node_extract_quote(self, state: QuoteAuditState) -> QuoteAuditState:
        t0 = time.perf_counter()
        run_id = state["run_id"]
        self.broker.emit_event(run_id, "node_start", {"node": "extract_quote"})

        if state.get("raw_bytes") is not None:
            extracted = parse_quote_bytes(state["raw_bytes"] or b"", state["filename"])
        else:
            extracted = parse_quote_text(state.get("raw_text") or "", state["filename"])

        healed_count = sum(len(it.self_healed_notes) for it in extracted.items)
        latency = (time.perf_counter() - t0) * 1000.0
        self.broker.record_span(
            run_id=run_id,
            node_name="extract_quote",
            status="ok",
            latency_ms=latency,
            detail={
                "supplier_name": extracted.supplier_name,
                "quote_no": extracted.quote_no,
                "line_count": len(extracted.items),
                "self_healed_fields": healed_count,
                "warnings": extracted.parse_warnings,
            },
        )
        return {"extracted_quote": extracted}

    async def _node_match_and_retrieve(self, state: QuoteAuditState) -> QuoteAuditState:
        t0 = time.perf_counter()
        run_id = state["run_id"]
        self.broker.emit_event(run_id, "node_start", {"node": "match_and_retrieve"})

        extracted = state["extracted_quote"]
        mode = state.get("retrieval_mode", "hybrid")
        matched_lines: list[MatchedQuoteLine] = []
        retrieved_sku_ids: list[str] = []
        raw_ctx_blocks: list[str] = []
        compact_ctx_blocks: list[str] = []

        for item in extracted.items:
            query = f"{item.raw_name} {item.raw_spec}".strip()
            mcp_sku_res = self.mcp.call_tool(
                "match_standard_sku", {"query": query, "mode": mode, "top_k": 3}
            )
            res_data = mcp_sku_res.result or {}
            hits = res_data.get("hits") or []
            is_empty = bool(res_data.get("empty_recall", True)) or not hits

            if is_empty:
                matched_lines.append(
                    MatchedQuoteLine(
                        line_no=item.line_no,
                        raw_name=item.raw_name,
                        raw_spec=item.raw_spec,
                        quantity=item.quantity,
                        unit=item.unit,
                        quoted_unit_price=item.unit_price,
                        empty_recall=True,
                        match_confidence=float(res_data.get("max_relevance", 0.0)),
                        risk_level="HIGH",
                        source_anchor=item.source_anchor,
                        findings=["标准物料库未命中高相关记录（空召回兜底），禁止强行近似匹配，需人工建档[POL-07]"],
                        citations=["POL-07"],
                    )
                )
                raw_ctx_blocks.append(f"Line {item.line_no} {item.raw_name}: EMPTY_RECALL")
                compact_ctx_blocks.append(f"L{item.line_no}:{item.raw_name}->EMPTY[POL-07]")
                continue

            top_hit = hits[0]
            sku_id = top_hit["item_id"]
            retrieved_sku_ids.append(sku_id)

            bench_res = self.mcp.call_tool(
                "get_price_benchmark",
                {"sku_id": sku_id, "quoted_unit_price": item.unit_price, "quantity": item.quantity},
            )
            bench = bench_res.result or {}
            benchmark_price = float(bench.get("benchmark_price", 0.0))
            variance_pct = float(bench.get("variance_pct", 0.0))
            tolerance_pct = float(bench.get("tolerance_pct", 8.0))
            min_order_qty = int(bench.get("min_order_qty", 1))
            max_lead_days = int(bench.get("max_lead_time_days", 14))

            findings: list[str] = []
            citations: list[str] = [sku_id]
            line_risk: RiskLevel = "LOW"

            if variance_pct > 15.0:
                line_risk = _max_risk(line_risk, "HIGH")
                findings.append(f"单价较基准价 {benchmark_price} 元溢价 {variance_pct:.1f}% (>15%红线)[POL-02]")
                citations.append("POL-02")
            elif variance_pct > tolerance_pct:
                line_risk = _max_risk(line_risk, "MEDIUM")
                findings.append(
                    f"单价较基准价 {benchmark_price} 元偏高 {variance_pct:.1f}% (超容差 {tolerance_pct:.0f}%)[POL-01]"
                )
                citations.append("POL-01")

            if item.lead_time_days > max(18, max_lead_days):
                line_risk = _max_risk(line_risk, "MEDIUM")
                findings.append(
                    f"交期 {item.lead_time_days} 天超出标准上限 {max_lead_days} 天[POL-05]"
                )
                citations.append("POL-05")

            if item.quantity < min_order_qty:
                line_risk = _max_risk(line_risk, "MEDIUM")
                findings.append(f"采购数量 {item.quantity:g} 低于标准 MOQ {min_order_qty}[POL-06]")
                citations.append("POL-06")

            if item.self_healed_notes:
                findings.append(f"输入格式已自动清洗自愈: {'; '.join(item.self_healed_notes)}[POL-12]")
                citations.append("POL-12")

            if not findings:
                findings.append("价格、交期与起订量均在标准基准范围内")

            matched_lines.append(
                MatchedQuoteLine(
                    line_no=item.line_no,
                    raw_name=item.raw_name,
                    raw_spec=item.raw_spec,
                    quantity=item.quantity,
                    unit=item.unit,
                    quoted_unit_price=item.unit_price,
                    matched_sku_id=sku_id,
                    matched_sku_name=top_hit["title"],
                    benchmark_price=benchmark_price,
                    variance_pct=variance_pct,
                    match_confidence=float(res_data.get("max_relevance", 0.5)),
                    empty_recall=False,
                    risk_level=line_risk,
                    source_anchor=item.source_anchor,
                    findings=findings,
                    citations=citations,
                )
            )
            raw_ctx_blocks.append(
                f"Line {item.line_no} ({item.raw_name} / {item.raw_spec}) -> Top3 Candidates: "
                + "; ".join(
                    f"{h['item_id']} {h['title']} ({h['content']}) [bm25={h['bm25_score']}, vec={h['vector_score']}, rrf={h['rrf_score']}]"
                    for h in hits
                )
                + f" | Quoted={item.unit_price}, Bench={benchmark_price}, Var={variance_pct:.1f}%, Lead={item.lead_time_days}d"
            )
            compact_ctx_blocks.append(
                f"L{item.line_no}:{sku_id} q={item.quantity:g} p={item.unit_price}(b={benchmark_price},{variance_pct:+.1f}%) lead={item.lead_time_days}d"
            )

        # Also retrieve top compliance rules for header-level context
        policy_query = f"{extracted.payment_terms} {extracted.currency} 质保 {extracted.warranty_months}个月 溢价 交期 空召回"
        pol_res = self.mcp.call_tool(
            "search_compliance_policy", {"query": policy_query, "mode": mode, "top_k": 8}
        )
        pol_hits = (pol_res.result or {}).get("hits") or []
        all_rules = self.store.list_rules()
        retrieved_rule_ids = sorted({r.rule_id for r in all_rules} | {h["item_id"] for h in pol_hits})
        for h in pol_hits:
            raw_ctx_blocks.append(f"[{h['item_id']}] {h['title']}: {h['content']}")
        compact_ctx_blocks.append("Policies:" + ",".join(h["item_id"] for h in pol_hits[:6]))

        raw_context_text = "\n".join(raw_ctx_blocks)
        compressed_context_text = "\n".join(compact_ctx_blocks)[: self.context_compress_max_chars]

        latency = (time.perf_counter() - t0) * 1000.0
        self.broker.record_span(
            run_id=run_id,
            node_name="match_and_retrieve",
            status="ok",
            latency_ms=latency,
            detail={
                "mode": mode,
                "matched_count": sum(1 for m in matched_lines if not m.empty_recall),
                "empty_recall_count": sum(1 for m in matched_lines if m.empty_recall),
                "raw_context_chars": len(raw_context_text),
                "compressed_context_chars": len(compressed_context_text),
            },
        )
        return {
            "matched_lines": matched_lines,
            "retrieved_sku_ids": retrieved_sku_ids,
            "retrieved_rule_ids": retrieved_rule_ids,
            "raw_context_text": raw_context_text,
            "compressed_context_text": compressed_context_text,
        }

    async def _node_audit_and_score(self, state: QuoteAuditState) -> QuoteAuditState:
        t0 = time.perf_counter()
        run_id = state["run_id"]
        self.broker.emit_event(run_id, "node_start", {"node": "audit_and_score"})

        extracted = state["extracted_quote"]
        matched_lines = state["matched_lines"]
        compress = state.get("compress_context", True)
        context_for_llm = (
            state["compressed_context_text"] if compress else state["raw_context_text"]
        )
        tokens_raw_est = estimate_tokens(state["raw_context_text"]) + 180

        violations: list[ComplianceViolation] = []
        overall_risk: RiskLevel = "LOW"

        # Header-level deterministic policy audits
        if extracted.supplier_name in BLACKLISTED_SUPPLIERS:
            overall_risk = _max_risk(overall_risk, "CRITICAL")
            violations.append(
                ComplianceViolation(
                    rule_id="POL-10",
                    title="黑名单与异常关联供应商拦截",
                    severity="CRITICAL",
                    detail=f"供应商「{extracted.supplier_name}」命中风控黑名单，禁止生成采购单。",
                )
            )

        m_prepay = re.search(r"预付\s*(\d+(?:\.\d+)?)\s*%", extracted.payment_terms)
        if m_prepay and float(m_prepay.group(1)) > 30.0:
            overall_risk = _max_risk(overall_risk, "HIGH")
            violations.append(
                ComplianceViolation(
                    rule_id="POL-03",
                    title="预付款比例上限限制（<=30%）",
                    severity="HIGH",
                    detail=f"付款条款「{extracted.payment_terms}」预付比例超过 30% 红线。",
                )
            )

        if extracted.currency != "CNY":
            overall_risk = _max_risk(overall_risk, "MEDIUM")
            violations.append(
                ComplianceViolation(
                    rule_id="POL-08",
                    title="结算币种规范（默认 CNY 含税）",
                    severity="MEDIUM",
                    detail=f"检测到非 CNY 结算币种（{extracted.currency}），需走外汇锁汇复核。",
                )
            )

        if extracted.warranty_months < 12:
            overall_risk = _max_risk(overall_risk, "MEDIUM")
            violations.append(
                ComplianceViolation(
                    rule_id="POL-09",
                    title="机电与控制设备质保期底线（>=12个月）",
                    severity="MEDIUM",
                    detail=f"质保期仅 {extracted.warranty_months} 个月，低于 12 个月标准底线。",
                )
            )

        if extracted.parse_warnings:
            overall_risk = _max_risk(overall_risk, "MEDIUM")
            violations.append(
                ComplianceViolation(
                    rule_id="POL-12",
                    title="参数畸形文本清洗与强制结构化校验",
                    severity="MEDIUM",
                    detail="; ".join(extracted.parse_warnings),
                )
            )

        # Line-level violations
        total_quoted = 0.0
        total_bench = 0.0
        for line in matched_lines:
            overall_risk = _max_risk(overall_risk, line.risk_level)
            line_amt = line.quoted_unit_price * line.quantity
            total_quoted += line_amt
            total_bench += (line.benchmark_price if line.benchmark_price else line.quoted_unit_price) * line.quantity

            if line.empty_recall:
                violations.append(
                    ComplianceViolation(
                        rule_id="POL-07",
                        title="未入库物料（空召回）保守人工建档",
                        severity="HIGH",
                        detail=f"第 {line.line_no} 行「{line.raw_name}」在标准库无匹配，已拒绝强行近似映射。",
                        line_no=line.line_no,
                    )
                )
            elif line.variance_pct is not None:
                if line.variance_pct > 15.0:
                    violations.append(
                        ComplianceViolation(
                            rule_id="POL-02",
                            title="单品报价严重超标红线（>15%）",
                            severity="HIGH",
                            detail=f"第 {line.line_no} 行「{line.raw_name}」溢价 {line.variance_pct:.1f}%（基准 {line.benchmark_price}）。",
                            line_no=line.line_no,
                        )
                    )
                elif "POL-01" in line.citations:
                    violations.append(
                        ComplianceViolation(
                            rule_id="POL-01",
                            title="单品报价溢价警戒线（>8%）",
                            severity="MEDIUM",
                            detail=f"第 {line.line_no} 行「{line.raw_name}」溢价 {line.variance_pct:.1f}%，建议议价。",
                            line_no=line.line_no,
                        )
                    )
            if "POL-05" in line.citations:
                violations.append(
                    ComplianceViolation(
                        rule_id="POL-05",
                        title="标准物料交期上限",
                        severity="MEDIUM",
                        detail=f"第 {line.line_no} 行「{line.raw_name}」交期偏长。",
                        line_no=line.line_no,
                    )
                )
            if "POL-06" in line.citations:
                violations.append(
                    ComplianceViolation(
                        rule_id="POL-06",
                        title="最小起订量（MOQ）与数量有效性校验",
                        severity="MEDIUM",
                        detail=f"第 {line.line_no} 行数量 {line.quantity:g} 低于建议 MOQ。",
                        line_no=line.line_no,
                    )
                )

        savings_potential = max(0.0, total_quoted - total_bench)
        violation_ids = sorted({v.rule_id for v in violations} | {"POL-04"})
        summary, in_tok, out_tok, provider = await self.llm.synthesize_audit_summary(
            supplier_name=extracted.supplier_name,
            quote_no=extracted.quote_no,
            context_text=context_for_llm,
            overall_risk=overall_risk,
            violation_ids=violation_ids,
            matched_count=sum(1 for m in matched_lines if not m.empty_recall),
            empty_recall_count=sum(1 for m in matched_lines if m.empty_recall),
            savings_potential=savings_potential,
        )

        recommended = (
            "BLOCK_OR_RENEGOTIATE"
            if overall_risk in {"HIGH", "CRITICAL"}
            else ("CONDITIONAL_REVIEW" if overall_risk == "MEDIUM" else "APPROVE_RECOMMENDED")
        )

        report = AuditReport(
            overall_risk=overall_risk,
            recommended_action=recommended,  # type: ignore[arg-type]
            total_quoted_amount=round(total_quoted, 2),
            total_benchmark_amount=round(total_bench, 2),
            total_savings_potential=round(savings_potential, 2),
            summary=summary,
            matched_lines=matched_lines,
            violations=violations,
        )
        latency = (time.perf_counter() - t0) * 1000.0
        self.broker.record_span(
            run_id=run_id,
            node_name="audit_and_score",
            status="ok",
            latency_ms=latency,
            input_tokens=in_tok,
            output_tokens=out_tok,
            detail={
                "provider": provider,
                "overall_risk": overall_risk,
                "violation_count": len(violations),
                "compress_context": compress,
                "tokens_raw_estimate": tokens_raw_est,
                "tokens_actual": in_tok,
            },
        )
        return {
            "violations": violations,
            "overall_risk": overall_risk,
            "summary_raw": summary,
            "audit_report": report,
            "tokens_raw_estimate": tokens_raw_est,
            "tokens_compressed_actual": in_tok,
        }

    async def _node_verify_citations(self, state: QuoteAuditState) -> QuoteAuditState:
        """Deterministic citation bounds guard: verify every [POL-xx]/[STD-SKU-xxxx] exists."""
        t0 = time.perf_counter()
        run_id = state["run_id"]
        self.broker.emit_event(run_id, "node_start", {"node": "verify_citations"})

        report = state["audit_report"]
        valid_ids = set(state.get("retrieved_rule_ids", [])) | set(state.get("retrieved_sku_ids", []))
        found_refs = re.findall(r"\[(POL-\d+|STD-SKU-\d+)\]", report.summary)

        verified: list[str] = []
        stripped: list[str] = []
        cleaned_summary = report.summary

        for ref in found_refs:
            if ref in valid_ids:
                if ref not in verified:
                    verified.append(ref)
            else:
                if ref not in stripped:
                    stripped.append(ref)
                cleaned_summary = cleaned_summary.replace(f"[{ref}]", "[无效引用已拦截]")

        empty_items = [m.line_no for m in report.matched_lines if m.empty_recall]
        report.summary = cleaned_summary
        report.verified_citations = verified
        report.stripped_invalid_citations = stripped
        report.empty_recall_items = empty_items

        latency = (time.perf_counter() - t0) * 1000.0
        self.broker.record_span(
            run_id=run_id,
            node_name="verify_citations",
            status="ok",
            latency_ms=latency,
            detail={
                "verified_citations": verified,
                "stripped_invalid_citations": stripped,
                "empty_recall_items": empty_items,
            },
        )
        return {"audit_report": report}

    async def _node_prepare_hitl_approval(self, state: QuoteAuditState) -> QuoteAuditState:
        """Call MCP writeback proposal tool to build SHA-256 locked HITL payload."""
        t0 = time.perf_counter()
        run_id = state["run_id"]
        self.broker.emit_event(run_id, "node_start", {"node": "prepare_hitl_approval"})

        extracted = state["extracted_quote"]
        report = state["audit_report"]
        line_payload = [
            {
                "line_no": m.line_no,
                "sku_id": m.matched_sku_id or "UNMAPPED_PENDING",
                "raw_name": m.raw_name,
                "quantity": m.quantity,
                "unit_price": m.quoted_unit_price,
                "risk_level": m.risk_level,
            }
            for m in report.matched_lines
        ]

        mcp_res = self.mcp.call_tool(
            "propose_erp_po_writeback",
            {
                "run_id": run_id,
                "supplier_name": extracted.supplier_name,
                "quote_no": extracted.quote_no,
                "total_amount": report.total_quoted_amount,
                "risk_level": report.overall_risk,
                "line_items": line_payload
                or [{"line_no": 1, "sku_id": "EMPTY", "raw_name": "空单据", "quantity": 1, "unit_price": 0}],
            },
        )
        res = mcp_res.result or {}
        proposal = ApprovalProposal(
            proposal_id=res["proposal_id"],
            run_id=run_id,
            idempotency_key=res["idempotency_key"],
            payload_hash=res["payload_hash"],
            status="PENDING_APPROVAL",
            supplier_name=extracted.supplier_name,
            quote_no=extracted.quote_no,
            total_amount=report.total_quoted_amount,
            risk_level=report.overall_risk,
            erp_payload=res["erp_payload"],
        )
        saved = self.store.save_proposal(proposal)

        latency = (time.perf_counter() - t0) * 1000.0
        self.broker.record_span(
            run_id=run_id,
            node_name="prepare_hitl_approval",
            status="ok",
            latency_ms=latency,
            detail={
                "proposal_id": saved.proposal_id,
                "payload_hash": saved.payload_hash[:16] + "...",
                "idempotency_key": saved.idempotency_key,
            },
        )
        self.broker.emit_event(run_id, "approval_required", saved.model_dump())
        return {"proposal": saved}

    async def execute_run(
        self,
        run_id: str,
        filename: str,
        retrieval_mode: RetrievalMode = "hybrid",
        compress_context: bool = True,
        raw_bytes: bytes | None = None,
        raw_text: str | None = None,
    ) -> AgentRunRecord:
        t0 = time.perf_counter()
        run = AgentRunRecord(
            run_id=run_id,
            status="running",
            source_name=filename,
            retrieval_mode=retrieval_mode,
            compress_context=compress_context,
        )
        self.store.save_run(run)

        try:
            final_state = await self._graph.ainvoke(
                {
                    "run_id": run_id,
                    "raw_bytes": raw_bytes,
                    "raw_text": raw_text,
                    "filename": filename,
                    "retrieval_mode": retrieval_mode,
                    "compress_context": compress_context,
                    "start_ts": t0,
                }
            )
            total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            raw_tok = int(final_state.get("tokens_raw_estimate", 0))
            actual_tok = int(final_state.get("tokens_compressed_actual", 0))
            saved_pct = (
                round(max(0.0, (raw_tok - actual_tok) / raw_tok * 100.0), 1)
                if raw_tok > 0
                else 0.0
            )
            proposal: ApprovalProposal = final_state["proposal"]
            run.status = "awaiting_approval"
            run.extracted_quote = final_state["extracted_quote"]
            run.audit_report = final_state["audit_report"]
            run.proposal_id = proposal.proposal_id
            run.tokens_raw_estimate = raw_tok
            run.tokens_compressed_actual = actual_tok
            run.tokens_saved_pct = saved_pct
            run.total_latency_ms = total_ms
            self.store.save_run(run)
            self.broker.emit_event(
                run_id,
                "done",
                {"run_id": run_id, "status": run.status, "proposal_id": run.proposal_id},
            )
            return run
        except Exception as exc:
            run.status = "failed"
            run.error_message = str(exc)
            run.total_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self.store.save_run(run)
            self.broker.emit_event(run_id, "error", {"run_id": run_id, "error": str(exc)})
            return run
