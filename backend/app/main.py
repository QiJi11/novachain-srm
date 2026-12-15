"""FastAPI application factory and static frontend hosting."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agent.task_queue import BoundedQuoteTaskQueue
from app.agent.workflow import QuoteAuditWorkflow
from app.api.routes import build_router
from app.config import PROJECT_ROOT, Settings, get_settings
from app.llm.client import LLMClient
from app.mcp.tools import McpToolRegistry
from app.observability.tracer import RunObservabilityBroker
from app.retrieval.hybrid_retriever import HybridRetriever
from app.storage.postgres_store import PostgresStore
from app.storage.redis_cache import CacheAndRateLimiter
from app.storage.seed_data import INITIAL_ENTERPRISE_SEED_QUOTES
from app.storage.sqlite_store import SQLiteStore


async def _seed_initial_enterprise_records(store, workflow: QuoteAuditWorkflow) -> None:
    """Populate realistic enterprise quotes and ERP purchase orders on clean startup."""
    for item in INITIAL_ENTERPRISE_SEED_QUOTES:
        run = await workflow.execute_run(
            run_id=item["run_id"],
            filename=item["filename"],
            retrieval_mode="hybrid",
            compress_context=True,
            raw_text=item["raw_text"],
        )
        if run.proposal_id and item["decision"] in {"approve", "reject"}:
            prop = store.get_proposal(run.proposal_id)
            if prop:
                store.commit_proposal_decision(
                    proposal_id=prop.proposal_id,
                    decision=item["decision"],
                    expected_payload_hash=prop.payload_hash,
                    reviewer=item["reviewer"],
                    note=item["note"],
                )


def create_app(custom_settings: Settings | None = None) -> FastAPI:
    """Create configured FastAPI app with SQLite/Postgres, Redis/Memory cache, MCP, and LangGraph."""
    settings = custom_settings or get_settings()

    if settings.storage_backend == "postgres":
        store = PostgresStore(settings.postgres_dsn)
    else:
        store = SQLiteStore(settings.sqlite_path)

    cache = CacheAndRateLimiter(settings.redis_url, default_ttl_sec=settings.cache_ttl_sec)
    retriever = HybridRetriever(
        skus=store.list_skus(),
        rules=store.list_rules(),
        empty_recall_threshold=settings.empty_recall_threshold,
    )
    mcp_registry = McpToolRegistry(store=store, retriever=retriever)
    llm_client = LLMClient(
        mode=settings.llm_mode,
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        model=settings.openai_model,
        fallback_endpoints=settings.openai_fallback_endpoints,
        timeout_sec=settings.step_timeout_sec,
    )
    broker = RunObservabilityBroker(store=store)
    workflow = QuoteAuditWorkflow(
        store=store,
        retriever=retriever,
        mcp_registry=mcp_registry,
        llm_client=llm_client,
        broker=broker,
        context_compress_max_chars=settings.context_compress_max_chars,
    )
    task_queue = BoundedQuoteTaskQueue(max_concurrency=8, max_pending=64)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if settings.seed_demo_records and not store.list_runs(limit=1):
            await _seed_initial_enterprise_records(store, workflow)
        yield

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Enterprise Supply-Chain Quote Audit & Evaluation Multi-Agent Platform",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(
        build_router(
            settings=settings,
            store=store,
            cache=cache,
            retriever=retriever,
            mcp_registry=mcp_registry,
            broker=broker,
            workflow=workflow,
            task_queue=task_queue,
        )
    )

    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend_assets")

        @app.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
