"""Multi-format supplier quotation parser preserving row/page provenance anchors."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from pypdf import PdfReader

from app.schemas import ExtractedQuote, QuoteLineItem


_FULLWIDTH_TRANS = str.maketrans("０１２３４５６７８９．，－：", "0123456789.,-:")
_UNIT_ALIAS = {
    "只": "个",
    "pcs": "个",
    "ea": "个",
    "台/套": "套",
    "roll": "卷",
}


def normalize_numeric_str(value: Any, field_name: str, healed_notes: list[str]) -> float:
    """Clean currency symbols, commas, full-width digits, and unit suffixes into float."""
    if isinstance(value, (int, float)):
        return float(value)
    raw = str(value or "").strip()
    cleaned = raw.translate(_FULLWIDTH_TRANS)
    cleaned = re.sub(r"[¥￥$,，\s]", "", cleaned)
    cleaned = re.sub(r"(元|CNY|RMB|USD|天|日|个月|台|个|套|卷|桶|盒|把|只|米)$", "", cleaned, flags=re.I)
    if cleaned != raw:
        healed_notes.append(f"{field_name}: '{raw}' -> '{cleaned}'")
    return float(cleaned)


def normalize_unit(unit: str | None, healed_notes: list[str]) -> str:
    raw = (unit or "").strip()
    if not raw:
        healed_notes.append("unit: 缺失默认值 -> '件'")
        return "件"
    mapped = _UNIT_ALIAS.get(raw.lower(), _UNIT_ALIAS.get(raw, raw))
    if mapped != raw:
        healed_notes.append(f"unit: '{raw}' -> '{mapped}'")
    return mapped


def _extract_header_meta(text: str, filename: str) -> dict[str, Any]:
    normalized = text.translate(_FULLWIDTH_TRANS)
    supplier = "未知供应商"
    quote_no = f"Q-{Path(filename).stem[:16].upper()}"
    payment_terms = "Net-30"
    currency = "CNY"
    warranty_months = 12

    m_sup = re.search(r"(?:供应商|Supplier|Vendor)\s*[:：]\s*(.+)", normalized, re.I)
    if m_sup:
        supplier = m_sup.group(1).strip().splitlines()[0].strip()

    m_qno = re.search(r"(?:报价单号|单号|Quote\s*No\.?)\s*[:：]\s*([A-Za-z0-9_-]+)", normalized, re.I)
    if m_qno:
        quote_no = m_qno.group(1).strip()

    m_pay = re.search(r"(?:付款条款|付款方式|结算方式|Payment\s*Terms?)\s*[:：]\s*(.+)", normalized, re.I)
    if m_pay:
        payment_terms = m_pay.group(1).strip().splitlines()[0].strip()

    m_cur = re.search(r"(?:结算币种|币种|Currency)\s*[:：]\s*([A-Za-z]+)", normalized, re.I)
    if m_cur:
        raw_cur = m_cur.group(1).strip().upper()
        currency = "CNY" if raw_cur in {"RMB", "CNY"} else raw_cur

    m_war = re.search(r"(?:质保期?|保修|Warranty)\s*[:：]\s*(\d+)\s*(?:个月|月|months?)?", normalized, re.I)
    if m_war:
        warranty_months = int(m_war.group(1))

    return {
        "supplier_name": supplier,
        "quote_no": quote_no,
        "payment_terms": payment_terms,
        "currency": currency,
        "warranty_months": warranty_months,
    }


def _build_line_item(
    idx: int,
    name: str,
    spec: str,
    qty_raw: Any,
    unit_raw: Any,
    price_raw: Any,
    lead_raw: Any,
    anchor: str,
    warnings: list[str],
) -> QuoteLineItem | None:
    notes: list[str] = []
    clean_name = str(name or "").strip()
    if not clean_name:
        return None
    try:
        qty = normalize_numeric_str(qty_raw, "quantity", notes)
        price = normalize_numeric_str(price_raw, "unit_price", notes)
        lead_val = int(round(normalize_numeric_str(lead_raw if lead_raw not in (None, "") else 7, "lead_time_days", notes)))
    except ValueError as exc:
        warnings.append(f"行 {idx} ({clean_name}) 数值解析失败: {exc}")
        return None
    if qty <= 0:
        warnings.append(f"行 {idx} ({clean_name}) 数量<=0 ({qty}) 已被拦截过滤")
        return None
    unit = normalize_unit(str(unit_raw or ""), notes)
    return QuoteLineItem(
        line_no=idx,
        raw_name=clean_name,
        raw_spec=str(spec or "").strip(),
        quantity=qty,
        unit=unit,
        unit_price=price,
        lead_time_days=max(0, lead_val),
        source_anchor=anchor,
        self_healed_notes=notes,
    )


def parse_quote_bytes(content: bytes, filename: str) -> ExtractedQuote:
    """Parse .xlsx, .csv, .pdf, or .md/.txt quote bytes into ExtractedQuote."""
    ext = Path(filename).suffix.lower()
    warnings: list[str] = []

    if ext == ".xlsx":
        wb = load_workbook(io.BytesIO(content), data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        meta_lines: list[str] = []
        header_idx: int | None = None
        for r_idx, row in enumerate(rows):
            joined = " ".join(str(c) for c in row if c is not None)
            if any(k in joined for k in ["物料名称", "品名", "Item", "含税单价", "单价"]):
                header_idx = r_idx
                break
            if joined.strip():
                meta_lines.append(": ".join(str(c).strip() for c in row if c is not None)[:120])

        meta = _extract_header_meta("\n".join(meta_lines), filename)
        items: list[QuoteLineItem] = []
        if header_idx is not None:
            headers = [str(h or "").strip() for h in rows[header_idx]]
            for offset, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
                if not any(c is not None and str(c).strip() for c in row):
                    continue
                row_map = {headers[i]: row[i] for i in range(min(len(headers), len(row))) if headers[i]}
                name = row_map.get("物料名称") or row_map.get("品名") or row_map.get("Item") or row[1 if len(row) > 1 else 0]
                spec = row_map.get("规格型号") or row_map.get("规格") or row_map.get("Spec") or ""
                qty = row_map.get("数量") or row_map.get("Qty") or 1
                unit = row_map.get("单位") or row_map.get("Unit") or "件"
                price = row_map.get("含税单价") or row_map.get("单价") or row_map.get("Unit Price") or 0
                lead = row_map.get("交期(天)") or row_map.get("交期") or row_map.get("Lead Time") or 7
                item = _build_line_item(
                    len(items) + 1,
                    str(name or ""),
                    str(spec or ""),
                    qty,
                    unit,
                    price,
                    lead,
                    f"{ws.title}!R{offset}",
                    warnings,
                )
                if item:
                    items.append(item)
        return ExtractedQuote(**meta, source_filename=filename, items=items, parse_warnings=warnings)

    if ext == ".csv":
        text = content.decode("utf-8-sig", errors="replace")
        lines = [ln for ln in text.splitlines() if ln.strip()]
        meta_lines = [ln for ln in lines if "," not in ln or ":" in ln.split(",")[0]]
        table_lines = [ln for ln in lines if ln not in meta_lines]
        meta = _extract_header_meta("\n".join(meta_lines), filename)
        reader = csv.DictReader(io.StringIO("\n".join(table_lines)))
        items = []
        for idx, row in enumerate(reader, start=1):
            name = row.get("物料名称") or row.get("品名") or row.get("name") or ""
            spec = row.get("规格型号") or row.get("规格") or row.get("spec") or ""
            qty = row.get("数量") or row.get("qty") or 1
            unit = row.get("单位") or row.get("unit") or "件"
            price = row.get("含税单价") or row.get("单价") or row.get("unit_price") or 0
            lead = row.get("交期(天)") or row.get("交期") or row.get("lead_time_days") or 7
            item = _build_line_item(
                len(items) + 1, name, spec, qty, unit, price, lead, f"csv!R{idx + 1}", warnings
            )
            if item:
                items.append(item)
        return ExtractedQuote(**meta, source_filename=filename, items=items, parse_warnings=warnings)

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        page_texts = [f"[p{i + 1}]\n{page.extract_text() or ''}" for i, page in enumerate(reader.pages)]
        text = "\n".join(page_texts)
        return parse_quote_text(text, filename, warnings)

    text = content.decode("utf-8-sig", errors="replace")
    return parse_quote_text(text, filename, warnings)


def parse_quote_text(
    text: str, filename: str = "inline_quote.md", warnings: list[str] | None = None
) -> ExtractedQuote:
    """Parse Markdown tables or delimited text quote lines into ExtractedQuote."""
    warnings = list(warnings or [])
    meta = _extract_header_meta(text, filename)
    items: list[QuoteLineItem] = []

    current_anchor = "line"
    lines = text.splitlines()
    for line_idx, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if line.startswith("[p") and line.endswith("]"):
            current_anchor = line.strip("[]")
            continue
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 5:
            continue
        if any(set(c) <= set("-: ") for c in cells):
            continue
        if any(h in cells[0] + cells[1] for h in ["行号", "物料名称", "品名", "Item"]):
            continue

        if len(cells) >= 7:
            _, name, spec, qty, unit, price, lead = cells[:7]
        elif len(cells) == 6:
            name, spec, qty, unit, price, lead = cells
        else:
            name, qty, unit, price, lead = cells[:5]
            spec = ""

        anchor = f"{current_anchor}:L{line_idx}"
        item = _build_line_item(len(items) + 1, name, spec, qty, unit, price, lead, anchor, warnings)
        if item:
            items.append(item)

    return ExtractedQuote(**meta, source_filename=filename, items=items, parse_warnings=warnings)
