"""P4 检索扩展回归：域/标签作用域过滤 / hit_via 标注 / 图谱扩散 / 门禁。

覆盖口径（阶段任务卡 P4 验收）：
  - `scope=domain:<id|名称>` 仅返回该域（primary + secondary 且置信≥τ）成员条目；
  - `scope=tag:<名称>` 经标签关联过滤；
  - 命中标注 `domain`（主域）与 `hit_via`（keyword|vector|graph）；
  - `balanced` 档对命中做 1-hop 图谱扩散、`fast` 档跳过（保延迟）；
  - 私域 scope 走 `scope_guard`：未登录 401、非作者 403。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")


from fastapi.testclient import TestClient


def _fresh_client(tmp_path, *, mode: str = "balanced") -> TestClient:
    """独立数据根；检索测试不依赖域发现，故关闭发现以减少噪声。"""
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    os.environ["BOKE_DISCOVERY_ENABLED"] = "0"
    os.environ["BOKE_DISCOVERY_THROTTLE"] = "0"
    os.environ["BOKE_RETRIEVAL"] = mode
    os.environ["BOKE_TOP_K"] = "5"
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _author(c: TestClient) -> str:
    return c.post("/api/auth/register",
                  json={"username": "alice", "password": "secret1"}).json()["token"]


def _mkdoc(c: TestClient, h: dict, title: str, content: str, tags: list[str] | None = None) -> str:
    r = c.post("/api/kb/docs", json={
        "kind": "note", "title": title, "content": content, "tags": tags or []}, headers=h)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _hits(c: TestClient, h: dict, q: str, scope: str = "unified", mode: str | None = None) -> list[dict]:
    params = {"q": q, "scope": scope}
    if mode:
        params["mode"] = mode
    r = c.get("/api/search", params=params, headers=h)
    assert r.status_code == 200, r.text
    return r.json()["hits"]


def test_domain_scope_accepts_id_or_name(tmp_path):
    """域作用域：`domain:<id>` 与 `domain:<名称>` 等价，仅返回该域成员；未知域空结果。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        a = _mkdoc(c, h, "A 篇", "scopeonly alpha", ["标签甲"])
        b = _mkdoc(c, h, "B 篇", "scopeonly beta", ["标签乙"])
        c_doc = _mkdoc(c, h, "C 篇", "scopeonly gamma", [])
        dom = c.post("/api/domains", json={"name": "前端域"}, headers=h).json()
        for did in (a, b):
            assert c.post(f"/api/domains/doc/{did}/assign",
                          json={"domain": "前端域", "domains": []}, headers=h).status_code == 200

        # unified：三条都命中
        all_ids = {x["doc_id"] for x in _hits(c, h, "scopeonly", "unified")}
        assert {a, b, c_doc} <= all_ids

        by_name = _hits(c, h, "scopeonly", "domain:前端域")
        by_id = _hits(c, h, "scopeonly", f"domain:{dom['id']}")
        assert {x["doc_id"] for x in by_name} == {a, b}
        assert {x["doc_id"] for x in by_id} == {a, b}
        # 命中标注主域
        assert all(x["domain"] == "前端域" for x in by_name)
        assert all(x["hit_via"] == "keyword" for x in by_name)

        # 未知域 → 空允许集，语义明确地返回 0 命中
        assert _hits(c, h, "scopeonly", "domain:不存在域") == []


def test_tag_scope_filters_by_tag(tmp_path):
    """标签作用域：`tag:<名称>` 经 entry_tags 关联过滤。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        a = _mkdoc(c, h, "T1", "tagonly alpha", ["专题甲"])
        _mkdoc(c, h, "T2", "tagonly beta", ["专题乙"])
        got = _hits(c, h, "tagonly", "tag:专题甲")
        assert [x["doc_id"] for x in got] == [a]


def test_graph_expansion_balanced_but_not_fast(tmp_path):
    """图谱扩散：balanced 沿 [[链接]] 召回 1-hop 邻居（hit_via=graph），fast 档不扩散。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        s = _mkdoc(c, h, "StartNode", "graphseed token [[EndNode]]")
        e = _mkdoc(c, h, "EndNode", "plain unrelated text")   # 不含 graphseed

        bal = _hits(c, h, "graphseed", "unified", mode="balanced")
        ids = {x["doc_id"]: x for x in bal}
        assert s in ids and ids[s]["hit_via"] == "keyword"
        assert e in ids and ids[e]["hit_via"] == "graph"       # 由关联扩散命中

        fast = _hits(c, h, "graphseed", "unified", mode="fast")
        assert e not in {x["doc_id"] for x in fast}            # fast 档跳扩散


def test_private_scope_guard(tmp_path):
    """私域 scope 门禁：未登录 401；reader 403；作者放行。"""
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        assert c.get("/api/search", params={"q": "x", "scope": "unified"}).status_code == 401
        _author(c)
        reader = c.post("/api/auth/register",
                        json={"username": "bob", "password": "secret1"}).json()["token"]
        assert c.get("/api/search", params={"q": "x", "scope": "unified"},
                     headers=_headers(reader)).status_code == 403
        assert c.get("/api/search", params={"q": "x", "scope": "domain:任意"},
                     headers=_headers(reader)).status_code == 403
