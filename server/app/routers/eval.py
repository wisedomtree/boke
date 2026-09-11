"""评估 API（M5）：健康度快照 + 检索质量指标（Hit@K/MRR/NDCG），只读。

看板以「健康度随每次重建/检索实时聚合」+「评估集手动 run」两部分组成；
所有能力零 LLM 成本，评估集缺失时各端点优雅降级，绝不抛异常。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..auth import require_author
from ..knowledge.evaluator.health import health as kb_health
from ..knowledge.evaluator.metrics import EvalSet, metrics, resolve_eval_set

router = APIRouter(prefix="/api/eval", tags=["eval"], dependencies=[Depends(require_author)])


@router.get("/health")
def eval_health():
    """健康度快照（索引代/向量/事实源覆盖/FTS/图谱/Git/重建历史）。"""
    return kb_health()


@router.get("/metrics")
def eval_metrics():
    """检索质量指标：对评估集跑 BM25/向量/混合 三路 Hit@K/MRR/NDCG。"""
    return metrics()


@router.get("/eval-set")
def eval_set_info():
    """评估集元信息：是否存在、相对数据根路径、查询数、相关标注 doc 数。"""
    from ..config import settings
    from pathlib import Path
    path = resolve_eval_set()
    es = EvalSet.load_from(path)
    rel: str | None = None
    try:
        rel = str(path.resolve().relative_to(settings.data_root))
    except ValueError:
        rel = "<评估集不在数据根内>"  # 避免向客户端暴露数据根外的绝对路径
    return {
        "configured": path.exists(),
        "path": rel,
        "queries": len(es.queries) if es else 0,
        "total_relevant_docs": sum(len(q["relevant_docs"]) for q in es.queries) if es else 0,
    }