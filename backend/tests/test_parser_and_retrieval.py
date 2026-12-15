"""Tests for multi-format document parser and Hybrid BM25+Vector+RRF retriever."""

from __future__ import annotations

from pathlib import Path

from app.parsers.document_parser import parse_quote_bytes, parse_quote_text
from app.retrieval.hybrid_retriever import HybridRetriever
from app.storage.seed_data import COMPLIANCE_RULES, SKU_CATALOG


SAMPLES_DIR = Path(__file__).resolve().parents[2] / "data" / "samples"


def test_parse_xlsx_sample_preserves_anchors_and_lines() -> None:
    xlsx_path = SAMPLES_DIR / "sample_high_risk_quote.xlsx"
    assert xlsx_path.exists()
    parsed = parse_quote_bytes(xlsx_path.read_bytes(), xlsx_path.name)
    assert parsed.supplier_name == "华东迅捷自动化设备商行"
    assert parsed.quote_no == "Q-20261215-088"
    assert parsed.warranty_months == 6
    assert len(parsed.items) == 4
    assert parsed.items[0].source_anchor.startswith("SupplierQuote!R")
    assert parsed.items[0].unit_price == 2220.0


def test_parse_malformed_csv_self_heals_currency_and_blocks_negative_qty() -> None:
    csv_path = SAMPLES_DIR / "sample_malformed_quote.csv"
    assert csv_path.exists()
    parsed = parse_quote_bytes(csv_path.read_bytes(), csv_path.name)
    assert parsed.currency == "CNY"
    assert len(parsed.items) == 2
    assert parsed.items[0].unit_price == 1080.0
    assert parsed.items[0].lead_time_days == 12
    assert any("unit_price" in note for note in parsed.items[0].self_healed_notes)
    assert parsed.items[1].unit == "个"
    assert any("数量<=0" in w for w in parsed.parse_warnings)


def test_parse_markdown_quote_text() -> None:
    raw = (
        "供应商: 星链测试制造\n"
        "报价单号: Q-MD-01\n"
        "| 行号 | 物料名称 | 规格型号 | 数量 | 单位 | 含税单价 | 交期(天) |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| 1 | 6205-2RS轴承 | 25x52mm | 100 | 个 | ￥18.50 | 5 |\n"
    )
    parsed = parse_quote_text(raw, "test.md")
    assert len(parsed.items) == 1
    assert parsed.items[0].unit_price == 18.5


def test_hybrid_retriever_match_and_empty_recall_guard() -> None:
    retriever = HybridRetriever(SKU_CATALOG, COMPLIANCE_RULES, empty_recall_threshold=0.36)

    hit_res = retriever.search_skus("48V 直流无刷离心风机 IP54", mode="hybrid", top_k=3)
    assert not hit_res.empty_recall
    assert hit_res.hits[0].item_id == "STD-SKU-1001"
    assert hit_res.hits[0].rrf_score > 0

    ood_res = retriever.search_skus("量子超导零下200度氦气冷却实验模块 Z-999", mode="hybrid", top_k=3)
    assert ood_res.empty_recall is True
