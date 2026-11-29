"""只读 MCP Client（Agent 架构 P2）：配置净化、只读筛选、工具包装、技能门控与运维接口。"""
from __future__ import annotations

import asyncio
import os
import sys
from types import SimpleNamespace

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


def test_mcp_servers_normalized_and_readonly_filter(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app import runtime_settings
        from app.ai import mcp_client

        runtime_settings.set("agent_mcp_enabled", True)
        runtime_settings.set("agent_mcp_servers", [
            {"name": "demo", "command": "npx", "args": ["-y", "srv"], "timeout": 99},
            {"name": "demo", "command": "dup"},          # 重名丢弃
            {"name": "bad name!", "command": "x"},        # 名称被净化后仍合法
            {"name": "off", "command": "x", "enabled": False},
            {"name": "nocmd"},
        ])
        got = mcp_client.servers()
        assert [s["name"] for s in got] == ["demo", "bad_name_"]
        assert got[0]["timeout"] == 60.0 and got[0]["args"] == ["-y", "srv"]

        read = SimpleNamespace(name="read_doc",
                               annotations=SimpleNamespace(read_only_hint=True))
        write = SimpleNamespace(name="write_doc",
                                annotations=SimpleNamespace(read_only_hint=False))
        plain = SimpleNamespace(name="plain", annotations=None)
        assert [t.name for t in mcp_client._select_tools({"allow": []},
                                                         [read, write, plain])] == ["read_doc"]
        assert [t.name for t in mcp_client._select_tools({"allow": ["write_doc"]},
                                                         [read, write])] == ["write_doc"]


def test_build_tools_wraps_call_and_emits_external(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.ai import mcp_client

        calls = []

        async def fake_call(server, tool, args):
            calls.append((server, tool, args))
            return "文档内容"

        monkeypatch.setattr(mcp_client, "call_tool", fake_call)
        wrapped = mcp_client.build_tools([{
            "server": "demo", "tool": "read_doc", "qualified": "mcp__demo__read_doc",
            "description": "只读读取文档",
            "schema": {"type": "object",
                       "properties": {"path": {"type": "string", "description": "路径"}},
                       "required": ["path"]},
        }])
        assert wrapped[0].name == "mcp__demo__read_doc"
        assert asyncio.run(wrapped[0].ainvoke({"path": "a.md"})) == "文档内容"
        assert calls == [("demo", "read_doc", {"path": "a.md"})]


def test_tools_for_skill_gate_and_disabled(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.ai import mcp_client

        assert asyncio.run(mcp_client.tools_for("writing", None)) == ([], "off")
        assert asyncio.run(mcp_client.tools_for("general_qa", {"tools": False})) == ([], "off")

        specs = [{"server": "demo", "tool": "read_doc",
                  "qualified": "mcp__demo__read_doc", "description": "", "schema": {}}]

        async def fake_discover(force=False):
            return "fp", specs

        monkeypatch.setattr(mcp_client, "discover", fake_discover)
        monkeypatch.setattr("app.ai.skills.disabled_tools", lambda: {"mcp__demo__read_doc"})
        tools, key = asyncio.run(mcp_client.tools_for("general_qa", None))
        assert key == "fp" and tools == []


def test_ops_mcp_validation_and_roundtrip(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        assert c.put("/api/ai/ops", headers=h, json={
            "mcp": {"servers": [{"name": "bad name!", "command": "x"}]}}).status_code == 400
        assert c.put("/api/ai/ops", headers=h, json={
            "mcp": {"servers": [{"name": "ok"}]}}).status_code == 400
        assert c.put("/api/ai/ops", headers=h, json={
            "mcp": {"servers": [{"name": "ok", "command": "x", "timeout": 0}]}}).status_code == 400

        r = c.put("/api/ai/ops", headers=h, json={
            "mcp": {"enabled": True, "servers": [{
                "name": "files", "command": "npx", "args": ["-y", "srv"],
                "allow": ["read_file"], "timeout": 20}]}})
        assert r.status_code == 200
        mcp = r.json()["mcp"]
        assert mcp["enabled"] is True
        assert mcp["servers"][0]["name"] == "files"
        assert mcp["servers"][0]["allow"] == ["read_file"]
        assert mcp["servers"][0]["timeout"] == 20.0

        # 架构视图跟随开关：启用后 MCP 从 planned 变 partial
        arch = c.get("/api/agent/architecture", headers=h).json()
        item = next(i for layer in arch["layers"] for i in layer["items"]
                    if i["name"] == "MCP 工具")
        assert item["status"] == "partial"

        off = c.put("/api/ai/ops", headers=h, json={"mcp": {"enabled": False}})
        assert off.json()["mcp"]["enabled"] is False
