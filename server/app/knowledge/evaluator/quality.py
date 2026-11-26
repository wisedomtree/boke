"""六维质量模型（knowledge-system-blueprint v1.0 / P4 / §7）。

零 LLM 成本、可随时聚合的**只读事后诊断**；明确**不作为域发现的内环输入**
（避免「评估 ↔ 域划分」循环依赖与振荡，§4.4 冷却期）。

| 维度 | 定义 | 口径 |
| :--- | :--- | :--- |
| D1 覆盖度 | 事实源被编译（wiki 词条 / 原文） | `index_manifest` wiki÷raw |
| D2 新鲜度 | 索引相对事实源的时延 | `documents.updated_at` 晚于最近索引完成时间的条目占比 |
| D3 连通度 | 条目级链接是否成网 | `links`（已解析）平均度 `2E/V` + **孤岛率** |
| D4 检索精度 | 找到相关内容的能力 | 复用 `metrics.py`（Hit@K/MRR/NDCG；未配置评估集→未评估） |
| D5 域内聚度 | 域内是否同质 | 域内 primary 成员向量质心平均余弦 η |
| D6 域分离度 | 域间是否可区分 | `1 − 域中心间最大余弦` |

**软约束**：D5 低于阈值 → 标记「可考虑 split」；D6 低于阈值 → 标记「可考虑 merge」。
标记只是建议，采纳与否由用户拍板（第四道闸门）。

统一出口 `quality()`；同时经 `evaluator.get_evaluator()` 门面暴露。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ...db import database as db
from .. import embedder, personal_service
from ..domain_discovery import _centroid, _doc_embed_text, _dot
from . import health as _health
from . import metrics as _metrics

# 诊断阈值（经验值，仅用于「产生建议标记」，不影响任何计算口径）
_COHESION_LOW = 0.35      # D5 低于此值：域内不够同质 → 可考虑 split
_SEPARATION_LOW = 0.20    # D6 低于此值：域间难以区分 → 可考虑 merge
_EXEMPLAR_LIMIT = 12      # 每域参与计算的成员上限（控 O(n²)，只求稳定诊断值）


# ---------- 工具 ----------

def _parse_iso(s: str | None) -> datetime | None:
    """宽松解析 ISO 时间：naive 视为本地时区，统一为 aware 以便跨时区比较。"""
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt.astimezone() if dt.tzinfo is None else dt


def _mean(vals: list[float]) -> float | None:
    return round(sum(vals) / len(vals), 4) if vals else None


# ---------- 各维度 ----------

def _coverage() -> dict[str, Any]:
    """D1 覆盖度：wiki 词条数 / 原文文件数（无原文时 value=None）。"""
    raw = _health.manifest_scan_kind("raw")
    wiki = _health.manifest_scan_kind("wiki")
    return {"value": round(wiki / raw, 4) if raw else None,
            "raw_files": raw, "wiki_entries": wiki}


def _freshness() -> dict[str, Any]:
    """D2 新鲜度：`updated_at` 晚于最近索引完成时间的条目占比（无索引记录时 None）。"""
    with db.db() as con:
        try:
            meta = con.execute(
                "SELECT finished_at FROM index_meta ORDER BY version DESC LIMIT 1").fetchone()
        except Exception:  # noqa: BLE001 旧库未迁移兜底
            meta = None
        rows = con.execute("SELECT updated_at FROM documents").fetchall()
    total = len(rows)
    indexed = _parse_iso(meta["finished_at"]) if meta else None
    if indexed is None or not total:
        return {"value": None, "stale": 0, "total": total,
                "indexed_at": (meta["finished_at"] if meta else None)}
    stale = sum(1 for r in rows if (_parse_iso(r["updated_at"]) or indexed) > indexed)
    return {"value": round(1 - stale / total, 4), "stale": stale, "total": total,
            "indexed_at": meta["finished_at"]}


def _connectivity() -> dict[str, Any]:
    """D3 连通度：条目级链接网的平均度与孤岛率（仅计已解析命中的链接）。"""
    with db.db() as con:
        v = int(con.execute("SELECT COUNT(*) n FROM documents").fetchone()["n"])
        e = int(con.execute(
            "SELECT COUNT(*) n FROM links WHERE to_doc IS NOT NULL").fetchone()["n"])
        islands = int(con.execute(
            "SELECT COUNT(*) n FROM documents d WHERE NOT EXISTS("
            "  SELECT 1 FROM links l WHERE l.to_doc=d.id"
            "    OR (l.from_doc=d.id AND l.to_doc IS NOT NULL)"
            ")").fetchone()["n"])
    return {"nodes": v, "edges": e,
            "avg_degree": round(2 * e / v, 4) if v else 0.0,
            "island_rate": round(islands / v, 4) if v else 0.0,
            "islands": islands}


def _domain_member_vectors() -> dict[str, dict[str, Any]]:
    """活跃域的 primary 成员 → 向量（每域限量，返回 {domain_id: {name, vecs}}）。"""
    with db.db() as con:
        rows = con.execute(
            "SELECT d.id AS did, d.name AS name, dm.doc_id AS doc_id "
            "FROM domains d JOIN domain_members dm ON dm.domain_id=d.id "
            "WHERE d.lifecycle='active' AND dm.role='primary' "
            "ORDER BY d.id, dm.confidence DESC").fetchall()
    grouped: dict[str, dict[str, Any]] = {}
    for r in rows:
        g = grouped.setdefault(r["did"], {"name": r["name"] or "", "vecs": [], "docs": []})
        if len(g["docs"]) >= _EXEMPLAR_LIMIT:
            continue
        doc = personal_service.get_doc(r["doc_id"], include_body=True)
        if doc is None:
            continue
        g["vecs"].append(embedder.embed(_doc_embed_text(doc)))
        g["docs"].append(r["doc_id"])
    return grouped


def _cohesion_and_separation() -> tuple[dict[str, Any], dict[str, Any], list[dict]]:
    """D5 域内聚 / D6 域分离：由成员向量现算（零 LLM），并产出诊断建议。"""
    grouped = _domain_member_vectors()
    centers: dict[str, list[float]] = {}
    d5_rows: list[dict] = []
    for did, g in grouped.items():
        if len(g["vecs"]) < 2:
            continue
        c = _centroid(g["vecs"])
        centers[did] = c
        d5_rows.append({"domain_id": did, "name": g["name"], "members": len(g["vecs"]),
                        "cohesion": round(sum(_dot(c, v) for v in g["vecs"]) / len(g["vecs"]), 4)})
    d5_rows.sort(key=lambda r: r["cohesion"])

    ids = list(centers)
    d6_rows: list[dict] = []
    for did in ids:
        sims = [_dot(centers[did], centers[other]) for other in ids if other != did]
        sep = 1 - max(sims) if sims else None       # 单域无对比对象 → 不评估
        d6_rows.append({"domain_id": did, "name": grouped[did]["name"],
                        "separation": round(sep, 4) if sep is not None else None})
    d6_rows.sort(key=lambda r: (r["separation"] is None, r["separation"]))

    d5 = {"mean": _mean([r["cohesion"] for r in d5_rows]), "domains": d5_rows,
          "threshold": _COHESION_LOW}
    d6 = {"mean": _mean([r["separation"] for r in d6_rows if r["separation"] is not None]),
          "domains": d6_rows, "threshold": _SEPARATION_LOW}

    diag: list[dict] = []
    for r in d5_rows:
        if r["cohesion"] < _COHESION_LOW:
            diag.append({"level": "info", "kind": "split", "domain_id": r["domain_id"],
                         "message": f"「{r['name']}」内聚度 {r['cohesion']:.2f} 偏低，可考虑拆分"})
    for r in d6_rows:
        if r["separation"] is not None and r["separation"] < _SEPARATION_LOW:
            diag.append({"level": "info", "kind": "merge", "domain_id": r["domain_id"],
                         "message": f"「{r['name']}」分离度 {r['separation']:.2f} 偏低，可考虑与近邻域合并"})
    return d5, d6, diag


# ---------- 统一出口 ----------

def quality() -> dict[str, Any]:
    """六维质量快照（只读、零 LLM）。任何维度数据不足时该维度 value=None，绝不抛异常。"""
    d1 = _coverage()
    d2 = _freshness()
    d3 = _connectivity()
    try:
        d4 = _metrics.metrics()
    except Exception as e:  # noqa: BLE001 评估集/检索异常不影响其余维度
        d4 = {"evaluated": False, "queries": 0, "per_retriever": {},
              "note": f"评估失败：{str(e)[:120]}"}
    try:
        d5, d6, diag = _cohesion_and_separation()
    except Exception as e:  # noqa: BLE001 向量异常降级为空诊断
        d5 = {"mean": None, "domains": [], "threshold": _COHESION_LOW}
        d6 = {"mean": None, "domains": [], "threshold": _SEPARATION_LOW}
        diag = [{"level": "warn", "kind": "error", "domain_id": "",
                 "message": f"域质量计算失败：{str(e)[:120]}"}]
    return {
        "D1_coverage": d1,
        "D2_freshness": d2,
        "D3_connectivity": d3,
        "D4_retrieval": d4,
        "D5_cohesion": d5,
        "D6_separation": d6,
        "diagnostics": diag,
    }


__all__ = ["quality"]
