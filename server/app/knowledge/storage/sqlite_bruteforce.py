"""零依赖向量存储：把现有 SQLite 全量余弦包成 VectorStorage 形状（默认实现，行为不变）。

语义等价于 vector_store.* 的既有实现，仅多一层命中断言（Hit），供框架上层统一消费。
"""
from __future__ import annotations

from typing import Any

from .. import vector_store
from ..protocols import Hit


class SqliteBruteforceStorage:
    backend = "bruteforce"

    def add(self, doc_id: str, kind: str,
            chunks: list[tuple[str, dict[str, Any], list[float]]]) -> None:
        vector_store.add_doc_vectors(doc_id, kind, chunks)

    def delete(self, doc_id: str) -> None:
        vector_store.delete_doc_vectors(doc_id)

    def delete_kind(self, doc_id: str, kind: str) -> None:
        vector_store.delete_kind_vectors(doc_id, kind)

    def mark_superseded(self, doc_id: str, kind: str) -> None:
        vector_store.mark_kind_superseded(doc_id, kind)

    def search(self, query_vec: list[float], kind: str | list[str] | None = None,
               top_k: int = 5, where: dict[str, Any] | None = None) -> list[Hit]:
        v_hits = vector_store.search(query_vec, kind=kind, top_k=top_k, where=where)
        return [Hit(doc_id=h.doc_id, chunk_id=h.chunk_id, kind=h.kind,
                    content=h.content, meta=h.meta, score=h.score,
                    source_path=h.meta.get("source_path", ""))
                for h in v_hits]

    def count(self, kind: str | None = None) -> int:
        from ...db import database as db
        with db.db() as con:
            if kind:
                row = con.execute("SELECT count(*) n FROM chunks WHERE kind=?", (kind,)).fetchone()
            else:
                row = con.execute("SELECT count(*) n FROM chunks").fetchone()
            return int(row["n"])