"""默认实现：图谱检索（GraphRetriever）。按 query 词在概念图上扩展相关节点。

基于 db 的 graph_nodes/graph_edges（tag/category/concept 关联），命中即返回一组概念 Hit。
"""
from __future__ import annotations

import re

from ...db import database as db
from ..protocols import Hit


class GraphRetriever:
    """概念召回：query token 命中节点标签（标题/别名），沿边扩充一跳邻居。"""

    def retrieve(self, query: str, top_k: int = 5) -> list[Hit]:
        tokens = [t.lower() for t in re.findall(r"[\u4e00-\u9fa5]|[a-z0-9_]+", (query or "").lower())
                  if t.strip()]
        if not tokens:
            return []
        hits: list[Hit] = []
        seen: set[str] = set()
        with db.db() as con:
            for r in con.execute("SELECT id,label,kind FROM graph_nodes").fetchall():
                label = r["label"] or ""
                if not any(t in label.lower() for t in tokens):
                    continue
                # 邻居概念（共现/关联）给一个稳定偏序分，不依赖图权重细节
                neigh = con.execute(
                    "SELECT n.label FROM graph_edges e JOIN graph_nodes n ON n.id=e.to_id "
                    "WHERE e.from_id=?", (r["id"],)).fetchall()
                score = 1.0 + 0.1 * min(len(neigh), 10)
                cid = f"graph:{r['id']}"
                if cid in seen:
                    continue
                seen.add(cid)
                hits.append(Hit(doc_id=r["id"], chunk_id=cid, kind="concept",
                                content=label or cid, score=score,
                                meta={"kind": "concept", "graph_node": r["kind"]}))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]