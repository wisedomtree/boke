"""域发现 P3 回归：零依赖密度聚类 / 候选产出 / id 稳定 / 冷却 / 节流 / 不写事实源 / 鉴权。

覆盖口径（阶段任务卡 P3 验收）：
  - 默认零 token：不配置 LLM Key 也能产出候选域，且**不写任何事实源文件**；
  - id 稳定：重复发现，已采纳/已存在的候选 id 不变（代际杰卡德匹配）；
  - 冷却：被拒候选在冷却期内不被重建；
  - 门控：关闭/未达冷启动门槛时安静跳过，不抛异常；
  - `/api/domains/discover|assign` 整路由 require_author。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")

from fastapi.testclient import TestClient


def _fresh_client(tmp_path, *, min_docs: str = "3", enabled: str = "1") -> TestClient:
    """独立数据根 + 域发现参数（在重载 app 前注入环境变量，config 于导入时读取）。"""
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    os.environ["BOKE_DISCOVERY_MIN_DOCS"] = min_docs
    os.environ["BOKE_DISCOVERY_ENABLED"] = enabled
    os.environ["BOKE_DISCOVERY_THROTTLE"] = "0"
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _author(c: TestClient) -> str:
    return c.post("/api/auth/register",
                  json={"username": "alice", "password": "secret1"}).json()["token"]


# 两组高度重叠的语料：哈希向量下组内相似度高、组间低 → 应聚成 ≥2 簇
_GRAPH = "图 的 深度优先 遍历 广度优先 算法 节点 边 邻接矩阵 最短路径 拓扑排序 {n}"
_WEB = "前端 Vue 组件 响应式 数据 绑定 路由 状态 管理 页面 渲染 交互 {n}"


def _seed(c: TestClient, h: dict, count: int = 4) -> None:
    for i in range(count):
        c.post("/api/kb/docs", json={
            "kind": "note", "title": f"图论笔记 {i}",
            "content": _GRAPH.format(n=f"第{i}篇"), "tags": ["算法"]}, headers=h)
        c.post("/api/kb/docs", json={
            "kind": "note", "title": f"前端笔记 {i}",
            "content": _WEB.format(n=f"第{i}篇"), "tags": ["前端"]}, headers=h)


def test_discover_produces_candidates_without_writing_factsource(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.config import settings
        from app.db import database as db
        from app.knowledge import domain_discovery
        h = _headers(_author(c))
        c.get("/api/health")
        _seed(c, h)

        assert domain_discovery.has_discovery() is True
        before = set(settings.domains_dir.glob("*.md"))

        r = c.post("/api/domains/discover?force=true", headers=h)
        assert r.status_code == 200, r.text
        res = r.json()
        assert res["status"] == "ok", res
        assert res["clusters"] >= 2, res           # 两组语料应各成一簇
        assert res["candidates"] >= 2, res

        # 事实源未被触碰（自动机制永不写事实源）
        assert set(settings.domains_dir.glob("*.md")) == before

        # 候选可经 /suggest 读取（只读接口）
        sug = c.get("/api/domains/suggest", headers=h).json()
        assert sug["enabled"] is True
        assert len(sug["candidates"]) >= 2
        for cand in sug["candidates"]:
            assert cand["size"] >= 3
            assert "cohesion" in cand and "docs" in cand

        # auto 归属落派生表，且带置信度
        with db.db() as con:
            rows = con.execute(
                "SELECT role, confidence, source FROM domain_members WHERE source='auto'").fetchall()
        assert rows, "应有 auto 归属"
        assert all(r["source"] == "auto" for r in rows)
        assert any(r["role"] == "primary" for r in rows)
        assert all(0.0 <= r["confidence"] <= 1.0 for r in rows)


def test_discover_id_stable_across_reruns(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        _seed(c, h)
        c.post("/api/domains/discover?force=true", headers=h)
        ids1 = sorted(x["id"] for x in c.get("/api/domains/suggest", headers=h).json()["candidates"])
        assert ids1, "首次发现应有候选"

        c.post("/api/domains/discover?force=true", headers=h)
        ids2 = sorted(x["id"] for x in c.get("/api/domains/suggest", headers=h).json()["candidates"])
        assert ids1 == ids2, f"重算后候选 id 应稳定：{ids1} vs {ids2}"


def test_rejected_candidate_not_recreated_in_cooldown(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.db import database as db
        h = _headers(_author(c))
        c.get("/api/health")
        _seed(c, h)
        c.post("/api/domains/discover?force=true", headers=h)
        cands = c.get("/api/domains/suggest", headers=h).json()["candidates"]
        assert cands
        victim = cands[0]

        # 拒绝该候选（删域路由）→ 派生表进入 rejected 冷却态
        assert c.delete(f"/api/domains/{victim['id']}", headers=h).status_code == 204
        with db.db() as con:
            lc = con.execute("SELECT lifecycle FROM domains WHERE id=?",
                             (victim["id"],)).fetchone()
        assert lc["lifecycle"] == "rejected"

        # 再次发现：同名候选不应被重建
        c.post("/api/domains/discover?force=true", headers=h)
        names = {x["name"] for x in c.get("/api/domains/suggest", headers=h).json()["candidates"]}
        assert victim["name"] not in names


def test_discover_gates_disabled_and_below_min(tmp_path):
    with _fresh_client(tmp_path, enabled="0") as c:
        h = _headers(_author(c))
        c.get("/api/health")
        _seed(c, h)
        res = c.post("/api/domains/discover?force=true", headers=h).json()
        assert res["status"] == "skipped" and res["reason"] == "disabled"

    with _fresh_client(tmp_path / "b", min_docs="999") as c:
        h = _headers(_author(c))
        c.get("/api/health")
        _seed(c, h)
        res = c.post("/api/domains/discover?force=true", headers=h).json()
        assert res["status"] == "skipped" and res["reason"] == "below_min_docs"


def test_discover_auth_guard(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        assert c.post("/api/domains/discover", json={}).status_code == 401
        _author(c)
        reader = c.post("/api/auth/register",
                        json={"username": "bob", "password": "secret1"}).json()["token"]
        assert c.post("/api/domains/discover", json={},
                      headers=_headers(reader)).status_code == 403


def test_adopt_candidate_writes_factsource_and_promotes_members(tmp_path):
    """采纳候选域：沿用候选 id 落事实源，成员提升为 manual，且不再出现在候选列表。"""
    with _fresh_client(tmp_path) as c:
        from app.config import settings
        from app.db import database as db
        h = _headers(_author(c))
        c.get("/api/health")
        _seed(c, h)
        c.post("/api/domains/discover?force=true", headers=h)
        cands = c.get("/api/domains/suggest", headers=h).json()["candidates"]
        assert cands
        cand = cands[0]

        r = c.post(f"/api/domains/{cand['id']}/adopt", headers=h)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["id"] == cand["id"]                 # 身份不变量：沿用候选 id
        assert d["lifecycle"] == "active"
        assert (settings.domains_dir / f"{d['slug']}.md").exists()   # 已落 MD 事实源

        # 候选成员提升为 manual（脱离可重建派生）
        with db.db() as con:
            rows = con.execute(
                "SELECT doc_id, source FROM domain_members WHERE domain_id=?",
                (cand["id"],)).fetchall()
        assert rows and all(x["source"] == "manual" for x in rows)

        # 已采纳 → 不再是候选
        assert cand["id"] not in {
            x["id"] for x in c.get("/api/domains/suggest", headers=h).json()["candidates"]}
        # 幂等：重复采纳仍返回该正式域
        assert c.post(f"/api/domains/{cand['id']}/adopt", headers=h).json()["id"] == cand["id"]
        # 采纳不存在的候选 → 404
        assert c.post("/api/domains/dom_nope/adopt", headers=h).status_code == 404


def test_discovery_never_overwrites_manual_membership(tmp_path):
    """人工归属优先：自动发现命中的既有域不得把 manual 行翻转成 auto，也不得降级该域。"""
    with _fresh_client(tmp_path) as c:
        from app.config import settings
        from app.db import database as db
        h = _headers(_author(c))
        c.get("/api/health")
        _seed(c, h)
        # 手工建域并把全部图论笔记手工归入（manual 主域）
        dom = c.post("/api/domains", json={"name": "图论"}, headers=h).json()
        docs = c.get("/api/kb/docs", headers=h).json()
        graph_ids = [x["id"] for x in docs if x["title"].startswith("图论笔记")]
        for did in graph_ids:
            c.post(f"/api/domains/doc/{did}/assign",
                   json={"domain": "图论", "domains": []}, headers=h)

        # 触发发现：图论语料簇与手工域成员高度重叠 → 代际匹配命中该正式域
        c.post("/api/domains/discover?force=true", headers=h)

        with db.db() as con:
            # 1) 手工归属仍是 manual，未被 auto 覆盖
            rows = con.execute(
                "SELECT source FROM domain_members WHERE domain_id=? AND doc_id=?",
                (dom["id"], graph_ids[0])).fetchall()
            assert len(rows) == 1 and rows[0]["source"] == "manual"
            # 2) 该域未被降级为候选 / 覆写 slug
            lc = con.execute("SELECT lifecycle, slug FROM domains WHERE id=?",
                             (dom["id"],)).fetchone()
        assert lc["lifecycle"] == "active"
        assert lc["slug"] == dom["slug"]
        assert (settings.domains_dir / f"{dom['slug']}.md").exists()

