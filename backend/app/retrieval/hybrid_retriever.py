"""Hybrid BM25 + Dense Vector + RRF retriever with empty-recall threshold guard."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Any

from app.schemas import ComplianceRule, RetrievalHit, RetrievalMode, RetrievalResult, SkuCatalogItem


_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[./_-][a-z0-9]+)*|[\u4e00-\u9fff]+", re.I)

_SYNONYM_GROUPS: list[tuple[str, ...]] = [
    ("风机", "鼓风机", "风扇", "blower", "fan"),
    ("无刷", "bldc", "直流无刷"),
    ("卡箍", "快装", "clamp", "接头"),
    ("304", "sus304", "不锈钢"),
    ("plc", "控制器", "可编程"),
    ("滴管瓶", "精华瓶", "玻璃瓶", "dropper"),
    ("轴承", "bearing", "球轴承"),
    ("热敏", "条码", "标签", "label"),
    ("伺服", "servo", "驱动器"),
    ("防静电", "esd", "周转箱"),
    ("光电", "接近开关", "传感器", "sensor"),
    ("铝型材", "4040", "型材"),
    ("交换机", "switch", "千兆"),
    ("硅脂", "灌封胶", "导热"),
    ("纸箱", "瓦楞", "carton"),
    ("比例阀", "电磁阀", "valve"),
    ("扫码枪", "条码枪", "scanner"),
    ("温湿度", "变送器", "transmitter"),
    ("铝箔袋", "镀铝", "自封袋", "防潮袋"),
    ("导轨", "滑块", "滑轨", "rail"),
    ("开关电源", "导轨电源", "psu", "240w"),
    ("泵头", "乳液泵", "pump"),
    ("边缘网关", "物联网网关", "gateway"),
    ("丁腈手套", "防静电手套", "无尘手套", "gloves"),
    ("称重传感器", "悬臂梁", "loadcell"),
    ("硅胶管", "软管", "tubing"),
    ("预付", "定金", "prepay", "账期"),
    ("交期", "货期", "交付周期", "leadtime"),
    ("溢价", "偏高", "超标", "benchmark"),
]

_SYNONYM_CANONICAL: dict[str, str] = {}
for idx, grp in enumerate(_SYNONYM_GROUPS):
    tag = f"syn_{idx}"
    for term in grp:
        _SYNONYM_CANONICAL[term.lower()] = tag


def tokenize(text: str, expand_synonyms: bool = True) -> list[str]:
    """Mixed CJK bi-gram + alphanumeric word tokenizer with optional semantic tags."""
    tokens: list[str] = []
    lowered = text.lower()
    for seg in _TOKEN_RE.findall(lowered):
        if re.match(r"^[\u4e00-\u9fff]+$", seg):
            if len(seg) <= 2:
                tokens.append(seg)
            else:
                tokens.append(seg)
                for i in range(len(seg) - 1):
                    tokens.append(seg[i : i + 2])
        else:
            tokens.append(seg)
            for sub in re.split(r"[./_-]", seg):
                if sub and sub != seg:
                    tokens.append(sub)

    if expand_synonyms:
        joined = lowered
        for term, tag in _SYNONYM_CANONICAL.items():
            if term in joined:
                tokens.append(tag)
    return tokens


def compute_deterministic_embedding(text: str, dim: int = 256) -> list[float]:
    """Hash-projected semantic + character n-gram dense embedding (L2-normalized)."""
    vec = [0.0] * dim
    tokens = tokenize(text, expand_synonyms=True)
    if not tokens:
        return vec
    for tok in tokens:
        weight = 2.2 if tok.startswith("syn_") else 1.0
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx1 = int.from_bytes(digest[:4], "little") % dim
        idx2 = int.from_bytes(digest[4:8], "little") % dim
        sign1 = 1.0 if digest[0] % 2 == 0 else -1.0
        sign2 = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx1] += weight * sign1
        vec[idx2] += 0.65 * weight * sign2

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 1e-12:
        vec = [v / norm for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    return max(0.0, sum(x * y for x, y in zip(a, b)))


class _IndexedDoc:
    def __init__(
        self,
        item_id: str,
        title: str,
        content: str,
        metadata: dict[str, Any],
    ) -> None:
        self.item_id = item_id
        self.title = title
        self.content = content
        self.metadata = metadata
        self.lexical_tokens = tokenize(f"{title} {content}", expand_synonyms=False)
        self.tf = Counter(self.lexical_tokens)
        self.doc_len = max(1, len(self.lexical_tokens))
        self.embedding = compute_deterministic_embedding(f"{title} {content}")


class HybridRetriever:
    """In-process BM25 + Vector Cosine + RRF retriever with empty-recall safety gate."""

    def __init__(
        self,
        skus: list[SkuCatalogItem],
        rules: list[ComplianceRule],
        empty_recall_threshold: float = 0.36,
    ) -> None:
        self.empty_recall_threshold = empty_recall_threshold
        self.sku_docs = [
            _IndexedDoc(
                item_id=s.sku_id,
                title=s.name,
                content=f"{s.category} {s.spec} {' '.join(s.aliases)}",
                metadata=s.model_dump(),
            )
            for s in skus
        ]
        self.rule_docs = [
            _IndexedDoc(
                item_id=r.rule_id,
                title=r.title,
                content=f"{r.category} {r.description} {' '.join(r.keywords)}",
                metadata=r.model_dump(),
            )
            for r in rules
        ]
        self._sku_idf = self._compute_idf(self.sku_docs)
        self._rule_idf = self._compute_idf(self.rule_docs)

    @staticmethod
    def _compute_idf(docs: list[_IndexedDoc]) -> dict[str, float]:
        df: Counter[str] = Counter()
        for d in docs:
            for tok in set(d.lexical_tokens):
                df[tok] += 1
        n = len(docs)
        return {
            tok: math.log((n - freq + 0.5) / (freq + 0.5) + 1.0)
            for tok, freq in df.items()
        }

    def search_skus(
        self, query: str, mode: RetrievalMode = "hybrid", top_k: int = 5
    ) -> RetrievalResult:
        return self._search(query, self.sku_docs, self._sku_idf, mode, top_k)

    def search_policies(
        self, query: str, mode: RetrievalMode = "hybrid", top_k: int = 5
    ) -> RetrievalResult:
        return self._search(query, self.rule_docs, self._rule_idf, mode, top_k)

    def _search(
        self,
        query: str,
        docs: list[_IndexedDoc],
        idf: dict[str, float],
        mode: RetrievalMode,
        top_k: int,
    ) -> RetrievalResult:
        if not docs or not query.strip():
            return RetrievalResult(query=query, mode=mode, empty_recall=True, max_relevance=0.0, hits=[])

        q_lex = tokenize(query, expand_synonyms=False)
        q_vec = compute_deterministic_embedding(query)
        avg_dl = sum(d.doc_len for d in docs) / max(1, len(docs))
        k1, b = 1.5, 0.75

        bm25_scores: dict[str, float] = {}
        vec_scores: dict[str, float] = {}
        matched_map: dict[str, list[str]] = {}

        for d in docs:
            b_score = 0.0
            matched: list[str] = []
            for qt in set(q_lex):
                tf = d.tf.get(qt, 0)
                if tf > 0:
                    matched.append(qt)
                    term_idf = idf.get(qt, 0.5)
                    denom = tf + k1 * (1 - b + b * (d.doc_len / avg_dl))
                    b_score += term_idf * (tf * (k1 + 1)) / max(1e-9, denom)
            bm25_scores[d.item_id] = b_score
            vec_scores[d.item_id] = cosine_similarity(q_vec, d.embedding)
            matched_map[d.item_id] = sorted(matched)[:6]

        bm25_rank = {
            doc_id: rank
            for rank, (doc_id, sc) in enumerate(
                sorted(bm25_scores.items(), key=lambda x: x[1], reverse=True), start=1
            )
            if sc > 0
        }
        vec_rank = {
            doc_id: rank
            for rank, (doc_id, sc) in enumerate(
                sorted(vec_scores.items(), key=lambda x: x[1], reverse=True), start=1
            )
            if sc > 0.05
        }

        max_bm25 = max(bm25_scores.values()) if bm25_scores else 0.0
        scored_hits: list[tuple[float, RetrievalHit]] = []
        rrf_k = 60.0

        for d in docs:
            b_val = bm25_scores[d.item_id]
            v_val = vec_scores[d.item_id]
            b_norm = (b_val / max_bm25) if max_bm25 > 0 else 0.0

            rrf = 0.0
            if d.item_id in bm25_rank:
                rrf += 1.0 / (rrf_k + bm25_rank[d.item_id])
            if d.item_id in vec_rank:
                rrf += 1.0 / (rrf_k + vec_rank[d.item_id])

            if mode == "bm25":
                sort_key = b_val
            elif mode == "vector":
                sort_key = v_val
            else:
                sort_key = rrf * 100.0 + 0.15 * v_val + 0.10 * b_norm

            hit = RetrievalHit(
                item_id=d.item_id,
                title=d.title,
                content=d.content,
                bm25_score=round(b_val, 4),
                vector_score=round(v_val, 4),
                rrf_score=round(rrf, 5),
                matched_terms=matched_map[d.item_id],
                metadata=d.metadata,
            )
            scored_hits.append((sort_key, hit))

        scored_hits.sort(key=lambda x: x[0], reverse=True)
        top_hits = [h for _, h in scored_hits[:top_k]]

        if not top_hits:
            return RetrievalResult(query=query, mode=mode, empty_recall=True, max_relevance=0.0, hits=[])

        best = top_hits[0]
        abs_bm25_norm = min(1.0, best.bm25_score / 18.0)
        if mode == "bm25":
            max_rel = abs_bm25_norm
            is_empty = best.bm25_score < 6.0
        elif mode == "vector":
            max_rel = best.vector_score
            is_empty = best.vector_score < self.empty_recall_threshold
        else:
            max_rel = max(best.vector_score, 0.6 * best.vector_score + 0.4 * abs_bm25_norm)
            is_empty = (
                best.vector_score < self.empty_recall_threshold
                and best.bm25_score < 6.0
            ) or (best.vector_score < 0.25 and best.bm25_score < 10.0)

        return RetrievalResult(
            query=query,
            mode=mode,
            empty_recall=is_empty,
            max_relevance=round(max_rel, 4),
            hits=top_hits,
        )
