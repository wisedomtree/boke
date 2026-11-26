"""记忆 v1 测试：类型分流审批 / 指纹去重 / 双时间轴失效 / 档案块 / 抽取 / Markdown 事实源。

验收：事实必须审批；偏好自动生效；冲突只失效不删除；注入块只含 active。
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


def _auth(c):
    t = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return {"Authorization": f"Bearer {t.json()['token']}"}


def test_memory_type_routing_and_profile(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _auth(c)
        c.get("/api/health")

        # 偏好：自动生效
        pref = c.post("/api/memory/items", headers=h, json={
            "type": "preference", "statement": "我喜欢深色主题和紧凑排版",
        }).json()
        assert pref["status"] == "active"

        # 事实：必须审批（pending），且不进入档案块
        fact = c.post("/api/memory/items", headers=h, json={
            "type": "fact", "statement": "我住在杭州", "source_ref": "manual",
        }).json()
        assert fact["status"] == "pending"
        block = c.get("/api/memory/profile", headers=h).json()["block"]
        assert "深色主题" in block and "杭州" not in block

        # 审批后进入档案块
        c.post(f"/api/memory/items/{fact['id']}/approve", headers=h)
        block = c.get("/api/memory/profile", headers=h).json()["block"]
        assert "杭州" in block

        # 指纹去重：同一句话再次写入不得新增
        before = c.get("/api/memory/status", headers=h).json()["total"]
        c.post("/api/memory/items", headers=h, json={
            "type": "preference", "statement": "我喜欢深色主题和紧凑排版",
        })
        assert c.get("/api/memory/status", headers=h).json()["total"] == before

        # 失效而不删除：保留历史，移出档案块
        c.post(f"/api/memory/items/{pref['id']}/invalidate", headers=h)
        block = c.get("/api/memory/profile", headers=h).json()["block"]
        assert "深色主题" not in block
        hist = c.get(f"/api/memory/items/{pref['id']}/history", headers=h).json()
        assert any(x["op"] == "INVALIDATE" for x in hist)

        # Markdown 事实源落盘
        assert (tmp_path / "memory" / "personal" / f"{fact['id']}.md").exists()
        # 从 Markdown 重建派生索引不报错
        rb = c.post("/api/memory/rebuild", headers=h).json()
        assert rb["rebuilt"] >= 2


def test_memory_extract_and_recall(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _auth(c)
        c.get("/api/health")
        r = c.post("/api/memory/extract", headers=h, json={
            "text": "我喜欢用 Vue 写前端。我住在杭州，平时使用 DeepSeek。",
            "source_ref": "note:x",
        }).json()
        assert r["created"] >= 2 and r["pending"] >= 1

        # 偏好自动 active，可被召回
        hits = c.get("/api/memory/recall", headers=h,
                     params={"q": "Vue 前端", "top_k": 3}).json()
        assert hits and any("Vue" in x["statement"] for x in hits)

        # 事实仍在审批队列
        pend = c.get("/api/memory/pending", headers=h).json()
        assert any("杭州" in x["statement"] for x in pend)
