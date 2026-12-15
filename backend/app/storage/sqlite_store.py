"""SQLite storage backend with WAL mode and strict HITL idempotency."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from app.schemas import (
    AgentRunRecord,
    ApprovalProposal,
    AuditReport,
    ComplianceRule,
    ErpPurchaseOrder,
    EvalReport,
    ExtractedQuote,
    SkuCatalogItem,
    TraceSpan,
    utc_now_iso,
)
from app.storage.seed_data import COMPLIANCE_RULES, SKU_CATALOG


class SQLiteStore:
    """Thread-safe SQLite store for local zero-dependency execution and tests."""

    backend_name = "sqlite"

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()
        self._seed_defaults()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sku_catalog (
                    sku_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    spec TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    benchmark_price REAL NOT NULL,
                    tolerance_pct REAL NOT NULL,
                    min_order_qty INTEGER NOT NULL,
                    max_lead_time_days INTEGER NOT NULL,
                    aliases_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS compliance_rules (
                    rule_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    description TEXT NOT NULL,
                    threshold_value TEXT NOT NULL,
                    keywords_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS agent_runs (
                    run_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    source_name TEXT NOT NULL,
                    retrieval_mode TEXT NOT NULL,
                    compress_context INTEGER NOT NULL,
                    tokens_raw_estimate INTEGER NOT NULL DEFAULT 0,
                    tokens_compressed_actual INTEGER NOT NULL DEFAULT 0,
                    tokens_saved_pct REAL NOT NULL DEFAULT 0.0,
                    total_latency_ms REAL NOT NULL DEFAULT 0.0,
                    extracted_quote_json TEXT,
                    audit_report_json TEXT,
                    proposal_id TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approval_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    payload_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    supplier_name TEXT NOT NULL,
                    quote_no TEXT NOT NULL,
                    total_amount REAL NOT NULL,
                    risk_level TEXT NOT NULL,
                    erp_payload_json TEXT NOT NULL,
                    erp_po_number TEXT,
                    reviewer_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    decided_at TEXT
                );

                CREATE TABLE IF NOT EXISTS erp_purchase_orders (
                    erp_po_number TEXT PRIMARY KEY,
                    proposal_id TEXT NOT NULL UNIQUE,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    payload_hash TEXT NOT NULL,
                    supplier_name TEXT NOT NULL,
                    total_amount REAL NOT NULL,
                    approved_by TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trace_spans (
                    span_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    node_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    latency_ms REAL NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    cost_cny REAL NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS eval_runs (
                    eval_id TEXT PRIMARY KEY,
                    dataset_size INTEGER NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_defaults(self) -> None:
        with self._lock, self._connect() as conn:
            for item in SKU_CATALOG:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO sku_catalog
                    (sku_id, name, category, spec, unit, benchmark_price, tolerance_pct,
                     min_order_qty, max_lead_time_days, aliases_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.sku_id,
                        item.name,
                        item.category,
                        item.spec,
                        item.unit,
                        item.benchmark_price,
                        item.tolerance_pct,
                        item.min_order_qty,
                        item.max_lead_time_days,
                        json.dumps(item.aliases, ensure_ascii=False),
                    ),
                )
            for rule in COMPLIANCE_RULES:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO compliance_rules
                    (rule_id, title, category, severity, description, threshold_value, keywords_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rule.rule_id,
                        rule.title,
                        rule.category,
                        rule.severity,
                        rule.description,
                        rule.threshold_value,
                        json.dumps(rule.keywords, ensure_ascii=False),
                    ),
                )

    def list_skus(self) -> list[SkuCatalogItem]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM sku_catalog ORDER BY sku_id").fetchall()
        return [
            SkuCatalogItem(
                sku_id=r["sku_id"],
                name=r["name"],
                category=r["category"],
                spec=r["spec"],
                unit=r["unit"],
                benchmark_price=float(r["benchmark_price"]),
                tolerance_pct=float(r["tolerance_pct"]),
                min_order_qty=int(r["min_order_qty"]),
                max_lead_time_days=int(r["max_lead_time_days"]),
                aliases=json.loads(r["aliases_json"]),
            )
            for r in rows
        ]

    def list_rules(self) -> list[ComplianceRule]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM compliance_rules ORDER BY rule_id").fetchall()
        return [
            ComplianceRule(
                rule_id=r["rule_id"],
                title=r["title"],
                category=r["category"],
                severity=r["severity"],
                description=r["description"],
                threshold_value=r["threshold_value"],
                keywords=json.loads(r["keywords_json"]),
            )
            for r in rows
        ]

    def save_run(self, run: AgentRunRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO agent_runs
                (run_id, status, source_name, retrieval_mode, compress_context,
                 tokens_raw_estimate, tokens_compressed_actual, tokens_saved_pct,
                 total_latency_ms, extracted_quote_json, audit_report_json,
                 proposal_id, error_message, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.status,
                    run.source_name,
                    run.retrieval_mode,
                    1 if run.compress_context else 0,
                    run.tokens_raw_estimate,
                    run.tokens_compressed_actual,
                    run.tokens_saved_pct,
                    run.total_latency_ms,
                    run.extracted_quote.model_dump_json() if run.extracted_quote else None,
                    run.audit_report.model_dump_json() if run.audit_report else None,
                    run.proposal_id,
                    run.error_message,
                    run.created_at,
                    utc_now_iso(),
                ),
            )

    def _row_to_run(self, r: sqlite3.Row) -> AgentRunRecord:
        return AgentRunRecord(
            run_id=r["run_id"],
            status=r["status"],
            source_name=r["source_name"],
            retrieval_mode=r["retrieval_mode"],
            compress_context=bool(r["compress_context"]),
            tokens_raw_estimate=int(r["tokens_raw_estimate"]),
            tokens_compressed_actual=int(r["tokens_compressed_actual"]),
            tokens_saved_pct=float(r["tokens_saved_pct"]),
            total_latency_ms=float(r["total_latency_ms"]),
            extracted_quote=ExtractedQuote.model_validate_json(r["extracted_quote_json"])
            if r["extracted_quote_json"]
            else None,
            audit_report=AuditReport.model_validate_json(r["audit_report_json"])
            if r["audit_report_json"]
            else None,
            proposal_id=r["proposal_id"],
            error_message=r["error_message"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    def get_run(self, run_id: str) -> AgentRunRecord | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE run_id = ?", (run_id,)).fetchone()
        return self._row_to_run(row) if row else None

    def list_runs(self, limit: int = 30) -> list[AgentRunRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_run(r) for r in rows]

    def add_trace_span(self, span: TraceSpan) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO trace_spans
                (span_id, run_id, node_name, status, latency_ms, input_tokens,
                 output_tokens, cost_cny, detail_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    span.span_id,
                    span.run_id,
                    span.node_name,
                    span.status,
                    span.latency_ms,
                    span.input_tokens,
                    span.output_tokens,
                    span.cost_cny,
                    json.dumps(span.detail, ensure_ascii=False),
                    span.created_at,
                ),
            )

    def list_trace_spans(self, run_id: str | None = None, limit: int = 100) -> list[TraceSpan]:
        with self._lock, self._connect() as conn:
            if run_id:
                rows = conn.execute(
                    "SELECT * FROM trace_spans WHERE run_id = ? ORDER BY created_at ASC",
                    (run_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM trace_spans ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [
            TraceSpan(
                span_id=r["span_id"],
                run_id=r["run_id"],
                node_name=r["node_name"],
                status=r["status"],
                latency_ms=float(r["latency_ms"]),
                input_tokens=int(r["input_tokens"]),
                output_tokens=int(r["output_tokens"]),
                cost_cny=float(r["cost_cny"]),
                detail=json.loads(r["detail_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def save_proposal(self, proposal: ApprovalProposal) -> ApprovalProposal:
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM approval_proposals WHERE idempotency_key = ?",
                (proposal.idempotency_key,),
            ).fetchone()
            if existing:
                return self._row_to_proposal(existing)
            conn.execute(
                """
                INSERT INTO approval_proposals
                (proposal_id, run_id, idempotency_key, payload_hash, status,
                 supplier_name, quote_no, total_amount, risk_level,
                 erp_payload_json, erp_po_number, reviewer_note, created_at, decided_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal.proposal_id,
                    proposal.run_id,
                    proposal.idempotency_key,
                    proposal.payload_hash,
                    proposal.status,
                    proposal.supplier_name,
                    proposal.quote_no,
                    proposal.total_amount,
                    proposal.risk_level,
                    json.dumps(proposal.erp_payload, ensure_ascii=False),
                    proposal.erp_po_number,
                    proposal.reviewer_note,
                    proposal.created_at,
                    proposal.decided_at,
                ),
            )
        return proposal

    def _row_to_proposal(self, r: sqlite3.Row) -> ApprovalProposal:
        return ApprovalProposal(
            proposal_id=r["proposal_id"],
            run_id=r["run_id"],
            idempotency_key=r["idempotency_key"],
            payload_hash=r["payload_hash"],
            status=r["status"],
            supplier_name=r["supplier_name"],
            quote_no=r["quote_no"],
            total_amount=float(r["total_amount"]),
            risk_level=r["risk_level"],
            erp_payload=json.loads(r["erp_payload_json"]),
            erp_po_number=r["erp_po_number"],
            reviewer_note=r["reviewer_note"],
            created_at=r["created_at"],
            decided_at=r["decided_at"],
        )

    def get_proposal(self, proposal_id: str) -> ApprovalProposal | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM approval_proposals WHERE proposal_id = ?", (proposal_id,)
            ).fetchone()
        return self._row_to_proposal(row) if row else None

    def list_proposals(self, limit: int = 30) -> list[ApprovalProposal]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM approval_proposals ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_proposal(r) for r in rows]

    def commit_proposal_decision(
        self,
        proposal_id: str,
        decision: str,
        expected_payload_hash: str,
        reviewer: str,
        note: str,
    ) -> tuple[ApprovalProposal, bool, str]:
        """Atomically approve/reject a proposal with SHA-256 lock and idempotent replay."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM approval_proposals WHERE proposal_id = ?", (proposal_id,)
            ).fetchone()
            if not row:
                raise KeyError(f"Proposal {proposal_id} not found")

            current = self._row_to_proposal(row)
            if current.payload_hash != expected_payload_hash:
                raise ValueError("PAYLOAD_HASH_MISMATCH")

            if current.status == "APPROVED":
                if decision == "approve":
                    return current, True, f"幂等重放命中：已返回原 ERP 采购单 {current.erp_po_number}，未重复写入"
                raise ValueError("ALREADY_DECIDED_APPROVED")
            if current.status == "REJECTED":
                if decision == "reject":
                    return current, True, "幂等重放命中：该审批单已处于 REJECTED 状态"
                raise ValueError("ALREADY_DECIDED_REJECTED")

            decided_at = utc_now_iso()
            if decision == "reject":
                conn.execute(
                    """
                    UPDATE approval_proposals
                    SET status = 'REJECTED', reviewer_note = ?, decided_at = ?
                    WHERE proposal_id = ?
                    """,
                    (note or f"Rejected by {reviewer}", decided_at, proposal_id),
                )
                conn.execute(
                    "UPDATE agent_runs SET status = 'completed', updated_at = ? WHERE run_id = ?",
                    (decided_at, current.run_id),
                )
                updated = self.get_proposal_unlocked(conn, proposal_id)
                return updated, False, "已拒绝写入 ERP 采购单并记录审计留痕"

            po_number = f"ERP-PO-{current.proposal_id[-6:].upper()}"
            conn.execute(
                """
                INSERT INTO erp_purchase_orders
                (erp_po_number, proposal_id, idempotency_key, payload_hash,
                 supplier_name, total_amount, approved_by, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    po_number,
                    current.proposal_id,
                    current.idempotency_key,
                    current.payload_hash,
                    current.supplier_name,
                    current.total_amount,
                    reviewer,
                    json.dumps(current.erp_payload, ensure_ascii=False),
                    decided_at,
                ),
            )
            conn.execute(
                """
                UPDATE approval_proposals
                SET status = 'APPROVED', erp_po_number = ?, reviewer_note = ?, decided_at = ?
                WHERE proposal_id = ?
                """,
                (po_number, note or f"Approved by {reviewer}", decided_at, proposal_id),
            )
            conn.execute(
                "UPDATE agent_runs SET status = 'completed', updated_at = ? WHERE run_id = ?",
                (decided_at, current.run_id),
            )
            updated = self.get_proposal_unlocked(conn, proposal_id)
            return updated, False, f"审批通过并已幂等落库 ERP 采购单 {po_number}"

    def get_proposal_unlocked(self, conn: sqlite3.Connection, proposal_id: str) -> ApprovalProposal:
        row = conn.execute(
            "SELECT * FROM approval_proposals WHERE proposal_id = ?", (proposal_id,)
        ).fetchone()
        return self._row_to_proposal(row)

    def count_erp_orders(self) -> int:
        with self._lock, self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM erp_purchase_orders").fetchone()[0])

    def list_erp_orders(self, limit: int = 50) -> list[ErpPurchaseOrder]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT o.erp_po_number, o.proposal_id, o.idempotency_key, o.payload_hash,
                       o.supplier_name, COALESCE(p.quote_no, '') AS quote_no,
                       o.total_amount, o.approved_by, o.payload_json, o.created_at
                FROM erp_purchase_orders o
                LEFT JOIN approval_proposals p ON p.proposal_id = o.proposal_id
                ORDER BY o.created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            ErpPurchaseOrder(
                erp_po_number=r["erp_po_number"],
                proposal_id=r["proposal_id"],
                idempotency_key=r["idempotency_key"],
                payload_hash=r["payload_hash"],
                supplier_name=r["supplier_name"],
                quote_no=r["quote_no"],
                total_amount=float(r["total_amount"]),
                approved_by=r["approved_by"],
                payload=json.loads(r["payload_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def save_eval_report(self, report: EvalReport) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO eval_runs (eval_id, dataset_size, report_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (report.eval_id, report.dataset_size, report.model_dump_json(), report.generated_at),
            )

    def get_latest_eval_report(self) -> EvalReport | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM eval_runs ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        return EvalReport.model_validate_json(row["report_json"]) if row else None
