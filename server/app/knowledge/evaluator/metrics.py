"""检索质量评估：固定评估集 + 零 LLM 指标（Hit@K / Recall@K / MRR / NDCG，ADR-6）。

对 BM25 / 向量 / 混合 / 生产链路 四路各跑一遍，得到可横向对比的分数，
支撑「整个知识库效果数据化了解」（M5）。评估集是用户维护的 JSON，
包含查询与「相关 doc/chunk」标注；相关判定基于 Hit.doc_id / Hit.chunk_id，成本为零 LLM。

第 68 轮（P0 评估基线）扩展，全部向后兼容：
- 评估集支持分层（layer）、gold_chunk_ids、must_have_points、scope；
- 指标新增 recall@K（旧 hit@K 保留），并给出分母（相关单元数）；
- 新增生产链路评估（search_service.unified_search），覆盖个人层；
- 新增延迟 P50/P95/P99 与逐 query trace；
- 全部指标可按 layer 分层统计（概念/标识符/多跳/个人/时效）。
"""
from __future__ import annotations

import json
import math
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ... import runtime_settings
from ...config import settings
from ..retriever import Bm25Retriever, HybridRrfRetriever, VectorRetriever

DEFAULT_K = (1, 3, 5)
# P0 基线默认看 recall@10；旧评估集只给了 k=[1,3,5]，这里补齐 10 供新看板使用
DEFAULT_BASELINE_KS = (1, 3, 5, 10)
LAYERS = ("concept", "identifier", "multihop", "personal", "temporal")


@dataclass
class EvalSet:
    """解析后的评估集：queries 为归一化后的查询列表。"""
    queries: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def load_from(cls, path: Path) -> "EvalSet | None":
        """从 JSON 评估集文件加载；文件缺失/损坏返回 None（优雅降级）。"""
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        queries = data.get("queries", []) if isinstance(data, dict) else []
        norm: list[dict[str, Any]] = []
        for q in queries:
            if not isinstance(q, dict) or not str(q.get("query", "")).strip():
                continue
            rel = [str(x) for x in q.get("relevant_docs", []) if str(x).strip()]
            titles = [str(x).strip() for x in q.get("relevant_titles", []) if str(x).strip()]
            gold = [str(x) for x in q.get("gold_chunk_ids", []) if str(x).strip()]
            k = [int(x) for x in q.get("k", DEFAULT_K) if isinstance(x, int) and x > 0]
            if not k:
                k = list(DEFAULT_K)
            layer = str(q.get("layer") or "concept")
            if layer not in LAYERS:
                layer = "concept"
            norm.append({
                "id": str(q.get("id") or f"q{len(norm) + 1:03d}"),
                "query": str(q["query"]).strip(),
                "relevant_docs": rel,
                "relevant_titles": titles,
                "gold_chunk_ids": gold,
                "must_have_points": [str(x) for x in q.get("must_have_points", []) if str(x).strip()],
                "layer": layer,
                "scope": str(q.get("scope") or "unified"),
                "k": sorted(set(k)),
            })
        if not norm:
            return None
        return cls(queries=norm)


def resolve_eval_set() -> Path:
    """评估集路径：eval_set_path（相对数据根）→ 绝对路径。"""
    rel = runtime_settings.get("eval_set_path") or settings.eval_set_path
    p = Path(rel)
    return p if p.is_absolute() else settings.data_root / rel


def _relevant(hit: Any, relevant: list[str]) -> bool:
    """相关判定：命中块所属 doc 是否落在评估集的 relevant 标注内。"""
    return bool(relevant) and hit.doc_id in set(relevant)


def _relevant_units(hit: Any, gold_chunk_ids: list[str], relevant_docs: list[str]) -> bool:
    """单元级相关判定：优先 chunk 级 gold，其次 doc 级标注。"""
    if gold_chunk_ids:
        return hit.chunk_id in set(gold_chunk_ids)
    return _relevant(hit, relevant_docs)


def _hit_at_k(ranked: list[Any], relevant: list[str], k: int) -> int:
    """前 K 中是否至少命中一个相关 doc（0/1）。保留旧口径供测试与看板兼容。"""
    return int(any(_relevant(h, relevant) for h in ranked[:k]))


def _recall_at_k(ranked: list[Any], relevant: list[str], k: int) -> float:
    """Recall@K（doc 级）：前 K 命中的相关 doc 数 / 相关 doc 总数。

    与 hit@K 的区别：hit 只看「有没有」，recall 看「找回比例」；多相关文档时更有信息量。
    """
    total = len(set(relevant))
    if total == 0:
        return 0.0
    got = {h.doc_id for h in ranked[:k] if _relevant(h, relevant)}
    return len(got) / total


def _recall_at_k_units(ranked: list[Any], gold_chunk_ids: list[str],
                       relevant_docs: list[str], k: int) -> float:
    """Recall@K（单元级）：有 gold_chunk_ids 时按 chunk 计，否则按 doc 计。"""
    if gold_chunk_ids:
        gold = set(gold_chunk_ids)
        if not gold:
            return 0.0
        got = {h.chunk_id for h in ranked[:k] if h.chunk_id in gold}
        return len(got) / len(gold)
    return _recall_at_k(ranked, relevant_docs, k)


def _reciprocal_rank(ranked: list[Any], relevant: list[str]) -> float:
    """首个相关 doc 的倒数排名；无相关返回 0。"""
    rset = set(relevant)
    for i, h in enumerate(ranked, start=1):
        if h.doc_id in rset:
            return 1.0 / i
    return 0.0


def _reciprocal_rank_units(ranked: list[Any], gold_chunk_ids: list[str],
                           relevant_docs: list[str]) -> float:
    """单元级 MRR：有 gold chunk 时按 chunk 计，否则按 doc 计。"""
    if gold_chunk_ids:
        gold = set(gold_chunk_ids)
        for i, h in enumerate(ranked, start=1):
            if h.chunk_id in gold:
                return 1.0 / i
        return 0.0
    return _reciprocal_rank(ranked, relevant_docs)


def _ndcg_at_k(ranked: list[Any], relevant: list[str], k: int) -> float:
    """NDCG@K：二进制增益（相关=1），用理想排序归一（仅取有相关标注时计算）。"""
    if not relevant:
        return 0.0
    top = ranked[:k]
    dcg = sum((1.0 / math.log2(i + 1)) if _relevant(h, relevant) else 0.0
              for i, h in enumerate(top, start=1))
    rel_count = len(set(relevant))
    idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(k, rel_count) + 1))
    return dcg / idcg if idcg > 0 else 0.0


def _ndcg_at_k_units(ranked: list[Any], gold_chunk_ids: list[str],
                     relevant_docs: list[str], k: int) -> float:
    """单元级 NDCG@K（chunk 优先，否则 doc）。"""
    if gold_chunk_ids:
        gold = set(gold_chunk_ids)
        dcg = sum((1.0 / math.log2(i + 1)) if h.chunk_id in gold else 0.0
                  for i, h in enumerate(ranked[:k], start=1))
        ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(k, len(gold)) + 1))
        return dcg / ideal if ideal > 0 else 0.0
    return _ndcg_at_k(ranked, relevant_docs, k)


class ProductionRetriever:
    """生产链路检索：直接调用 search_service.unified_search（含个人层 FTS + LLMwiki + 图谱）。

    为什么单独加这一路：bm25/vector/hybrid 三个 Retriever 只覆盖 LLMwiki chunk，
    个人层（关于我、偏好、笔记）在这三路里永远 0 分，无法评估「更懂我」的效果。
    """

    def __init__(self, scope: str | None = None):
        self._scope = scope

    def retrieve(self, query: str, top_k: int = 5) -> list[Any]:
        from .. import search_service
        from ..protocols import Hit

        # 评测固定口径：不启用查询改写，避免开关变化让历史分数不可比
        res = search_service.unified_search(query, scope=self._scope or "unified",
                                            top_k=top_k, rewrite=False)
        hits: list[Hit] = []
        for h in res.get("hits", []):
            src = h.get("source") or {}
            doc_id = str(h.get("doc_id") or "")
            chunk_id = str(src.get("source_chunk_id") or doc_id)
            hits.append(Hit(
                doc_id=doc_id, chunk_id=chunk_id,
                kind=str(src.get("kind") or h.get("kind") or "personal"),
                content=str(h.get("snippet") or ""),
                meta={"title": h.get("title"), "source": src},
                score=float(h.get("score") or 0.0),
                source_path=str(src.get("source_path") or ""),
            ))
        return hits


def _percentile(values: list[float], p: float) -> float:
    """线性插值分位数（0<p<1）；空列表返回 0。"""
    if not values:
        return 0.0
    xs = sorted(values)
    if len(xs) == 1:
        return round(xs[0], 3)
    pos = (len(xs) - 1) * p
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return round(xs[lo], 3)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo), 3)


def _latency(values: list[float]) -> dict[str, float]:
    """延迟统计（毫秒）：mean / p50 / p95 / p99。"""
    if not values:
        return {"mean": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0}
    return {
        "mean": round(statistics.fmean(values), 3),
        "p50": _percentile(values, 0.50),
        "p95": _percentile(values, 0.95),
        "p99": _percentile(values, 0.99),
    }


def _query_scores(retriever: Any, q: dict[str, Any],
                  ks: list[int]) -> tuple[dict[str, float], float, list[Any]]:
    """单查询单检索器打分；返回 (分数, 耗时毫秒, 排名结果)。

    旧口径（hit@K / ndcg@K / mrr）保留；新口径增加 recall@K（单元级，chunk 优先）。
    排名结果一并返回，trace 复用同一次检索，避免重复调用（生产链路重复检索代价高）。
    """
    gold = q["gold_chunk_ids"]
    rel = q["relevant_docs"]
    max_k = max(ks)
    start = time.perf_counter()
    ranked = retriever.retrieve(q["query"], top_k=max_k)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    scores: dict[str, float] = {}
    for k in ks:
        scores[f"hit@{k}"] = float(_hit_at_k(ranked, rel, k))
        scores[f"recall@{k}"] = round(_recall_at_k_units(ranked, gold, rel, k), 4)
        scores[f"ndcg@{k}"] = round(_ndcg_at_k_units(ranked, gold, rel, k), 4)
    scores["mrr"] = round(_reciprocal_rank_units(ranked, gold, rel), 4)
    return scores, elapsed_ms, ranked


def _aggregate(per_query: list[dict[str, float]]) -> dict[str, float]:
    """对每个查询的分数求平均（无查询返回空 dict）。"""
    if not per_query:
        return {}
    keys = list(per_query[0].keys())
    out: dict[str, float] = {}
    for key in keys:
        vals = [pq.get(key, 0.0) for pq in per_query]
        out[key] = round(sum(vals) / len(vals), 4)
    return out


def _default_retrievers() -> dict[str, Callable[[str], Any]]:
    """默认四路：三路检索器 + 生产链路；生产链路按 query 的 scope 建实例。"""
    return {
        "bm25": lambda _scope: Bm25Retriever(),
        "vector": lambda _scope: VectorRetriever(),
        "hybrid": lambda _scope: HybridRrfRetriever([VectorRetriever(), Bm25Retriever()]),
        "production": lambda scope: ProductionRetriever(scope),
    }


def _resolve_relevant_titles(queries: list[dict[str, Any]]) -> None:
    """把 relevant_titles 就地解析成当前库的 doc_id，供 CI 用 seed 语料复现评估。

    为什么用标题：doc_id 是随机 uuid，评估集写死 ID 在重新 seed 的库上必然全部失配；
    标题是稳定锚点，解析不到时保持原样（该条按无相关文档处理，不虚构命中）。
    """
    titles = {t for q in queries for t in q.get("relevant_titles", [])}
    if not titles:
        return
    mapping: dict[str, str] = {}
    try:
        from ...db.database import db as _db
        with _db() as con:
            for title in titles:
                row = con.execute(
                    "SELECT id FROM documents WHERE title=? LIMIT 1", (title,)).fetchone()
                if row is not None:
                    mapping[title] = row["id"]
    except Exception:  # noqa: BLE001 库未就绪时不阻断评估（相关集为空即可）
        return
    for q in queries:
        ids = [mapping[t] for t in q.get("relevant_titles", []) if t in mapping]
        if ids:
            q["relevant_docs"] = list(dict.fromkeys([*q["relevant_docs"], *ids]))


def evaluate(eval_set: EvalSet | None = None,
             retrievers: list[str] | None = None,
             ks: list[int] | None = None,
             trace: bool = False,
             layers: list[str] | None = None) -> dict[str, Any]:
    """跑评估：返回逐检索器、逐层指标 + 延迟 +（可选）trace。

    参数：
    - retrievers：参与评估的检索器名（bm25/vector/hybrid/production），None=全部；
    - ks：评估的 K 列表，None=取自评估集（无标注时用 DEFAULT_BASELINE_KS）；
    - trace：是否返回逐 query 命中明细（默认关闭，避免响应过大）；
    - layers：只评估指定层（concept/identifier/multihop/personal/temporal）。
    """
    es = eval_set if eval_set is not None else EvalSet.load_from(resolve_eval_set())
    if es is None or not es.queries:
        return {"evaluated": False, "queries": 0,
                "per_retriever": {}, "per_layer": {}, "note": "未配置评估集或评估集为空"}

    queries = es.queries
    if layers:
        want = set(layers)
        queries = [q for q in queries if q["layer"] in want]
    if not queries:
        return {"evaluated": False, "queries": 0,
                "per_retriever": {}, "per_layer": {}, "note": "筛选后评估集为空"}

    _resolve_relevant_titles(queries)

    ks_norm = sorted({int(k) for k in (ks or []) if isinstance(k, int) and k > 0})
    if not ks_norm:
        # 旧评估集只给 [1,3,5]：保留原语义，同时补 10 让基线可看 recall@10
        ks_norm = sorted(set(DEFAULT_BASELINE_KS) | {k for q in queries for k in q["k"]})

    factories = _default_retrievers()
    selected = [n for n in (retrievers or list(factories)) if n in factories]
    if not selected:
        return {"evaluated": False, "queries": 0, "per_retriever": {}, "per_layer": {},
                "note": f"未知检索器：{retrievers}"}

    per_retriever: dict[str, dict[str, float]] = {}
    per_layer: dict[str, dict[str, dict[str, float]]] = {layer: {} for layer in LAYERS}
    latency: dict[str, dict[str, float]] = {}
    trace_out: list[dict[str, Any]] = []

    for name in selected:
        scores_all: list[dict[str, float]] = []
        times: list[float] = []
        layer_scores: dict[str, list[dict[str, float]]] = {layer: [] for layer in LAYERS}
        for q in queries:
            retr = factories[name](q["scope"])
            scores, ms, ranked = _query_scores(retr, q, ks_norm)
            scores_all.append(scores)
            times.append(ms)
            layer_scores[q["layer"]].append(scores)
            if trace:
                trace_out.append({
                    "id": q["id"], "query": q["query"], "layer": q["layer"],
                    "retriever": name,
                    "hits": [{
                        "doc_id": h.doc_id, "chunk_id": h.chunk_id, "title": (h.meta or {}).get("title"),
                        "score": round(float(h.score), 6),
                        "relevant": _relevant_units(h, q["gold_chunk_ids"], q["relevant_docs"]),
                    } for h in ranked[:max(ks_norm)]],
                })
        per_retriever[name] = _aggregate(scores_all)
        latency[name] = _latency(times)
        for layer, rows in layer_scores.items():
            if rows:
                per_layer[layer][name] = _aggregate(rows)

    layer_counts: dict[str, int] = {}
    for q in queries:
        layer_counts[q["layer"]] = layer_counts.get(q["layer"], 0) + 1

    out: dict[str, Any] = {
        "evaluated": True,
        "queries": len(queries),
        "ks": ks_norm,
        "layers": layer_counts,
        "per_retriever": per_retriever,
        "per_layer": per_layer,
        "latency_ms": latency,
        "note": None,
    }
    if trace:
        out["trace"] = trace_out
    return out


def metrics(eval_set: EvalSet | None = None, **kwargs: Any) -> dict[str, Any]:
    """向后兼容入口：默认跑全部检索器与评估集自带 K。

    旧调用 `metrics(None)` 的契约保持不变（evaluated/queries/per_retriever/note），
    新参数通过 kwargs 透传给 evaluate（见其文档）。
    """
    return evaluate(eval_set, **kwargs)
