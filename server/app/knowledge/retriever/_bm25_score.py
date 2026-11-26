"""LLMwiki 关键词打分与 chunk 读取（P0 收敛：BM25/关键词检索的唯一实现）。

从 search_service 迁出，供 `retriever.Bm25Retriever` 与 `search_service` 共用同一打分逻辑，
消除检索层的反向依赖与重复实现。行为与迁出前完全一致。
"""
from __future__ import annotations

import json

from ...db import database as db
from ..constants import KIND_COMPILED, KIND_RAW_CUT


def bm25_tokenize(query: str) -> list[str]:
    """把用户 query 切成检索 token：中文按单字、英文/数字按下划线词（与全链路分词一致）。"""
    import re
    q = (query or "").lower()
    return [t.lower() for t in re.findall(r"[\u4e00-\u9fa5]|[a-z0-9_]+", q) if t.strip()]


def score_tokens(content: str, tokens: list[str]) -> float:
    """对单块正文做 token 计数打分（不区分大小写）。"""
    low = (content or "").lower()
    return float(sum(low.count(t) for t in tokens))


def bm25_llmwiki(q_tokens: list[str], top_k: int) -> list[tuple[str, str, float]]:
    """对 LLMwiki chunk 做关键词计数打分（FTS 兜底轨），返回 [(doc_id, chunk_id, score)]。

    只召两类（compiled/raw_cut），排除被编译产物取代的 superseded 块；
    先用 SQL LIKE 初步过滤含任一 token 的 chunk，减少全表 Python 扫描。
    """
    scored: dict[str, tuple[str, float]] = {}  # chunk_id -> (doc_id, score)
    tokens = [t for t in q_tokens if t]
    if not tokens:
        return []
    or_like = " OR ".join(["content LIKE ?"] * len(tokens))
    params: list[str] = []
    for t in tokens:
        params += [f"%{t}%"]
    with db.db() as con:
        rows = con.execute(
            f"SELECT doc_id, id, content, meta FROM chunks "
            f"WHERE kind IN ('{KIND_COMPILED}','{KIND_RAW_CUT}') AND ({or_like})",
            params,
        ).fetchall()
    for r in rows:
        meta = json.loads(r["meta"] or "{}")
        if meta.get("superseded"):
            continue
        s = score_tokens(r["content"], tokens)
        if s:
            scored[r["id"]] = (r["doc_id"], s)
    ranked = sorted(scored.items(), key=lambda kv: kv[1][1], reverse=True)
    return [(v[0], k, v[1]) for k, v in ranked[:top_k]]


def fetch_chunk(chunk_id: str) -> "object | None":
    """按 chunk_id 取回 (doc_id, content, meta)；不存在返回 None（SimpleNamespace 便于消费）。"""
    with db.db() as con:
        row = con.execute(
            "SELECT doc_id,content,meta FROM chunks WHERE id=?", (chunk_id,),
        ).fetchone()
    if not row:
        return None
    from types import SimpleNamespace
    return SimpleNamespace(doc_id=row["doc_id"], content=row["content"],
                           meta=json.loads(row["meta"] or "{}"))


def fetch_chunks(chunk_ids: list[str]) -> dict[str, object]:
    """批量取回 chunk（P2-3）：一次 `WHERE id IN (...)`，替代逐条 fetch_chunk 的 N 次查询。

    返回 {chunk_id: SimpleNamespace(doc_id, content, meta)}；缺失的 id 不出现在结果里，
    由调用方跳过（与逐条版本语义一致）。
    """
    ids = [c for c in dict.fromkeys(chunk_ids or []) if c]
    if not ids:
        return {}
    from types import SimpleNamespace
    marks = ",".join("?" * len(ids))
    with db.db() as con:
        rows = con.execute(
            f"SELECT id,doc_id,content,meta FROM chunks WHERE id IN ({marks})", ids,
        ).fetchall()
    return {r["id"]: SimpleNamespace(doc_id=r["doc_id"], content=r["content"],
                                     meta=json.loads(r["meta"] or "{}")) for r in rows}