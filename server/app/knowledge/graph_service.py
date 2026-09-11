"""简单知识图谱：从个人层 frontmatter(tags/category) 与 LLMwiki wiki 词条提取节点/边。

MVP 级别（架构决策：完整 Louvain 社区检测类后置）。数据可由本模块重建。
"""
from __future__ import annotations

import hashlib
from collections import Counter

from ..db import database as db
from . import personal_service


def _node_id(label: str, kind: str) -> str:
    return hashlib.md5(f"{kind}:{label}".encode("utf-8")).hexdigest()[:16]


def rebuild() -> dict:
    """重建图谱：主题 = 分类 | 标签 | wiki 词条；边 = 同文档共现。"""
    edges: Counter = Counter()
    node_meta: dict[str, tuple[str, str]] = {}  # id -> (label, kind)

    def bump(label: str, kind: str):
        if not label:
            return
        nid = _node_id(label, kind)
        node_meta.setdefault(nid, (label, kind))
        return nid

    # 个人层：分类与标签
    for d in personal_service.list_docs():
        nodes = []
        cat = bump(d.category, "category")
        if cat:
            nodes.append(cat)
        for t in d.tags:
            tag = bump(t, "tag")
            if tag:
                nodes.append(tag)
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                edges[(nodes[i], nodes[j])] += 1

    # wiki 词条作为 topic 节点，与其共现标签相连（简化：词条→其文件名关键词）
    from . import llmwiki_service
    for entry in llmwiki_service.read_wiki_entries():
        topic = bump(entry["title"], "topic")
        if topic is None:
            continue
        # 从内容提取常见词作为关联概念（超简）
        import re
        words = re.findall(r"[\u4e00-\u9fa5]{2,4}|[A-Za-z][A-Za-z0-9_]{3,}", entry["content"])
        common = Counter(w for w in words if not w.startswith("#"))
        for w, _c in common.most_common(2):
            wn = bump(w, "concept")
            if wn and wn != topic:
                edges[(topic, wn)] += 1

    with db.db() as con:
        con.execute("DELETE FROM graph_nodes")
        con.execute("DELETE FROM graph_edges")
        weight_cnt = Counter()
        for nid, (label, kind) in node_meta.items():
            con.execute("INSERT INTO graph_nodes(id,label,kind) VALUES(?,?,?)",
                        (nid, label, kind))
        for (a, b), w in edges.items():
            con.execute("INSERT INTO graph_edges(from_id,to_id,weight) VALUES(?,?,?)",
                        (a, b, w))
    return _read()


def _read() -> dict:
    with db.db() as con:
        nodes = con.execute("SELECT id,label,kind FROM graph_nodes").fetchall()
        edges = con.execute("SELECT from_id,to_id,weight FROM graph_edges").fetchall()
    return {
        "nodes": [{"id": r["id"], "label": r["label"], "kind": r["kind"], "weight": 1}
                  for r in nodes],
        "edges": [{"source": r["from_id"], "target": r["to_id"], "weight": r["weight"]}
                  for r in edges],
    }


def get() -> dict:
    nodes = _read()
    if not nodes["nodes"]:
        return rebuild()
    return nodes