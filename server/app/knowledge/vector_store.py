"""向量存储抽象层：MVP 用 SQLite(chunks.vector) 实现余弦检索，预留 LanceDB 插槽。

对外只暴露 add / delete_by_doc / search，业务上层不感知底层实现（架构解耦、可迁移）。
"""
from __future__ import annotations

import json
import math
import struct
import threading
import uuid
from dataclasses import dataclass

from ..db import database as db

# P2-7 阶段 A：进程内向量缓存（不引入依赖）。
# 消灭每次检索的 SQL 全表取回 + json.loads + struct.unpack；写操作统一 bump 代数失效。
# 数据量小（单机个人库）时收益明显；超过 5k chunk 时可再评估 sqlite-vec（阶段 B，未启用）。
_CACHE: list[tuple] | None = None   # (doc_id, id, kind, content, meta, vec, norm)
_CACHE_GEN = 0
_CACHE_LOADED_GEN = -1
_CACHE_LOCK = threading.Lock()


def _invalidate() -> None:
    global _CACHE_GEN
    with _CACHE_LOCK:
        _CACHE_GEN += 1


@dataclass
class VectorHit:
    doc_id: str
    chunk_id: str
    kind: str
    content: str
    meta: dict
    score: float


def _pack(vec: list[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


def _unpack(blob: bytes) -> list[float]:
    return list(struct.unpack(f"<{len(blob) // 4}f", blob))


def add_doc_vectors(doc_id: str, kind: str, chunks: list[tuple[str, dict, list[float]]]) -> None:
    """chunks: [(content, meta, vector)]"""
    with db.db() as con:
        for content, meta, vec in chunks:
            cid = uuid.uuid4().hex
            con.execute(
                "INSERT INTO chunks(id,doc_id,kind,content,meta,vector) VALUES(?,?,?,?,?,?)",
                (cid, doc_id, kind, content, json.dumps(meta, ensure_ascii=False), _pack(vec)),
            )
    _invalidate()


def delete_doc_vectors(doc_id: str) -> None:
    with db.db() as con:
        con.execute("DELETE FROM chunks WHERE doc_id=?", (doc_id,))
    _invalidate()


def delete_kind_vectors(doc_id: str, kind: str) -> None:
    """按 (doc_id, kind) 删除块集（精选模型下同 doc 可同时存在 raw_cut 与 compiled）。"""
    with db.db() as con:
        con.execute("DELETE FROM chunks WHERE doc_id=? AND kind=?", (doc_id, kind))
    _invalidate()


def mark_kind_superseded(doc_id: str, kind: str) -> None:
    """把某 doc 的某类块标记为已被编译产物取代（检索排除，保留原文兜底用）。"""
    with db.db() as con:
        for r in con.execute("SELECT id,meta FROM chunks WHERE doc_id=? AND kind=?", (doc_id, kind)).fetchall():
            meta = json.loads(r["meta"] or "{}")
            meta["superseded"] = 1
            con.execute("UPDATE chunks SET meta=? WHERE id=?", (json.dumps(meta, ensure_ascii=False), r["id"]))
    _invalidate()


def _rows_snapshot() -> list[tuple]:
    """一次解析并缓存全部 chunk；写操作通过代数失效，下一次检索自动重载。"""
    global _CACHE, _CACHE_LOADED_GEN
    with _CACHE_LOCK:
        if _CACHE is not None and _CACHE_LOADED_GEN == _CACHE_GEN:
            return _CACHE
        gen = _CACHE_GEN
    with db.db() as con:
        rows = con.execute(
            "SELECT doc_id,id,kind,content,meta,vector FROM chunks").fetchall()
    parsed: list[tuple] = []
    for r in rows:
        try:
            meta = json.loads(r["meta"] or "{}")
        except Exception:  # noqa: BLE001 脏 meta 跳过该块，不影响其余检索
            continue
        vec = _unpack(r["vector"]) if r["vector"] else []
        norm = math.sqrt(sum(x * x for x in vec)) or 1e-9
        parsed.append((r["doc_id"], r["id"], r["kind"], r["content"], meta, vec, norm))
    with _CACHE_LOCK:
        # 加载期间若有写入（代数已变），本次结果仍可用，但下次会重新加载
        if _CACHE_GEN == gen:
            _CACHE, _CACHE_LOADED_GEN = parsed, gen
        return parsed


def search(query_vec: list[float], kind: str | list[str] | None = None, top_k: int = 5,
           where: dict | None = None) -> list[VectorHit]:
    """全量余弦（MVP 数据量小足够；后续切 LanceDB 以接近 O(1) 近似检索）。
    kind 支持单值或列表（compiled/raw_cut 双类召回）。P2-7：走进程内缓存 + 预计算范数。"""
    kinds = set(kind) if isinstance(kind, (list, tuple)) else ({kind} if kind else None)
    if kinds is not None and not kinds:
        return []
    q_norm = math.sqrt(sum(x * x for x in query_vec)) or 1e-9
    hits: list[VectorHit] = []
    for doc_id, cid, rkind, content, meta, vec, norm in _rows_snapshot():
        if kinds is not None and rkind not in kinds:
            continue
        if meta.get("superseded"):
            continue
        if where:
            skip = False
            for k, v in where.items():
                if meta.get(k) != v:
                    skip = True
                    break
            if skip:
                continue
        if not vec or len(vec) != len(query_vec):
            continue
        dot = sum(x * y for x, y in zip(query_vec, vec))
        score = dot / (q_norm * norm)
        inc = 0.5 if meta.get("is_code") else 1.0  # 代码块降权
        hits.append(VectorHit(doc_id=doc_id, chunk_id=cid, kind=rkind,
                              content=content, meta=meta, score=score * inc))
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:top_k]


def clear_kind(kind: str) -> None:
    with db.db() as con:
        con.execute("DELETE FROM chunks WHERE kind=?", (kind,))
    _invalidate()