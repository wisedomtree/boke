"""v2.0 M2：Agent 运维层（权限矩阵 / 工具收窄 / 写策略 / 活动日志 / 可信度与降级）。

验收对应计划 M2：GET/PUT ops 往返与范围校验、confirm 拒绝无副作用、
活动日志一次运行一条、demo done 带 trust/degraded_reason。
"""
from __future__ import annotations

import asyncio
import os
import sys

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")

from fastapi.testclient import TestClient


def _fresh_client(tmp_path):
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _auth(c):
    t = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return {"Authorization": f"Bearer {t.json()['token']}"}


def test_ops_get_and_put_roundtrip(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        g = c.get("/api/ai/ops", headers=h)
        assert g.status_code == 200
        body = g.json()
        assert body["writePolicy"] in ("blocked", "confirm", "auto")
        assert "general_qa" in body["effectiveTools"]
        assert body["budget"]["maxSteps"] >= 1

        r = c.put("/api/ai/ops", headers=h, json={
            "writePolicy": "blocked",
            "budget": {"maxSteps": 4, "retryAttempts": 1},
        })
        assert r.status_code == 200
        out = r.json()
        assert out["writePolicy"] == "blocked"
        assert out["budget"]["maxSteps"] == 4
        # blocked 时写工具从有效工具集中移除
        assert "kb_ingest_into_wiki" not in out["effectiveTools"]["general_qa"]
        assert "kb_search" in out["effectiveTools"]["general_qa"]

        # 越界与未知工具必须拒绝
        assert c.put("/api/ai/ops", headers=h,
                     json={"budget": {"maxSteps": 999}}).status_code == 400
        assert c.put("/api/ai/ops", headers=h,
                     json={"toolsDisabled": ["not_a_tool"]}).status_code == 400


def test_tool_narrowing_respects_disabled(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        r = c.put("/api/ai/ops", headers=h,
                  json={"writePolicy": "confirm", "allowWrite": True,
                        "toolsDisabled": ["kb_search"]})
        assert r.status_code == 200
        assert "kb_search" not in r.json()["effectiveTools"]["general_qa"]
        from app.ai import skills
        assert "kb_search" not in skills.effective_tool_names("general_qa")


def test_confirm_write_queues_without_side_effect(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app import runtime_settings
        runtime_settings.set_many({"agent_allow_write": True,
                                   "agent_write_policy": "confirm"})
        from app.ai import tools
        tools.reset_sources()  # 同时清空待确认队列
        out = asyncio.run(tools.kb_ingest_into_wiki.ainvoke(
            {"source_type": "record", "id": "nope", "path": ""}))
        assert "待确认" in out
        assert "未做任何修改" not in out  # 文案区分：排队而非拒绝
        pending = tools.collect_pending_writes()
        assert len(pending) == 1 and pending[0]["name"] == "kb_ingest_into_wiki"

        # 用户拒绝：不执行，直接返回
        h = _auth(c)
        r = c.post("/api/agent/ask/approve", headers=h,
                   json={"name": "kb_ingest_into_wiki",
                         "params": {"source_type": "record", "id": "nope"},
                         "approve": False})
        assert r.status_code == 200
        assert r.json()["applied"] is False


def test_activity_log_records_chat_and_supports_filters(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        c.post("/api/agent/ask", json={"query": "活动日志", "scope": "llmwiki"}, headers=h)
        g = c.get("/api/ai/activity", params={"kind": "chat"}, headers=h)
        assert g.status_code == 200
        body = g.json()
        assert body["total"] >= 1
        first = body["items"][0]
        assert first["kind"] == "chat" and first["title"]
        assert first["status"] in ("ok", "degraded")

        # 非法过滤值拒绝
        assert c.get("/api/ai/activity", params={"kind": "nope"},
                     headers=h).status_code == 400
        # 清空
        d = c.delete("/api/ai/activity", headers=h)
        assert d.status_code == 200
        assert c.get("/api/ai/activity", headers=h).json()["total"] == 0


def test_demo_done_has_trust_and_degraded_reason(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        r = c.post("/api/agent/ask", json={"query": "可信度", "scope": "llmwiki"},
                   headers=h)
        assert r.status_code == 200
        ans = r.json()
        assert ans["trust"] in ("high", "medium", "low")
        assert "degraded_reason" in ans
        for src in ans["sources"]:
            assert src["trust"] in ("library", "external", "inference", "none")


def test_management_jobs_create_private_notes_and_activity(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        for job in ("collect_digest", "kb_inventory", "wiki_curate"):
            r = c.post(f"/api/ai/jobs/{job}/run", headers=h)
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["ok"] is True
            assert body["document_id"]
            doc = c.get(f"/api/kb/docs/{body['document_id']}", headers=h)
            assert doc.status_code == 200
            d = doc.json()
            assert d["kind"] == "note" and d["public"] is False

        logs = c.get("/api/ai/activity", params={"kind": "maintenance"}, headers=h).json()
        assert logs["total"] == 3
        # 未知任务拒绝
        assert c.post("/api/ai/jobs/nope/run", headers=h).status_code == 400


def test_capabilities_includes_skills_tools_and_defaults(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        body = c.get("/api/ai/capabilities", headers=h).json()
        assert {s["id"] for s in body["skills"]} >= {"general_qa", "wiki_maintain"}
        assert any(t["id"] == "kb_search" for t in body["tools"])
        assert body["trust"] and body["defaultSwitches"]["library"] is True
        assert body["defaultSwitches"]["web"] is False


async def _collect(agen):
    return [ev async for ev in agen]


class _StubAgent:
    """只复现 astream_events 契约的最小替身，用于验证预算收尾分支。"""

    def __init__(self, events):
        self._events = events

    def astream_events(self, inputs, version="v2", config=None):
        async def gen():
            for ev in self._events:
                yield ev
        return gen()


class _StubBundle:
    def __init__(self, events):
        self.agent = _StubAgent(events)
        self.checkpointer = None
        self.write_names = frozenset()
        self.tool_names = ["kb_search"]


def test_budget_stops_and_marks_degraded(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app import runtime_settings
        from app.ai import langgraph_agent as lga
        runtime_settings.set_many({"agent_max_steps": 2, "agent_max_tokens": 32000,
                                   "agent_retry_attempts": 0})
        # 模拟模型连续发起 3 次工具调用：第 3 次应触发步数上限并提前收尾
        events = [{"event": "on_tool_start", "name": "kb_search",
                   "data": {"input": {"query": f"q{i}"}}} for i in range(3)]
        old = lga.get_agent
        async def _stub_agent(skill, caps=None):
            return _StubBundle(events)
        lga.get_agent = _stub_agent
        try:
            got = asyncio.run(_collect(lga.stream("预算", "unified", "hybrid", "general_qa")))
        finally:
            lga.get_agent = old
        done = [e for e in got if e["event"] == "done"][-1]
        assert "步数上限 2" in done["data"]["degraded_reason"]
        assert done["data"]["degraded_reason"]


def test_token_budget_stops_and_marks_degraded(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app import runtime_settings
        from app.ai import langgraph_agent as lga
        runtime_settings.set_many({"agent_max_steps": 20, "agent_max_tokens": 1000,
                                   "agent_retry_attempts": 0})

        class _Out:
            content = "已超预算"
            usage_metadata = {"input_tokens": 800, "output_tokens": 500,
                              "total_tokens": 1300}

        events = [{"event": "on_chat_model_end", "data": {"output": _Out()}},
                  # 预算命中后应在下一事件前收尾，不应读取到这里
                  {"event": "on_tool_start", "name": "kb_search", "data": {"input": {}}}]
        old = lga.get_agent
        async def _stub_agent(skill, caps=None):
            return _StubBundle(events)
        lga.get_agent = _stub_agent
        try:
            got = asyncio.run(_collect(lga.stream("预算", "unified", "hybrid", "general_qa")))
        finally:
            lga.get_agent = old
        done = [e for e in got if e["event"] == "done"][-1]
        assert "token 预算 1000" in done["data"]["degraded_reason"]


def test_provider_failure_degrades_with_reason_and_log(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        from app.ai import agent_service, langgraph_agent as lga

        def boom(*_a, **_k):
            raise lga.AgentRunError("dependency", "模型服务连接异常，已切换离线兜底")

        old_ok, old_run = agent_service._real_ok, lga.run
        agent_service._real_ok = lambda: True
        lga.run = boom
        try:
            r = c.post("/api/agent/ask", json={"query": "降级", "scope": "llmwiki"},
                       headers=h)
        finally:
            agent_service._real_ok = old_ok
            lga.run = old_run
        assert r.status_code == 200
        assert r.json()["degraded_reason"]
        logs = c.get("/api/ai/activity", params={"status": "degraded"},
                     headers=h).json()
        assert logs["total"] >= 1


def test_request_capabilities_narrow_library(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        from app.ai import skills
        assert "kb_search" not in skills.effective_tool_names(
            "general_qa", {"library": False})
        r = c.post("/api/agent/ask",
                   json={"query": "关闭查库", "scope": "llmwiki",
                         "capabilities": {"library": False}}, headers=h)
        assert r.status_code == 200
        assert r.json()["sources"] == []


def test_job_keeps_partial_result_when_note_save_fails(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        from app.ai import maintenance

        def boom(*_a, **_k):
            raise OSError("磁盘只读")

        old = maintenance.create_note
        maintenance.create_note = boom
        try:
            r = c.post("/api/ai/jobs/collect_digest/run", headers=h)
        finally:
            maintenance.create_note = old
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is False
        assert "保存失败" in body["title"]
        assert body["partial"].startswith("# 收集归纳")
        logs = c.get("/api/ai/activity", params={"status": "degraded"},
                     headers=h).json()
        assert logs["total"] >= 1
