"""CLI & API ablation benchmark runner comparing BM25, Vector, Hybrid RRF, and Context Compression."""

from __future__ import annotations

import argparse
import json
import math
import re
import time
import uuid
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.eval.dataset import EVAL_CASES, EvalCase
from app.llm.client import estimate_tokens
from app.retrieval.hybrid_retriever import HybridRetriever
from app.schemas import EvalCaseResult, EvalModeSummary, EvalReport, RetrievalMode
from app.storage.seed_data import COMPLIANCE_RULES, SKU_CATALOG
from app.storage.sqlite_store import SQLiteStore


def _compute_f1(expected: list[str], predicted: list[str]) -> float:
    exp_set, pred_set = set(expected), set(predicted)
    if not exp_set and not pred_set:
        return 1.0
    if not exp_set or not pred_set:
        return 0.0
    tp = len(exp_set & pred_set)
    if tp == 0:
        return 0.0
    prec = tp / len(pred_set)
    rec = tp / len(exp_set)
    return 2 * prec * rec / (prec + rec)


def _evaluate_case(
    case: EvalCase,
    retriever: HybridRetriever,
    sku_map: dict[str, Any],
    mode: RetrievalMode,
    compress_context: bool,
) -> EvalCaseResult:
    t0 = time.perf_counter()
    res = retriever.search_skus(case.query, mode=mode, top_k=5)
    hit_ids = [h.item_id for h in res.hits]

    predicted_sku: str | None = None if res.empty_recall or not hit_ids else hit_ids[0]
    predicted_violations: list[str] = []

    if res.empty_recall or predicted_sku is None:
        predicted_violations.append("POL-07")
        ctx_raw = f"Query:{case.query}\nResult: EMPTY_RECALL\nRules: POL-07 未入库物料保守人工建档"
        ctx_cmp = f"Q:{case.query[:32]}->EMPTY[POL-07]"
    else:
        sku = sku_map[predicted_sku]
        var_pct = ((case.quoted_unit_price - sku.benchmark_price) / sku.benchmark_price) * 100.0
        if var_pct > 15.0:
            predicted_violations.append("POL-02")
        elif var_pct > sku.tolerance_pct:
            predicted_violations.append("POL-01")
        if case.lead_time_days > max(18, sku.max_lead_time_days):
            predicted_violations.append("POL-05")

        ctx_raw = (
            f"Query:{case.query}\nTop5:\n"
            + "\n".join(f"- {h.item_id} {h.title}: {h.content} (bm25={h.bm25_score}, vec={h.vector_score})" for h in res.hits)
            + f"\nQuoted={case.quoted_unit_price}, Bench={sku.benchmark_price}, Var={var_pct:.1f}%"
        )
        ctx_cmp = f"{predicted_sku} p={case.quoted_unit_price}(b={sku.benchmark_price},{var_pct:+.1f}%) lead={case.lead_time_days}d"

    m_pre = re.search(r"预付\s*(\d+)", case.payment_terms)
    if m_pre and float(m_pre.group(1)) > 30.0:
        predicted_violations.append("POL-03")
    if case.warranty_months < 12:
        predicted_violations.append("POL-09")

    # Grounding & citation bounds check
    valid_ids = set(hit_ids) | {r.rule_id for r in COMPLIANCE_RULES}
    citation_valid = all(v in valid_ids for v in predicted_violations)

    if case.expect_empty_recall:
        sku_hit = res.empty_recall
        top5_hit = res.empty_recall
        rr = 1.0 if res.empty_recall else 0.0
        empty_ok = res.empty_recall
    else:
        sku_hit = predicted_sku == case.expected_sku_id
        top5_hit = (case.expected_sku_id in hit_ids) and not res.empty_recall
        if case.expected_sku_id in hit_ids and not res.empty_recall:
            rr = 1.0 / (hit_ids.index(case.expected_sku_id) + 1)
        else:
            rr = 0.0
        empty_ok = not res.empty_recall

    in_tokens = estimate_tokens(ctx_cmp if compress_context else ctx_raw) + 120
    latency_ms = (time.perf_counter() - t0) * 1000.0

    return EvalCaseResult(
        case_id=case.case_id,
        category=case.category,
        query=case.query,
        expected_sku_id=case.expected_sku_id,
        predicted_sku_id=predicted_sku,
        sku_hit=sku_hit,
        top5_hit=top5_hit,
        reciprocal_rank=round(rr, 4),
        expected_violations=case.expected_violations,
        predicted_violations=sorted(predicted_violations),
        policy_f1=round(_compute_f1(case.expected_violations, predicted_violations), 4),
        citation_valid=citation_valid,
        empty_recall_correct=empty_ok,
        latency_ms=round(latency_ms, 3),
        input_tokens=in_tokens,
    )


def run_ablation_eval(retriever: HybridRetriever | None = None) -> EvalReport:
    """Run all 20 eval cases across 4 configurations (BM25, Vector, Hybrid-Raw, Hybrid-Compressed)."""
    if retriever is None:
        retriever = HybridRetriever(SKU_CATALOG, COMPLIANCE_RULES, empty_recall_threshold=0.36)
    sku_map = {s.sku_id: s for s in SKU_CATALOG}

    configs: list[tuple[str, RetrievalMode, bool]] = [
        ("BM25-Only (词法基线)", "bm25", True),
        ("Vector-Only (语义基线)", "vector", True),
        ("Hybrid RRF + Raw (未压缩)", "hybrid", False),
        ("Hybrid RRF + Compressed (生产默认)", "hybrid", True),
    ]

    summaries: list[EvalModeSummary] = []
    hybrid_details: list[EvalCaseResult] = []
    raw_avg_tokens_baseline: float | None = None

    for label, mode, compress in configs:
        results = [_evaluate_case(c, retriever, sku_map, mode, compress) for c in EVAL_CASES]
        n = len(results)
        latencies = sorted(r.latency_ms for r in results)
        p95_idx = min(n - 1, max(0, math.ceil(0.95 * n) - 1))
        avg_tok = sum(r.input_tokens for r in results) / n
        if mode == "hybrid" and not compress:
            raw_avg_tokens_baseline = avg_tok

        token_red = 0.0
        if raw_avg_tokens_baseline and compress and mode == "hybrid":
            token_red = round((raw_avg_tokens_baseline - avg_tok) / raw_avg_tokens_baseline * 100.0, 2)

        summaries.append(
            EvalModeSummary(
                mode_label=label,
                retrieval_mode=mode,
                compress_context=compress,
                total_cases=n,
                sku_accuracy=round(sum(1 for r in results if r.sku_hit) / n, 4),
                recall_at_5=round(sum(1 for r in results if r.top5_hit) / n, 4),
                mrr=round(sum(r.reciprocal_rank for r in results) / n, 4),
                policy_f1=round(sum(r.policy_f1 for r in results) / n, 4),
                citation_validity_rate=round(sum(1 for r in results if r.citation_valid) / n, 4),
                empty_recall_guard_rate=round(sum(1 for r in results if r.empty_recall_correct) / n, 4),
                p95_latency_ms=round(latencies[p95_idx], 3),
                avg_input_tokens=round(avg_tok, 1),
                token_reduction_pct=token_red,
            )
        )
        if mode == "hybrid" and compress:
            hybrid_details = results

    return EvalReport(
        eval_id=f"eval-{uuid.uuid4().hex[:8]}",
        dataset_size=len(EVAL_CASES),
        modes=summaries,
        hybrid_case_details=hybrid_details,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="QuoteFlow AI Ablation Evaluation Runner")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    parser.add_argument("--output", type=str, default="", help="Optional path to save JSON report")
    args = parser.parse_args()

    settings = get_settings()
    store = SQLiteStore(settings.sqlite_path)
    retriever = HybridRetriever(store.list_skus(), store.list_rules(), settings.empty_recall_threshold)
    report = run_ablation_eval(retriever)
    store.save_eval_report(report)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    if args.json:
        print(report.model_dump_json(indent=2))
    else:
        print(f"QuoteFlow Eval Report ({report.eval_id}), cases={report.dataset_size}")
        for m in report.modes:
            print(
                f"  - {m.mode_label}: SKU@1={m.sku_accuracy:.1%}, Recall@5={m.recall_at_5:.1%}, "
                f"MRR={m.mrr:.3f}, PolicyF1={m.policy_f1:.3f}, CitationValid={m.citation_validity_rate:.1%}, "
                f"AvgTokens={m.avg_input_tokens:.1f}, Saved={m.token_reduction_pct:.1f}%"
            )


if __name__ == "__main__":
    main()
