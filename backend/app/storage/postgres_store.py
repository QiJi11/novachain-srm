"""PostgreSQL + pgvector production storage adapter."""

from __future__ import annotations

import json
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


class PostgresStore:
    """Production store backed by PostgreSQL 16 + pgvector (psycopg v3)."""

    backend_name = "postgres"

    def __init__(self, dsn: str) -> None:
        try:
            import psycopg  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "PostgreSQL backend requires psycopg[binary] (see backend/requirements-prod.txt)"
            ) from exc
        self._psycopg = psycopg
        self.dsn = dsn
        self._init_schema()
        self._seed_defaults()

    def _connect(self):
        return self._psycopg.connect(self.dsn)

    def _init_schema(self) -> None:
        ddl_path = Path(__file__).with_name("init_pgvector.sql")
        ddl_sql = ddl_path.read_text(encoding="utf-8")
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(ddl_sql)
            conn.commit()

    def _seed_defaults(self) -> None:
        from app.retrieval.hybrid_retriever import compute_deterministic_embedding

        with self._connect() as conn:
            with conn.cursor() as cur:
                for item in SKU_CATALOG:
                    search_text = f"{item.sku_id} {item.name} {item.category} {item.spec} {' '.join(item.aliases)}"
                    vec = compute_deterministic_embedding(search_text)
                    vec_literal = "[" + ",".join(f"{v:.6f}" for v in vec) + "]"
                    cur.execute(
                        """
                        INSERT INTO sku_catalog
                        (sku_id, name, category, spec, unit, benchmark_price, tolerance_pct,
                         min_order_qty, max_lead_days, aliases_json, search_text, embedding)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s::vector)
                        ON CONFLICT (sku_id) DO UPDATE SET
                            name = EXCLUDED.name,
                            benchmark_price = EXCLUDED.benchmark_price,
                            search_text = EXCLUDED.search_text,
                            embedding = EXCLUDED.embedding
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
                            search_text,
                            vec_literal,
                        ),
                    )
                for rule in COMPLIANCE_RULES:
                    search_text = f"{rule.rule_id} {rule.title} {rule.category} {rule.description} {' '.join(rule.keywords)}"
                    vec = compute_deterministic_embedding(search_text)
                    vec_literal = "[" + ",".join(f"{v:.6f}" for v in vec) + "]"
                    cur.execute(
                        """
                        INSERT INTO compliance_rules
                        (rule_id, title, category, severity, description, threshold_value,
                         keywords_json, search_text, embedding)
                        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s::vector)
                        ON CONFLICT (rule_id) DO UPDATE SET
                            title = EXCLUDED.title,
                            description = EXCLUDED.description,
                            search_text = EXCLUDED.search_text,
                            embedding = EXCLUDED.embedding
                        """,
                        (
                            rule.rule_id,
                            rule.title,
                            rule.category,
                            rule.severity,
                            rule.description,
                            rule.threshold_value,
                            json.dumps(rule.keywords, ensure_ascii=False),
                            search_text,
                            vec_literal,
                        ),
                    )
            conn.commit()

    def list_skus(self) -> list[SkuCatalogItem]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT sku_id, name, category, spec, unit, benchmark_price, tolerance_pct, "
                "min_order_qty, max_lead_days, aliases_json FROM sku_catalog ORDER BY sku_id"
            )
            rows = cur.fetchall()
        return [
            SkuCatalogItem(
                sku_id=r[0],
                name=r[1],
                category=r[2],
                spec=r[3],
                unit=r[4],
                benchmark_price=float(r[5]),
                tolerance_pct=float(r[6]),
                min_order_qty=int(r[7]),
                max_lead_time_days=int(r[8]),
                aliases=r[9] if isinstance(r[9], list) else json.loads(r[9]),
            )
            for r in rows
        ]

    def list_rules(self) -> list[ComplianceRule]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT rule_id, title, category, severity, description, threshold_value, keywords_json "
                "FROM compliance_rules ORDER BY rule_id"
            )
            rows = cur.fetchall()
        return [
            ComplianceRule(
                rule_id=r[0],
                title=r[1],
                category=r[2],
                severity=r[3],
                description=r[4],
                threshold_value=r[5],
                keywords=r[6] if isinstance(r[6], list) else json.loads(r[6]),
            )
            for r in rows
        ]

    def save_run(self, run: AgentRunRecord) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO agent_runs
                (run_id, status, source_name, retrieval_mode, compress_context,
                 tokens_raw_estimate, tokens_compressed_actual, tokens_saved_pct,
                 total_latency_ms, extracted_quote_json, audit_report_json,
                 proposal_id, error_message)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s)
                ON CONFLICT (run_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    tokens_raw_estimate = EXCLUDED.tokens_raw_estimate,
                    tokens_compressed_actual = EXCLUDED.tokens_compressed_actual,
                    tokens_saved_pct = EXCLUDED.tokens_saved_pct,
                    total_latency_ms = EXCLUDED.total_latency_ms,
                    extracted_quote_json = EXCLUDED.extracted_quote_json,
                    audit_report_json = EXCLUDED.audit_report_json,
                    proposal_id = EXCLUDED.proposal_id,
                    error_message = EXCLUDED.error_message,
                    updated_at = NOW()
                """,
                (
                    run.run_id,
                    run.status,
                    run.source_name,
                    run.retrieval_mode,
                    run.compress_context,
                    run.tokens_raw_estimate,
                    run.tokens_compressed_actual,
                    run.tokens_saved_pct,
                    run.total_latency_ms,
                    run.extracted_quote.model_dump_json() if run.extracted_quote else None,
                    run.audit_report.model_dump_json() if run.audit_report else None,
                    run.proposal_id,
                    run.error_message,
                ),
            )
            conn.commit()

    def get_run(self, run_id: str) -> AgentRunRecord | None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT run_id, status, source_name, retrieval_mode, compress_context, "
                "tokens_raw_estimate, tokens_compressed_actual, tokens_saved_pct, "
                "total_latency_ms, extracted_quote_json, audit_report_json, proposal_id, "
                "error_message, created_at::text, updated_at::text "
                "FROM agent_runs WHERE run_id = %s",
                (run_id,),
            )
            r = cur.fetchone()
        return self._row_to_run(r) if r else None

    def list_runs(self, limit: int = 30) -> list[AgentRunRecord]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT run_id, status, source_name, retrieval_mode, compress_context, "
                "tokens_raw_estimate, tokens_compressed_actual, tokens_saved_pct, "
                "total_latency_ms, extracted_quote_json, audit_report_json, proposal_id, "
                "error_message, created_at::text, updated_at::text "
                "FROM agent_runs ORDER BY created_at DESC LIMIT %s",
                (limit,),
            )
            rows = cur.fetchall()
        return [self._row_to_run(r) for r in rows]

    @staticmethod
    def _row_to_run(r: tuple[Any, ...]) -> AgentRunRecord:
        return AgentRunRecord(
            run_id=r[0],
            status=r[1],
            source_name=r[2],
            retrieval_mode=r[3],
            compress_context=bool(r[4]),
            tokens_raw_estimate=int(r[5]),
            tokens_compressed_actual=int(r[6]),
            tokens_saved_pct=float(r[7]),
            total_latency_ms=float(r[8]),
            extracted_quote=ExtractedQuote.model_validate(r[9]) if r[9] else None,
            audit_report=AuditReport.model_validate(r[10]) if r[10] else None,
            proposal_id=r[11],
            error_message=r[12],
            created_at=r[13],
            updated_at=r[14],
        )

    def add_trace_span(self, span: TraceSpan) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO trace_spans
                (span_id, run_id, node_name, status, latency_ms, input_tokens,
                 output_tokens, cost_cny, detail_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (span_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    latency_ms = EXCLUDED.latency_ms,
                    detail_json = EXCLUDED.detail_json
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
                ),
            )
            conn.commit()

    def list_trace_spans(self, run_id: str | None = None, limit: int = 100) -> list[TraceSpan]:
        with self._connect() as conn, conn.cursor() as cur:
            if run_id:
                cur.execute(
                    "SELECT span_id, run_id, node_name, status, latency_ms, input_tokens, "
                    "output_tokens, cost_cny, detail_json, created_at::text "
                    "FROM trace_spans WHERE run_id = %s ORDER BY created_at ASC",
                    (run_id,),
                )
            else:
                cur.execute(
                    "SELECT span_id, run_id, node_name, status, latency_ms, input_tokens, "
                    "output_tokens, cost_cny, detail_json, created_at::text "
                    "FROM trace_spans ORDER BY created_at DESC LIMIT %s",
                    (limit,),
                )
            rows = cur.fetchall()
        return [
            TraceSpan(
                span_id=r[0],
                run_id=r[1],
                node_name=r[2],
                status=r[3],
                latency_ms=float(r[4]),
                input_tokens=int(r[5]),
                output_tokens=int(r[6]),
                cost_cny=float(r[7]),
                detail=r[8] if isinstance(r[8], dict) else json.loads(r[8]),
                created_at=r[9],
            )
            for r in rows
        ]

    def save_proposal(self, proposal: ApprovalProposal) -> ApprovalProposal:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO approval_proposals
                (proposal_id, run_id, idempotency_key, payload_hash, status,
                 supplier_name, quote_no, total_amount, risk_level, erp_payload_json,
                 erp_po_number, reviewer_note)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                ON CONFLICT (idempotency_key) DO NOTHING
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
                ),
            )
            conn.commit()
        existing = self.get_proposal(proposal.proposal_id)
        return existing or proposal

    def get_proposal(self, proposal_id: str) -> ApprovalProposal | None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT proposal_id, run_id, idempotency_key, payload_hash, status, "
                "supplier_name, quote_no, total_amount, risk_level, erp_payload_json, "
                "erp_po_number, reviewer_note, created_at::text, decided_at::text "
                "FROM approval_proposals WHERE proposal_id = %s",
                (proposal_id,),
            )
            r = cur.fetchone()
        return self._row_to_proposal(r) if r else None

    def list_proposals(self, limit: int = 30) -> list[ApprovalProposal]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT proposal_id, run_id, idempotency_key, payload_hash, status, "
                "supplier_name, quote_no, total_amount, risk_level, erp_payload_json, "
                "erp_po_number, reviewer_note, created_at::text, decided_at::text "
                "FROM approval_proposals ORDER BY created_at DESC LIMIT %s",
                (limit,),
            )
            rows = cur.fetchall()
        return [self._row_to_proposal(r) for r in rows]

    @staticmethod
    def _row_to_proposal(r: tuple[Any, ...]) -> ApprovalProposal:
        return ApprovalProposal(
            proposal_id=r[0],
            run_id=r[1],
            idempotency_key=r[2],
            payload_hash=r[3],
            status=r[4],
            supplier_name=r[5],
            quote_no=r[6],
            total_amount=float(r[7]),
            risk_level=r[8],
            erp_payload=r[9] if isinstance(r[9], dict) else json.loads(r[9]),
            erp_po_number=r[10],
            reviewer_note=r[11] or "",
            created_at=r[12],
            decided_at=r[13],
        )

    def commit_proposal_decision(
        self,
        proposal_id: str,
        decision: str,
        expected_payload_hash: str,
        reviewer: str,
        note: str,
    ) -> tuple[ApprovalProposal, bool, str]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT proposal_id, run_id, idempotency_key, payload_hash, status, "
                "supplier_name, quote_no, total_amount, risk_level, erp_payload_json, "
                "erp_po_number, reviewer_note, created_at::text, decided_at::text "
                "FROM approval_proposals WHERE proposal_id = %s FOR UPDATE",
                (proposal_id,),
            )
            row = cur.fetchone()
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

            if decision == "reject":
                cur.execute(
                    "UPDATE approval_proposals SET status='REJECTED', reviewer_note=%s, decided_at=NOW() WHERE proposal_id=%s",
                    (note or f"Rejected by {reviewer}", proposal_id),
                )
                conn.commit()
                return self.get_proposal(proposal_id) or current, False, "已拒绝写入 ERP 采购单"

            po_number = f"ERP-PO-{current.proposal_id[-6:].upper()}"
            cur.execute(
                """
                INSERT INTO erp_purchase_orders
                (erp_po_number, proposal_id, idempotency_key, payload_hash,
                 supplier_name, total_amount, approved_by, payload_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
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
                ),
            )
            cur.execute(
                "UPDATE approval_proposals SET status='APPROVED', erp_po_number=%s, reviewer_note=%s, decided_at=NOW() WHERE proposal_id=%s",
                (po_number, note or f"Approved by {reviewer}", proposal_id),
            )
            conn.commit()
            return self.get_proposal(proposal_id) or current, False, f"审批通过并已幂等落库 {po_number}"

    def count_erp_orders(self) -> int:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM erp_purchase_orders")
            return int(cur.fetchone()[0])

    def list_erp_orders(self, limit: int = 50) -> list[ErpPurchaseOrder]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT o.erp_po_number, o.proposal_id, o.idempotency_key, o.payload_hash,
                       o.supplier_name, COALESCE(p.quote_no, ''),
                       o.total_amount, o.approved_by, o.payload_json, o.created_at::text
                FROM erp_purchase_orders o
                LEFT JOIN approval_proposals p ON p.proposal_id = o.proposal_id
                ORDER BY o.created_at DESC
                LIMIT %s
                """,
                (limit,),
            )
            rows = cur.fetchall()
        return [
            ErpPurchaseOrder(
                erp_po_number=r[0],
                proposal_id=r[1],
                idempotency_key=r[2],
                payload_hash=r[3],
                supplier_name=r[4],
                quote_no=r[5],
                total_amount=float(r[6]),
                approved_by=r[7],
                payload=r[8] if isinstance(r[8], dict) else json.loads(r[8]),
                created_at=r[9],
            )
            for r in rows
        ]

    def save_eval_report(self, report: EvalReport) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO eval_runs (eval_id, dataset_size, report_json) VALUES (%s, %s, %s::jsonb)",
                (report.eval_id, report.dataset_size, report.model_dump_json()),
            )
            conn.commit()

    def get_latest_eval_report(self) -> EvalReport | None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT report_json FROM eval_runs ORDER BY created_at DESC LIMIT 1")
            row = cur.fetchone()
        return EvalReport.model_validate(row[0]) if row else None
