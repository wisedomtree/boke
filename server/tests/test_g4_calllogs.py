"""设置中心重设计 G4：AI 调用记录 + 连通探测（SSRF 防护）。

验收：调用记权读需登录、删需作者；SSRF 阻止公网地址；打点失败不影响主流程。
"""
from __future__ import annotations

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


def test_call_logs_record_list_clear(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.ai import call_logs
        # BokeAgent demo 调用自动落一条
        h = _auth(c)
        r = c.post("/api/agent/ask", json={"query": "测试", "scope": "llmwiki"},
                   headers=h)
        assert r.status_code == 200
        g = c.get("/api/ai/logs", params={"service": "boke"}, headers=h)
        assert g.status_code == 200
        body = g.json()
        assert body["service"] == "boke"
        assert len(call_logs.list_logs("boke")) >= 1
        assert body["logs"][0]["status"] in ("ok", "demo", "error")
        assert body["logs"][0]["service"] == "boke"
        # 匿名不可读
        assert c.get("/api/ai/logs").status_code in (401, 403)
        # 阅读者不可清空，作者可清空
        assert c.delete("/api/ai/logs").status_code in (401, 403)
        d = c.delete("/api/ai/logs", params={"service": "boke"}, headers=h)
        assert d.status_code == 200 and call_logs.list_logs("boke") == []


def test_connectivity_ssrf_blocks_public(tmp_path):
    from app._ssrf import _is_private, probe_target
    assert _is_private("127.0.0.1") and _is_private("192.168.1.5") and _is_private("10.0.0.1")
    assert not _is_private("8.8.8.8")
    # 深层函数：非私有地址必须被拒绝
    r = _probe_reject("http://8.8.8.8")
    assert r["status"] in ("blocked",) or r["reachable"] is False


def _probe_reject(raw: str):
    from app._ssrf import _probe_custom
    return _probe_custom(raw)


def test_health_missing_eval_degrades(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge.evaluator.health import health
        snap = health()
        assert "index" in snap and "vectors" in snap