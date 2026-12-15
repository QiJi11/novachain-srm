"""LLM client supporting zero-key deterministic sandbox mode and OpenAI fallback endpoints."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx


def estimate_tokens(text: str) -> int:
    """Approximate token count for mixed Chinese/English payloads."""
    if not text:
        return 0
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    other = max(0, len(text) - cjk)
    return max(1, int(cjk * 1.4 + other / 3.8))


class LLMClient:
    """Async LLM adapter with circuit-breaker timeout and JSON self-healing."""

    def __init__(
        self,
        mode: str = "sandbox",
        api_key: str = "",
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        fallback_endpoints: str = "",
        timeout_sec: int = 25,
    ) -> None:
        self.mode = mode
        self.api_key = api_key.strip()
        self.model = model
        self.timeout_sec = timeout_sec
        endpoints = [base_url.rstrip("/")]
        if fallback_endpoints.strip():
            endpoints.extend(
                ep.strip().rstrip("/") for ep in fallback_endpoints.split(",") if ep.strip()
            )
        self.endpoints = [ep for ep in endpoints if ep]

    async def synthesize_audit_summary(
        self,
        supplier_name: str,
        quote_no: str,
        context_text: str,
        overall_risk: str,
        violation_ids: list[str],
        matched_count: int,
        empty_recall_count: int,
        savings_potential: float,
    ) -> tuple[str, int, int, str]:
        """Generate grounded audit summary; returns (summary, in_tokens, out_tokens, used_provider)."""
        in_tokens = estimate_tokens(context_text) + 180

        if self.mode == "openai" and self.api_key:
            prompt = (
                f"你是供应链采购风控审计助手。请仅根据以下检索与核算上下文，为供应商 {supplier_name} "
                f"报价单 {quote_no} 输出不超过140字的中文核审结论，必须引用命中的规则编号 {violation_ids}，"
                f"严禁虚构不存在的编号。\n上下文:\n{context_text}"
            )
            for ep in self.endpoints:
                try:
                    async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
                        resp = await client.post(
                            f"{ep}/chat/completions",
                            headers={"Authorization": f"Bearer {self.api_key}"},
                            json={
                                "model": self.model,
                                "temperature": 0.1,
                                "messages": [{"role": "user", "content": prompt}],
                            },
                        )
                        resp.raise_for_status()
                        data = resp.json()
                        content = data["choices"][0]["message"]["content"].strip()
                        usage = data.get("usage", {})
                        return (
                            content,
                            int(usage.get("prompt_tokens", in_tokens)),
                            int(usage.get("completion_tokens", estimate_tokens(content))),
                            f"openai:{ep}",
                        )
                except Exception:
                    continue

        # Sandbox deterministic grounded synthesis (zero external API cost)
        if empty_recall_count > 0:
            recall_note = f"存在 {empty_recall_count} 项未入库物料触发空召回保守拦截[POL-07]"
        else:
            recall_note = f"{matched_count} 项物料全部命中标准 SKU"

        pol_refs = "".join(f"[{pid}]" for pid in violation_ids[:6])
        if overall_risk in {"HIGH", "CRITICAL"}:
            summary = (
                f"供应商「{supplier_name}」（单号 {quote_no}）风险等级为 {overall_risk}："
                f"{recall_note}，命中合规规则 {pol_refs or '[POL-04]'}；"
                f"建议暂缓直写 ERP，核对偏差与条款后走人工审批确认[POL-04]，预计可核减溢价 {savings_potential:.2f} 元。"
            )
        elif overall_risk == "MEDIUM":
            summary = (
                f"供应商「{supplier_name}」（单号 {quote_no}）存在中度关注项（{recall_note}），"
                f"涉及 {pol_refs or '[POL-04]'}；已生成 SHA-256 锁定的审批单等待采购复核[POL-04]。"
            )
        else:
            summary = (
                f"供应商「{supplier_name}」（单号 {quote_no}）{recall_note}，价格与账期符合基准规范，"
                f"仅需执行标准写库前人工审批确认[POL-04]即可生成 ERP 采购单。"
            )
        out_tokens = estimate_tokens(summary)
        return summary, in_tokens, out_tokens, "sandbox-deterministic"

    @staticmethod
    def repair_json_payload(raw_text: str) -> dict[str, Any]:
        """Attempt lightweight self-healing on malformed LLM JSON fragments."""
        cleaned = raw_text.strip()
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.I)
        cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
        return json.loads(cleaned)
