"""检索质量评估：固定评估集 + 零 LLM 指标（Hit@K / MRR / NDCG，ADR-6）。

对 BM25 / 向量 / 混合 三路各跑一遍，得到可横向对比的分数，
支撑「整个知识库效果数据化了解」（M5）。评估集是用户维护的 JSON，
包含查询与「相关 doc_id」标注；相关判定基于 Hit.doc_id，成本为零 LLM。
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ... import runtime_settings
from ...config import settings
from ..retriever import Bm25Retriever, HybridRrfRetriever, VectorRetriever

DEFAULT_K = (1, 3, 5)


@dataclass
class EvalSet:
    """解析后的评估集：{doc_id: 该 query 命中即为相关的 doc_id 集合}。"""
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
            rel = list(q.get("relevant_docs", []))
            k = [int(k) for k in q.get("k", DEFAULT_K) if isinstance(k, int) and k > 0]
            if not k:
                k = list(DEFAULT_K)
            norm.append({"query": str(q["query"]).strip(),
                         "relevant_docs": rel, "k": k})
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


def _hit_at_k(ranked: list[Any], relevant: list[str], k: int) -> int:
    """前 K 中是否至少命中一个相关 doc（0/1）。"""
    return int(any(_relevant(h, relevant) for h in ranked[:k]))


def _reciprocal_rank(ranked: list[Any], relevant: list[str]) -> float:
    """首个相关 doc 的倒数排名；无相关返回 0。"""
    rset = set(relevant)
    for i, h in enumerate(ranked, start=1):
        if h.doc_id in rset:
            return 1.0 / i
    return 0.0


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


def _single_query_scores(retriever: Any, query: str, relevant: list[str],
                         ks: list[int]) -> dict[str, float]:
    max_k = max(ks)
    ranked = retriever.retrieve(query, top_k=max_k)
    scores: dict[str, float] = {}
    for k in ks:
        scores[f"hit@{k}"] = float(_hit_at_k(ranked, relevant, k))
        scores[f"ndcg@{k}"] = round(_ndcg_at_k(ranked, relevant, k), 4)
    scores["mrr"] = round(_reciprocal_rank(ranked, relevant), 4)
    return scores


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


def metrics(eval_set: EvalSet | None = None) -> dict[str, Any]:
    """跑三路检索（BM25 / 向量 / 混合）的 Hit@K/MRR/NDCG。

    返回 {evaluated, queries, per_retriever: {bm25: {...}, vector: {...}, hybrid: {...}}}。
    评估集缺失或为空时 evaluated=False（看板显示「未配置评估集」，不报错）。
    """
    es = eval_set if eval_set is not None else EvalSet.load_from(resolve_eval_set())
    if es is None or not es.queries:
        return {"evaluated": False, "queries": 0,
                "per_retriever": {}, "note": "未配置评估集或评估集为空"}

    retrievers = {
        "bm25": Bm25Retriever(),
        "vector": VectorRetriever(),
        "hybrid": HybridRrfRetriever([VectorRetriever(), Bm25Retriever()]),
    }
    per: dict[str, dict[str, float]] = {}
    for name, retr in retrievers.items():
        per_query: list[dict[str, float]] = []
        for q in es.queries:
            per_query.append(_single_query_scores(
                retr, q["query"], q["relevant_docs"], q["k"]))
        per[name] = _aggregate(per_query)
    return {"evaluated": True, "queries": len(es.queries),
            "per_retriever": per, "note": None}