"""评估 API（M5 / P0）：健康度快照 + 检索质量指标 + 分层评估 + 评估集引导生成。

看板以「健康度随每次重建/检索实时聚合」+「评估集手动 run」两部分组成；
所有指标零 LLM 成本，评估集缺失时各端点优雅降级，绝不抛异常。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ..auth import require_author
from ..knowledge.evaluator.health import health as kb_health
from ..knowledge.evaluator.metrics import EvalSet, metrics, resolve_eval_set
from ..knowledge.evaluator.quality import quality as kb_quality

router = APIRouter(prefix="/api/eval", tags=["eval"], dependencies=[Depends(require_author)])

# 评估集目标规模（knowledge-evolution-plan §8.1：先 120 条起步）
TARGET_QUERIES = 120


@router.get("/health")
def eval_health():
    """健康度快照（索引代/向量/事实源覆盖/FTS/图谱/Git/重建历史）。"""
    return kb_health()


@router.get("/quality")
def eval_quality():
    """六维质量（P4）：覆盖/新鲜/连通/精度/域内聚/域分离 + 域操作建议（零 LLM，只读）。"""
    return kb_quality()


@router.get("/metrics")
def eval_metrics():
    """检索质量指标（兼容旧看板）：对评估集跑 BM25/向量/混合 三路 Hit@K/MRR/NDCG。"""
    return metrics()


@router.get("/ops-summary")
def ops_summary(days: int = Query(default=7, ge=1, le=90)):
    """B-9 / D-7 量化汇总：内容量、索引量、LLM 延迟与 Token、访问量（只读，零 LLM）。

    口径固定为「最近 N 天 + 全库存量」，供汇报直接取数，避免每次手写 SQL 口径漂移。
    """
    from datetime import datetime, timedelta

    from ..db.database import db
    since = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    out: dict = {"window_days": days, "since": since}
    with db() as con:
        out["documents"] = {
            "total": int(con.execute("SELECT count(*) n FROM documents").fetchone()["n"]),
            "public": int(con.execute("SELECT count(*) n FROM documents WHERE public=1").fetchone()["n"]),
        }
        out["index"] = {
            "chunks": int(con.execute("SELECT count(*) n FROM chunks").fetchone()["n"]),
            "llmwiki_docs": int(con.execute("SELECT count(*) n FROM llmwiki_docs").fetchone()["n"]),
        }
        rows = con.execute(
            "SELECT service,status,latency_ms,tokens_in,tokens_out FROM ai_call_logs WHERE ts>=?",
            (since,)).fetchall()
        lat = sorted(int(r["latency_ms"] or 0) for r in rows if r["latency_ms"] is not None)
        p95 = lat[min(len(lat) - 1, int(round(0.95 * (len(lat) - 1))))] if lat else None
        out["llm"] = {
            "calls": len(rows),
            "ok": sum(1 for r in rows if r["status"] == "ok"),
            "demo": sum(1 for r in rows if r["status"] == "demo"),
            "error": sum(1 for r in rows if r["status"] == "error"),
            "latency_ms_avg": round(sum(lat) / len(lat), 1) if lat else None,
            "latency_ms_p95": p95,
            "tokens_in": sum(int(r["tokens_in"] or 0) for r in rows),
            "tokens_out": sum(int(r["tokens_out"] or 0) for r in rows),
        }
        pv = con.execute("SELECT count(*) n, count(DISTINCT visitor_id) uv"
                         " FROM page_views WHERE created_at>=?", (since,)).fetchone()
        out["traffic"] = {"pv": int(pv["n"]), "uv": int(pv["uv"])}
        out["activity"] = {
            "total": int(con.execute(
                "SELECT count(*) n FROM agent_activity_log WHERE ts>=?", (since,)).fetchone()["n"]),
            "failed": int(con.execute(
                "SELECT count(*) n FROM agent_activity_log WHERE ts>=? AND status='failed'",
                (since,)).fetchone()["n"]),
        }
    return out


class RunReq(BaseModel):
    """评估运行参数（P0）：可指定检索器、K 列表、分层，可选返回 trace。"""
    retrievers: list[str] | None = Field(
        default=None, description="bm25/vector/hybrid/production；None=全部")
    ks: list[int] | None = Field(default=None, description="评估的 K 列表；None=评估集自带")
    layers: list[str] | None = Field(
        default=None, description="concept/identifier/multihop/personal/temporal；None=全部")
    trace: bool = Field(default=False, description="是否返回逐 query 命中明细（响应较大）")


def _run_report(req: RunReq) -> dict:
    return metrics(retrievers=req.retrievers, ks=req.ks,
                   trace=req.trace, layers=req.layers)


@router.post("/run")
def eval_run(req: RunReq):
    """完整评估报告：逐检索器 + 逐层指标 + 延迟 P50/P95/P99 + 可选 trace。"""
    return _run_report(req)


@router.get("/eval-set")
def eval_set_info():
    """评估集元信息：是否存在、相对数据根路径、查询数、分层分布、目标缺口。"""
    from ..config import settings
    path = resolve_eval_set()
    es = EvalSet.load_from(path)
    rel: str | None = None
    try:
        rel = str(path.resolve().relative_to(settings.data_root))
    except ValueError:
        rel = "<评估集不在数据根内>"  # 避免向客户端暴露数据根外的绝对路径
    by_layer: dict[str, int] = {}
    total_chunks = 0
    if es:
        for q in es.queries:
            by_layer[q["layer"]] = by_layer.get(q["layer"], 0) + 1
            total_chunks += len(q["gold_chunk_ids"])
    return {
        "configured": path.exists(),
        "path": rel,
        "queries": len(es.queries) if es else 0,
        "total_relevant_docs": sum(len(q["relevant_docs"]) for q in es.queries) if es else 0,
        "total_gold_chunks": total_chunks,
        "by_layer": by_layer,
        "target": TARGET_QUERIES,
        "gap_to_target": max(0, TARGET_QUERIES - (len(es.queries) if es else 0)),
    }


class BootstrapReq(BaseModel):
    target: int = Field(default=TARGET_QUERIES, ge=1, le=1000)
    force: bool = Field(default=False, description="覆盖已有评估集（会冲掉人工标注，慎用）")


@router.post("/eval-set/bootstrap")
def eval_set_bootstrap(req: BootstrapReq):
    """从当前语料生成分层候选评估集（零 LLM；语料不足不虚构，返回 gap）。"""
    from ..knowledge.evaluator.eval_set_builder import bootstrap
    return bootstrap(target=req.target, force=req.force)
