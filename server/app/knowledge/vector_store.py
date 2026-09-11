"""向量存储抽象层：MVP 用 SQLite(chunks.vector) 实现余弦检索，预留 LanceDB 插槽。

对外只暴露 add / delete_by_doc / search，业务上层不感知底层实现（架构解耦、可迁移）。
"""
from __future__ import annotations

import json
import math
import struct
import uuid
from dataclasses import dataclass

from ..db import database as db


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


def _cos(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1e-9
    nb = math.sqrt(sum(y * y for y in b)) or 1e-9
    return dot / (na * nb)


def add_doc_vectors(doc_id: str, kind: str, chunks: list[tuple[str, dict, list[float]]]) -> None:
    """chunks: [(content, meta, vector)]"""
    with db.db() as con:
        for content, meta, vec in chunks:
            cid = uuid.uuid4().hex
            con.execute(
                "INSERT INTO chunks(id,doc_id,kind,content,meta,vector) VALUES(?,?,?,?,?,?)",
                (cid, doc_id, kind, content, json.dumps(meta, ensure_ascii=False), _pack(vec)),
            )


def delete_doc_vectors(doc_id: str) -> None:
    with db.db() as con:
        con.execute("DELETE FROM chunks WHERE doc_id=?", (doc_id,))


def delete_kind_vectors(doc_id: str, kind: str) -> None:
    """按 (doc_id, kind) 删除块集（精选模型下同 doc 可同时存在 raw_cut 与 compiled）。"""
    with db.db() as con:
        con.execute("DELETE FROM chunks WHERE doc_id=? AND kind=?", (doc_id, kind))


def mark_kind_superseded(doc_id: str, kind: str) -> None:
    """把某 doc 的某类块标记为已被编译产物取代（检索排除，保留原文兜底用）。"""
    with db.db() as con:
        for r in con.execute("SELECT id,meta FROM chunks WHERE doc_id=? AND kind=?", (doc_id, kind)).fetchall():
            meta = json.loads(r["meta"] or "{}")
            meta["superseded"] = 1
            con.execute("UPDATE chunks SET meta=? WHERE id=?", (json.dumps(meta, ensure_ascii=False), r["id"]))


def search(query_vec: list[float], kind: str | list[str] | None = None, top_k: int = 5,
           where: dict | None = None) -> list[VectorHit]:
    """全量余弦（MVP 数据量小足够；后续切 LanceDB 以接近 O(1) 近似检索）。
    kind 支持单值或列表（compiled/raw_cut 双类召回）。"""
    hits: list[VectorHit] = []
    with db.db() as con:
        if isinstance(kind, (list, tuple)):
            if not kind:
                return []
            placeholders = ",".join("?" for _ in kind)
            rows = con.execute(
                f"SELECT doc_id,id,kind,content,meta,vector FROM chunks WHERE kind IN ({placeholders})",
                tuple(kind),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT doc_id,id,kind,content,meta,vector FROM chunks WHERE (? IS NULL OR kind=?)",
                (kind, kind),
            ).fetchall()
    for r in rows:
        meta = json.loads(r["meta"] or "{}")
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
        score = _cos(query_vec, _unpack(r["vector"]))
        inc = 1.0
        if meta.get("is_code"):
            inc = 0.5  # 代码块降权
        hits.append(VectorHit(doc_id=r["doc_id"], chunk_id=r["id"], kind=r["kind"],
                              content=r["content"], meta=meta, score=score * inc))
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:top_k]


def clear_kind(kind: str) -> None:
    with db.db() as con:
        con.execute("DELETE FROM chunks WHERE kind=?", (kind,))