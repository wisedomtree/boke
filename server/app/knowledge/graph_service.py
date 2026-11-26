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


_MAX_NODES = 240     # 渲染护栏：超限按度裁剪（按节点数线性增长的前端布局上限）


def _cap(nodes: list[dict], edges: list[dict], limit: int = _MAX_NODES) -> dict:
    """节点上限：超出则按度数（连接数）保留 top-N，并剪掉悬空边。

    度数天然反映「枢纽」——保留高连通节点能最大限度维持图谱可读性，
    比截断字典序更符合「先看主干」的渐进披露原则。
    """
    if len(nodes) <= limit:
        return {"nodes": nodes, "edges": edges}
    deg: Counter = Counter()
    for e in edges:
        deg[e["source"]] += 1
        deg[e["target"]] += 1
    nodes = sorted(nodes, key=lambda n: deg.get(n["id"], 0), reverse=True)[:limit]
    kept = {n["id"] for n in nodes}
    edges = [e for e in edges if e["source"] in kept and e["target"] in kept]
    return {"nodes": nodes, "edges": edges}


def _read() -> dict:
    with db.db() as con:
        nodes = con.execute("SELECT id,label,kind FROM graph_nodes").fetchall()
        edges = con.execute("SELECT from_id,to_id,weight FROM graph_edges").fetchall()
    return _cap(
        [{"id": r["id"], "label": r["label"], "kind": r["kind"], "weight": 1} for r in nodes],
        [{"source": r["from_id"], "target": r["to_id"], "weight": r["weight"]} for r in edges],
    )


def get() -> dict:
    nodes = _read()
    if not nodes["nodes"]:
        return rebuild()
    return nodes


def domain_view() -> dict:
    """域折叠视图（P5）：先聚合成**域节点**再渲染，规避条目级图谱的规模爆炸。

    节点 = 活跃域（weight = primary 成员数，代表域规模）；边 = `domain_edges`
    （跨域标签共现，已在重建时派生）。零 LLM、不新写状态——纯投影。
    孤立域（无边）也保留为节点，以呈现「尚未连通的域」。
    """
    with db.db() as con:
        domains = con.execute(
            "SELECT id,name FROM domains WHERE lifecycle='active'").fetchall()
        counts = con.execute(
            "SELECT domain_id, COUNT(*) n FROM domain_members WHERE role='primary' "
            "GROUP BY domain_id").fetchall()
        edges = con.execute(
            "SELECT from_domain,to_domain,weight FROM domain_edges").fetchall()
    weight = {r["domain_id"]: int(r["n"] or 0) for r in counts}
    nodes = [{"id": r["id"], "label": r["name"], "kind": "domain",
              "weight": weight.get(r["id"], 0)} for r in domains]
    return _cap(
        nodes,
        [{"source": r["from_domain"], "target": r["to_domain"], "weight": r["weight"]}
         for r in edges],
        limit=_MAX_NODES,
    )