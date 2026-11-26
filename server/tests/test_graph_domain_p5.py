"""P5 图谱域折叠回归：域视图投影 + 节点上限裁剪 + 鉴权。

覆盖口径（阶段任务卡 P5 验收）：
  - `GET /api/graph/domains` 以**活跃域**为节点（kind=domain，weight=primary 成员数）；
  - `domain_edges`（跨域标签共现）为边；孤立域也保留节点；
  - `_cap` 超限按度数保留 top-N 并剪掉悬空边（前端渲染护栏）；
  - 整路由 require_author：未登录 401、reader 403。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")


from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _author(c: TestClient) -> str:
    return c.post("/api/auth/register",
                  json={"username": "alice", "password": "secret1"}).json()["token"]


def test_cap_trims_by_degree(tmp_path):
    """节点上限：超限按度数保留 top-N，且不保留悬空边。"""
    from app.knowledge import graph_service
    nodes = [{"id": f"n{i}", "label": f"n{i}", "kind": "tag", "weight": 1} for i in range(5)]
    # n0 为枢纽（连 3 条），n1~n4 各仅 1 条
    edges = [
        {"source": "n0", "target": "n1", "weight": 1},
        {"source": "n0", "target": "n2", "weight": 1},
        {"source": "n0", "target": "n3", "weight": 1},
        {"source": "n1", "target": "n2", "weight": 1},
    ]
    out = graph_service._cap(nodes, edges, limit=3)
    kept = {n["id"] for n in out["nodes"]}
    assert len(out["nodes"]) == 3
    assert "n0" in kept                       # 度数最高，必留
    # 所有边两端都在保留集内（无悬空边）
    assert all(e["source"] in kept and e["target"] in kept for e in out["edges"])
    # 未超限时原样返回
    same = graph_service._cap(nodes[:2], edges[:1], limit=10)
    assert len(same["nodes"]) == 2 and len(same["edges"]) == 1


def test_domain_view_folds_active_domains(tmp_path):
    """域折叠视图：活跃域成节点（weight=primary 成员数），跨域共现成边。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        d1 = c.post("/api/domains", json={"name": "前端域"}, headers=h).json()
        d2 = c.post("/api/domains", json={"name": "后端域"}, headers=h).json()
        # 两域共享标签「工程」，各带一个独有标签 → 形成一条跨域边
        c.post("/api/kb/docs", json={"kind": "note", "title": "A", "content": "x",
                                     "domain": "前端域", "tags": ["工程", "样式"]}, headers=h)
        c.post("/api/kb/docs", json={"kind": "note", "title": "B", "content": "y",
                                     "domain": "后端域", "tags": ["工程", "接口"]}, headers=h)
        # 重建域派生索引（校 domain_edges）
        assert c.post("/api/domains/rebuild", headers=h).status_code == 200

        g = c.get("/api/graph/domains", headers=h).json()
        nodes = {n["id"]: n for n in g["nodes"]}
        assert d1["id"] in nodes and d2["id"] in nodes
        assert all(n["kind"] == "domain" for n in g["nodes"])
        assert nodes[d1["id"]]["weight"] == 1 and nodes[d2["id"]]["weight"] == 1
        # 共享标签 → 至少一条域间边
        pairs = {frozenset((e["source"], e["target"])) for e in g["edges"]}
        assert frozenset((d1["id"], d2["id"])) in pairs


def test_domain_view_keeps_isolated_domain(tmp_path):
    """孤立域（无边）也保留为节点，呈现「尚未连通的域」。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        d = c.post("/api/domains", json={"name": "孤岛域"}, headers=h).json()
        c.post("/api/kb/docs", json={"kind": "note", "title": "C", "content": "z",
                                     "domain": "孤岛域"}, headers=h)
        assert c.post("/api/domains/rebuild", headers=h).status_code == 200
        g = c.get("/api/graph/domains", headers=h).json()
        ids = {n["id"] for n in g["nodes"]}
        assert d["id"] in ids
        assert g["edges"] == [] or all(d["id"] not in (e["source"], e["target"])
                                       for e in g["edges"])


def test_graph_auth_guard(tmp_path):
    """图谱路由鉴权：未登录 401；reader 403；作者放行。"""
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        assert c.get("/api/graph/domains").status_code == 401
        assert c.get("/api/graph").status_code == 401
        author = _headers(_author(c))
        reader = c.post("/api/auth/register",
                        json={"username": "bob", "password": "secret1"}).json()["token"]
        assert c.get("/api/graph/domains", headers=_headers(reader)).status_code == 403
        assert c.get("/api/graph/domains", headers=author).status_code == 200
