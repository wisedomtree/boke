"""Agent 观测面板接口：overview / runs / run detail / activity / feedback。

运行：server\\.venv\\Scripts\\python.exe -m pytest tests/test_agent_insights.py -q
口径：离线 demo 模式下 /api/agent/ask 也会落 agent_runs 与活动日志，可直接验证聚合。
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


def _author(c: TestClient) -> dict:
    c.get("/api/health")
    token = c.post("/api/auth/register",
                   json={"username": "alice", "password": "secret1"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_insights_require_author(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        for path in ("/api/agent/overview", "/api/agent/runs",
                     "/api/agent/activity", "/api/agent/architecture"):
            assert c.get(path).status_code == 401


def test_overview_runs_feedback_and_activity(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        ans = c.post("/api/agent/ask",
                     json={"query": "怎么整理笔记", "scope": "unified", "mode": "balanced"},
                     headers=h)
        assert ans.status_code == 200

        runs = c.get("/api/agent/runs?days=7", headers=h)
        assert runs.status_code == 200
        body = runs.json()
        assert body["total"] >= 1
        run = body["items"][0]
        assert run["trace_id"] and run["created_at"]
        assert isinstance(run["tool_calls"], list)

        detail = c.get(f"/api/agent/runs/{run['id']}", headers=h)
        assert detail.status_code == 200
        assert detail.json()["run"]["id"] == run["id"]

        fb = c.post(f"/api/agent/runs/{run['id']}/feedback",
                    json={"useful": True, "note": "示范"}, headers=h)
        assert fb.status_code == 200 and fb.json()["useful"] is True

        ov = c.get("/api/agent/overview?days=7", headers=h).json()
        assert ov["window_days"] == 7
        assert set(ov) >= {"capabilities", "skills", "tools", "budgets", "stats",
                           "top_tools", "skill_use", "activity"}
        assert ov["stats"]["runs"] >= 1
        assert ov["stats"]["feedback"]["useful"] == 1
        assert ov["skills"] and ov["tools"]                       # 能力清单同源下发
        assert ov["capabilities"]["mode"] in ("real", "demo")

        act = c.get("/api/agent/activity?days=7", headers=h).json()
        assert act["total"] >= 1
        assert act["items"][0]["title"]

        assert c.post("/api/agent/runs/not-exist/feedback",
                      json={"useful": False}, headers=h).status_code == 404

        arch = c.get("/api/agent/architecture", headers=h)
        assert arch.status_code == 200
        doc = arch.json()
        assert [l["id"] for l in doc["layers"]] == [
            "access", "runtime", "model", "tools", "memory", "governance", "storage"]
        assert len(doc["flow"]) == 8
        assert doc["security"] and doc["fallback"]
        assert doc["counts"]["agent_runs"] >= 1
        # 未实现项必须如实标注，面板不渲染成「已完成」
        tools_layer = next(l for l in doc["layers"] if l["id"] == "tools")
        planned = {i["name"] for i in tools_layer["items"] if i["status"] == "planned"}
        assert {"代码执行沙箱", "MCP 工具"} <= planned
