"""P2-6：工作台例行简报（默认关闭、只写缓存、失败不影响服务）。"""
from __future__ import annotations

import os
import sys
from datetime import datetime

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")
os.environ.pop("BOKE_WORKBENCH_BRIEFING", None)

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


def test_next_briefing_delay_rolls_to_next_day(tmp_path):
    with _fresh_client(tmp_path):
        from app.main import next_briefing_delay

        now = datetime(2026, 11, 27, 7, 0, 0)
        assert next_briefing_delay("08:30", now) == 5400
        later = datetime(2026, 11, 27, 9, 0, 0)
        assert next_briefing_delay("08:30", later) == 23.5 * 3600
        # 非法配置回退 08:30
        assert next_briefing_delay("bad", now) == 5400


def test_generate_read_and_list_briefing(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge import workbench_service as svc

        monkeypatch.setattr(svc, "github_trending", lambda **kw: {
            "source_url": "https://github.com/trending",
            "items": [{"full_name": "a/b", "description": "示例", "language": "Go",
                       "url": "https://github.com/a/b", "stars_today": 10}],
        })
        payload = svc.generate_briefing("2026-11-27", language="")
        assert payload["date"] == "2026-11-27" and payload["items"][0]["full_name"] == "a/b"

        got = svc.read_briefing("2026-11-27")
        assert got and got["items"] == payload["items"]
        assert svc.read_briefing("2026-11-28") is None
        assert svc.read_briefing("../etc") is None
        assert [x["date"] for x in svc.list_briefings()] == ["2026-11-27"]


def test_generate_briefing_is_single_flight(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge import workbench_service as svc

        monkeypatch.setattr(svc, "github_trending", lambda **kw: {"items": []})
        assert svc._BRIEFING_LOCK.acquire(blocking=False)
        try:
            with __import__("pytest").raises(svc.WorkbenchError):
                svc.generate_briefing("2026-11-27")
        finally:
            svc._BRIEFING_LOCK.release()


def test_briefing_api_defaults_to_disabled(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        r = c.get("/api/workbench/briefings", headers=h)
        assert r.status_code == 200
        body = r.json()
        assert body["enabled"] is False and body["items"] == []
        assert c.get("/api/workbench/briefings/2026-11-27", headers=h).status_code == 404

        from app.knowledge import workbench_service as svc
        monkeypatch.setattr(svc, "github_trending", lambda **kw: {"items": [
            {"full_name": "x/y", "description": "d"}]})
        run = c.post("/api/workbench/briefings/2026-11-27/run", headers=h)
        assert run.status_code == 200 and run.json()["items"][0]["full_name"] == "x/y"
        assert c.get("/api/workbench/briefings/2026-11-27", headers=h).json()["date"] == "2026-11-27"
