"""P4 六维质量回归：结构完整 / 域内聚可算 / 只读零异常 / 鉴权。

覆盖口径（阶段任务卡 P4 验收）：
  - `quality()` 恒返回 D1–D6 + diagnostics，任一维度数据不足时 value=None 而非抛异常；
  - 活跃域有 ≥2 primary 成员时 D5 域内聚为可比较浮点；
  - `/api/eval/quality` 整路由 require_author（未登录 401 / reader 403）。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")


from fastapi.testclient import TestClient

_KEYS = {"D1_coverage", "D2_freshness", "D3_connectivity",
         "D4_retrieval", "D5_cohesion", "D6_separation", "diagnostics"}


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    os.environ["BOKE_DISCOVERY_ENABLED"] = "0"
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


def _mkdoc(c: TestClient, h: dict, title: str, content: str, tags: list[str] | None = None) -> str:
    r = c.post("/api/kb/docs", json={
        "kind": "note", "title": title, "content": content, "tags": tags or []}, headers=h)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def test_quality_shape_and_cohesion(tmp_path):
    """构造一个含 2 名成员的活跃域，验证六维结构与 D5 可算。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        a = _mkdoc(c, h, "域内甲", "向量 检索 相似度 主题", ["检索"])
        b = _mkdoc(c, h, "域内乙", "向量 检索 语义 匹配", ["检索"])
        c.post("/api/domains", json={"name": "检索域"}, headers=h)
        for did in (a, b):
            c.post(f"/api/domains/doc/{did}/assign",
                   json={"domain": "检索域", "domains": []}, headers=h)

        q = c.get("/api/eval/quality", headers=h)
        assert q.status_code == 200, q.text
        data = q.json()
        assert set(data) == _KEYS

        d1 = data["D1_coverage"]
        assert d1["value"] is None or isinstance(d1["value"], float)
        assert isinstance(d1["raw_files"], int) and isinstance(d1["wiki_entries"], int)

        d2 = data["D2_freshness"]
        assert isinstance(d2["stale"], int) and isinstance(d2["total"], int)

        d3 = data["D3_connectivity"]
        assert d3["nodes"] >= 2
        assert isinstance(d3["avg_degree"], float) and isinstance(d3["island_rate"], float)

        assert "evaluated" in data["D4_retrieval"]           # 复用 metrics 口径

        # 活跃域 ≥2 成员 → 质心内聚可计算
        d5 = data["D5_cohesion"]
        assert d5["mean"] is not None and isinstance(d5["mean"], float)
        assert d5["domains"] and d5["domains"][0]["domain_id"]
        assert isinstance(data["D6_separation"]["domains"], list)
        assert isinstance(data["diagnostics"], list)


def test_quality_direct_call_never_raises_on_empty(tmp_path):
    """空库直接调用 quality()：六维齐全、全部降级为 None/0，不抛异常。"""
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge.evaluator.quality import quality
        data = quality()
        assert set(data) == _KEYS
        assert data["D1_coverage"]["value"] is None          # 无原文
        assert data["D5_cohesion"]["mean"] is None           # 无域
        assert data["D6_separation"]["mean"] is None


def test_quality_auth_guard(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        assert c.get("/api/eval/quality").status_code == 401
        _author(c)
        reader = c.post("/api/auth/register",
                        json={"username": "bob", "password": "secret1"}).json()["token"]
        assert c.get("/api/eval/quality", headers=_headers(reader)).status_code == 403
