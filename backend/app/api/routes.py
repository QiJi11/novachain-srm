"""FastAPI v1 endpoints for QuoteFlow AI."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse

from app.agent.task_queue import BoundedQuoteTaskQueue
from app.agent.workflow import QuoteAuditWorkflow
from app.config import Settings
from app.eval.runner import run_ablation_eval
from app.mcp.tools import McpToolRegistry
from app.observability.tracer import RunObservabilityBroker
from app.retrieval.hybrid_retriever import HybridRetriever
from app.schemas import (
    AgentRunCreateRequest,
    AgentRunRecord,
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ApprovalProposal,
    ErpPurchaseOrder,
    McpCallRequest,
    McpCallResponse,
    RetrievalMode,
    SearchPlaygroundRequest,
)
from app.storage.redis_cache import CacheAndRateLimiter
from app.storage.seed_data import DEMO_QUOTES


def build_router(
    settings: Settings,
    store: Any,
    cache: CacheAndRateLimiter,
    retriever: HybridRetriever,
    mcp_registry: McpToolRegistry,
    broker: RunObservabilityBroker,
    workflow: QuoteAuditWorkflow,
    task_queue: BoundedQuoteTaskQueue | None = None,
) -> APIRouter:
    router = APIRouter(prefix=settings.api_prefix)
    queue = task_queue or BoundedQuoteTaskQueue()

    def _enforce_rate_limit(request: Request) -> None:
        client_ip = request.client.host if request.client else "local"
        allowed, _ = cache.allow_request(client_ip, limit=settings.rate_limit_per_min, window_sec=60)
        if not allowed:
            raise HTTPException(status_code=429, detail="请求过于频繁，已触发滑动窗口限流保护")

    @router.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": settings.app_name,
            "version": settings.app_version,
            "storage_backend": store.backend_name,
            "cache_backend": cache.backend_type,
            "llm_mode": settings.llm_mode,
            "sku_count": len(store.list_skus()),
            "policy_count": len(store.list_rules()),
            "erp_po_count": store.count_erp_orders(),
            "queue_metrics": queue.metrics(),
        }

    @router.get("/demos")
    def list_demos() -> list[dict[str, str]]:
        return list(DEMO_QUOTES.values())

    @router.post("/runs", response_model=AgentRunRecord)
    async def create_run_json(
        payload: AgentRunCreateRequest,
        request: Request,
        background_tasks: BackgroundTasks,
    ) -> AgentRunRecord:
        _enforce_rate_limit(request)
        if payload.demo_id:
            demo = DEMO_QUOTES.get(payload.demo_id)
            if not demo:
                raise HTTPException(status_code=404, detail=f"未知示例场景: {payload.demo_id}")
            raw_text = demo["raw_text"]
            filename = demo["filename"]
        elif payload.raw_text:
            raw_text = payload.raw_text
            filename = payload.filename
        else:
            raise HTTPException(status_code=400, detail="请提供 demo_id 或 raw_text")

        if not queue.try_reserve_slot():
            raise HTTPException(status_code=503, detail="异步核审队列已满，请稍后重试")

        run_id = f"run-{uuid.uuid4().hex[:10]}"
        record = AgentRunRecord(
            run_id=run_id,
            status="queued",
            source_name=filename,
            retrieval_mode=payload.retrieval_mode,
            compress_context=payload.compress_context,
        )
        store.save_run(record)
        background_tasks.add_task(
            queue.run_reserved,
            workflow.execute_run,
            run_id=run_id,
            filename=filename,
            retrieval_mode=payload.retrieval_mode,
            compress_context=payload.compress_context,
            raw_text=raw_text,
        )
        return record

    @router.post("/runs/upload", response_model=AgentRunRecord)
    async def create_run_upload(
        request: Request,
        background_tasks: BackgroundTasks,
        file: UploadFile = File(...),
        retrieval_mode: RetrievalMode = Form("hybrid"),
        compress_context: bool = Form(True),
    ) -> AgentRunRecord:
        _enforce_rate_limit(request)
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="上传文件为空")
        if len(raw_bytes) > 10 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="文件体积超过 10MB 上限")
        if not queue.try_reserve_slot():
            raise HTTPException(status_code=503, detail="异步核审队列已满，请稍后重试")

        filename = file.filename or "uploaded_quote.md"
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        record = AgentRunRecord(
            run_id=run_id,
            status="queued",
            source_name=filename,
            retrieval_mode=retrieval_mode,
            compress_context=compress_context,
        )
        store.save_run(record)
        background_tasks.add_task(
            queue.run_reserved,
            workflow.execute_run,
            run_id=run_id,
            filename=filename,
            retrieval_mode=retrieval_mode,
            compress_context=compress_context,
            raw_bytes=raw_bytes,
        )
        return record

    @router.get("/runs", response_model=list[AgentRunRecord])
    def list_runs(limit: int = 20) -> list[AgentRunRecord]:
        return store.list_runs(limit=limit)

    @router.get("/runs/{run_id}", response_model=AgentRunRecord)
    def get_run(run_id: str) -> AgentRunRecord:
        run = store.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail=f"未找到任务 {run_id}")
        return run

    @router.get("/runs/{run_id}/stream")
    async def stream_run(run_id: str) -> StreamingResponse:
        run = store.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail=f"未找到任务 {run_id}")

        async def event_generator():
            sent_span_ids: set[str] = set()
            existing_spans = store.list_trace_spans(run_id=run_id)
            for sp in existing_spans:
                sent_span_ids.add(sp.span_id)
                yield f"event: span\ndata: {json.dumps(sp.model_dump(), ensure_ascii=False)}\n\n"

            latest = store.get_run(run_id)
            if latest and latest.status in {"awaiting_approval", "completed", "failed"}:
                if latest.proposal_id:
                    prop = store.get_proposal(latest.proposal_id)
                    if prop:
                        yield f"event: approval_required\ndata: {json.dumps(prop.model_dump(), ensure_ascii=False)}\n\n"
                yield f"event: done\ndata: {json.dumps({'run_id': run_id, 'status': latest.status, 'proposal_id': latest.proposal_id}, ensure_ascii=False)}\n\n"
                return

            q = broker.subscribe(run_id)
            try:
                for _ in range(120):
                    try:
                        frame = await asyncio.wait_for(q.get(), timeout=0.5)
                        yield frame
                        if frame.startswith("event: done") or frame.startswith("event: error"):
                            break
                    except asyncio.TimeoutError:
                        cur = store.get_run(run_id)
                        if cur and cur.status in {"awaiting_approval", "completed", "failed"}:
                            for sp in store.list_trace_spans(run_id=run_id):
                                if sp.span_id not in sent_span_ids:
                                    sent_span_ids.add(sp.span_id)
                                    yield f"event: span\ndata: {json.dumps(sp.model_dump(), ensure_ascii=False)}\n\n"
                            if cur.proposal_id:
                                prop = store.get_proposal(cur.proposal_id)
                                if prop:
                                    yield f"event: approval_required\ndata: {json.dumps(prop.model_dump(), ensure_ascii=False)}\n\n"
                            yield f"event: done\ndata: {json.dumps({'run_id': run_id, 'status': cur.status, 'proposal_id': cur.proposal_id}, ensure_ascii=False)}\n\n"
                            break
            finally:
                broker.unsubscribe(run_id, q)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @router.get("/approvals", response_model=list[ApprovalProposal])
    def list_approvals(limit: int = 20) -> list[ApprovalProposal]:
        return store.list_proposals(limit=limit)

    @router.get("/approvals/{proposal_id}", response_model=ApprovalProposal)
    def get_approval(proposal_id: str) -> ApprovalProposal:
        prop = store.get_proposal(proposal_id)
        if not prop:
            raise HTTPException(status_code=404, detail=f"未找到审批单 {proposal_id}")
        return prop

    @router.post("/approvals/{proposal_id}/decision", response_model=ApprovalDecisionResponse)
    def decide_approval(proposal_id: str, body: ApprovalDecisionRequest) -> ApprovalDecisionResponse:
        try:
            proposal, replay, message = store.commit_proposal_decision(
                proposal_id=proposal_id,
                decision=body.decision,
                expected_payload_hash=body.expected_payload_hash,
                reviewer=body.reviewer,
                note=body.note,
            )
            return ApprovalDecisionResponse(
                proposal=proposal,
                idempotent_replay=replay,
                message=message,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            code = str(exc)
            if code == "PAYLOAD_HASH_MISMATCH":
                raise HTTPException(
                    status_code=409,
                    detail="SHA-256 payload_hash 不匹配，疑似载荷篡改或版本过期，已拒绝写库",
                ) from exc
            raise HTTPException(status_code=409, detail=f"审批状态冲突: {code}") from exc

    @router.get("/orders", response_model=list[ErpPurchaseOrder])
    def list_orders(limit: int = 50) -> list[ErpPurchaseOrder]:
        return store.list_erp_orders(limit=limit)

    @router.get("/dashboard")
    def get_dashboard() -> dict[str, Any]:
        runs = store.list_runs(limit=100)
        proposals = store.list_proposals(limit=100)
        orders = store.list_erp_orders(limit=100)
        pending = [p for p in proposals if p.status == "PENDING_APPROVAL"]
        rejected = [p for p in proposals if p.status == "REJECTED"]
        high_risk_pending = [
            p for p in pending if p.risk_level in {"HIGH", "CRITICAL"}
        ]
        savings_total = sum(
            (r.audit_report.total_savings_potential if r.audit_report else 0.0)
            for r in runs
        )
        return {
            "pending_review_count": len(pending),
            "high_risk_pending_count": len(high_risk_pending),
            "approved_po_count": len(orders),
            "rejected_count": len(rejected),
            "total_po_amount": round(sum(o.total_amount for o in orders), 2),
            "potential_savings_total": round(savings_total, 2),
            "sku_count": len(store.list_skus()),
            "policy_count": len(store.list_rules()),
        }

    @router.get("/catalog")
    def list_catalog():
        return store.list_skus()

    @router.get("/policies")
    def list_policies():
        return store.list_rules()

    @router.post("/search/playground")
    def search_playground(body: SearchPlaygroundRequest) -> dict[str, Any]:
        cache_key = f"pg:{body.target}:{body.top_k}:{body.query}"
        cached = cache.get_json(cache_key)
        if cached is not None:
            return {**cached, "cache_hit": True}

        fn = retriever.search_skus if body.target == "sku" else retriever.search_policies
        result = {
            "query": body.query,
            "target": body.target,
            "cache_hit": False,
            "bm25": fn(body.query, mode="bm25", top_k=body.top_k).model_dump(),
            "vector": fn(body.query, mode="vector", top_k=body.top_k).model_dump(),
            "hybrid": fn(body.query, mode="hybrid", top_k=body.top_k).model_dump(),
        }
        cache.set_json(cache_key, result, ttl_sec=120)
        return result

    @router.get("/mcp/tools")
    def list_mcp_tools():
        return mcp_registry.list_tools()

    @router.post("/mcp/call", response_model=McpCallResponse)
    def call_mcp_tool(body: McpCallRequest) -> McpCallResponse:
        return mcp_registry.call_tool(body.tool_name, body.arguments)

    @router.get("/traces")
    def list_traces(run_id: str | None = None, limit: int = 80):
        return store.list_trace_spans(run_id=run_id, limit=limit)

    @router.post("/eval/run")
    def trigger_eval():
        report = run_ablation_eval(retriever)
        store.save_eval_report(report)
        return report

    @router.get("/eval/latest")
    def get_latest_eval():
        latest = store.get_latest_eval_report()
        if latest is None:
            latest = run_ablation_eval(retriever)
            store.save_eval_report(latest)
        return latest

    return router
