"""默认实现：图谱检索（GraphRetriever）。按 query 词在概念图上扩展相关节点。

基于 db 的 graph_nodes/graph_edges（tag/category/concept 关联），命中即返回一组概念 Hit。
另提供条目级 1-hop 邻居扩散（`neighbor_doc_ids`），供统一检索在 balanced/quality 档做召回扩展。
"""
from __future__ import annotations

import re
from collections import Counter

from ...db import database as db
from ..protocols import Hit


def neighbor_doc_ids(doc_ids: list[str], limit: int = 10) -> list[str]:
    """条目级 1-hop 邻居（P4 检索扩散）：沿 `links` 双向取邻居，按与种子集的连接数降序。

    仅用**已解析命中**的链接（to_doc 非空），排除种子自身；标签/域间边不在此处扩散
    （域间关系交由图谱视图聚合，避免检索层跨层耦合）。
    """
    seeds = [d for d in dict.fromkeys(doc_ids) if d]
    if not seeds:
        return []
    ph = ",".join("?" * len(seeds))
    with db.db() as con:
        rows = con.execute(
            f"SELECT to_doc AS nb FROM links WHERE from_doc IN ({ph}) AND to_doc IS NOT NULL "
            f"UNION ALL SELECT from_doc AS nb FROM links WHERE to_doc IN ({ph})",
            (*seeds, *seeds)).fetchall()
    counts: Counter = Counter(r["nb"] for r in rows)
    for s in seeds:
        counts.pop(s, None)
    return [nb for nb, _n in counts.most_common(limit)]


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