"""IM 出站推送（ADR-99）：渠道识别、消息体、开关门禁、测试端点与简报钩子。"""
from __future__ import annotations

import os
import sys
import urllib.error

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


def _configure(c, h, *, enabled=True, webhook="https://open.feishu.cn/open-apis/bot/v2/hook/demo",
               channel="auto"):
    r = c.put("/api/settings/kb", headers=h, json={
        "notify_enabled": enabled, "notify_webhook": webhook, "notify_channel": channel,
    })
    assert r.status_code == 200, r.text
    return r.json()


def test_channel_detection_and_payloads():
    from app import notify

    assert notify._channel_for("https://open.feishu.cn/open-apis/bot/v2/hook/x") == "feishu"
    assert notify._channel_for("https://open.larksuite.com/open-apis/bot/v2/hook/x") == "feishu"
    assert notify._channel_for("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=x") == "wecom"
    assert notify._channel_for("https://example.com/hook") == "generic"
    # 显式渠道优先于域名识别
    assert notify._channel_for("https://example.com/hook", "feishu") == "feishu"

    assert notify.build_payload("hi", "feishu") == {"msg_type": "text", "content": {"text": "hi"}}
    assert notify.build_payload("hi", "wecom") == {"msgtype": "text", "text": {"content": "hi"}}
    assert notify.build_payload("hi", "generic") == {"text": "hi"}


def test_send_skips_when_disabled_or_missing_url(tmp_path, monkeypatch):
    with _fresh_client(tmp_path):
        from app import notify

        calls = []
        monkeypatch.setattr(notify, "_post", lambda url, payload: calls.append(url) or (200, "{}"))

        assert notify.send("hello")["status"] == "skipped"          # 默认关闭
        # 启用但地址为空
        from app import runtime_settings
        runtime_settings.set_many({"notify_enabled": True, "notify_webhook": ""})
        res = notify.send("hello")
        assert res["status"] == "skipped" and "Webhook" in res["reason"]
        assert calls == []


def test_send_rejects_bad_scheme(tmp_path, monkeypatch):
    with _fresh_client(tmp_path):
        from app import notify, runtime_settings
        runtime_settings.set_many({"notify_enabled": True, "notify_webhook": "ftp://example.com/x"})
        res = notify.send("hello")
        assert res["status"] == "failed" and "http/https" in res["reason"]


def test_send_posts_channel_payload(tmp_path, monkeypatch):
    with _fresh_client(tmp_path):
        from app import notify, runtime_settings
        runtime_settings.set_many({
            "notify_enabled": True,
            "notify_webhook": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=demo",
            "notify_channel": "auto",
        })
        seen = {}

        def fake_post(url, payload):
            seen["url"], seen["payload"] = url, payload
            return 200, '{"errcode":0,"errmsg":"ok"}'

        monkeypatch.setattr(notify, "_post", fake_post)
        res = notify.send("hello")
        assert res == {"status": "sent", "channel": "wecom"}
        assert seen["payload"] == {"msgtype": "text", "text": {"content": "hello"}}


def test_send_reports_business_error_and_network_error(tmp_path, monkeypatch):
    with _fresh_client(tmp_path):
        from app import notify, runtime_settings
        runtime_settings.set_many({
            "notify_enabled": True,
            "notify_webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/demo",
        })
        # HTTP 200 但飞书业务失败
        monkeypatch.setattr(notify, "_post", lambda url, payload: (200, '{"code":19021,"msg":"sign match fail"}'))
        res = notify.send("hello")
        assert res["status"] == "failed" and "19021" in res["reason"]

        # 网络异常降级为失败结果，不抛给调用方
        def boom(url, payload):
            raise urllib.error.URLError("offline")

        monkeypatch.setattr(notify, "_post", boom)
        res = notify.send("hello")
        assert res["status"] == "failed" and "URLError" in res["reason"]


def test_notify_test_endpoint(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        from app import notify

        # 未登录不可调用
        assert c.post("/api/settings/notify/test").status_code == 401
        # 未配置地址 → 400（no_webhook）
        assert c.post("/api/settings/notify/test", headers=h).status_code == 400

        _configure(c, h)
        monkeypatch.setattr(notify, "_post", lambda url, payload: (200, '{"code":0}'))
        ok = c.post("/api/settings/notify/test", headers=h, json={"text": ""})
        assert ok.status_code == 200 and ok.json()["status"] == "sent"

        # 地址非法 → 400；网络失败 → 502
        _configure(c, h, webhook="ftp://bad/x")
        assert c.post("/api/settings/notify/test", headers=h).status_code == 400

        _configure(c, h)

        def boom(url, payload):
            raise urllib.error.URLError("offline")

        monkeypatch.setattr(notify, "_post", boom)
        assert c.post("/api/settings/notify/test", headers=h).status_code == 502

        # 非法渠道写入被拒绝
        bad = c.put("/api/settings/kb", headers=h, json={"notify_channel": "telegram"})
        assert bad.status_code == 400


def test_briefing_hook_pushes_top3(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        from app import notify, runtime_settings
        from app.knowledge import workbench_service as svc

        monkeypatch.setattr(svc, "github_trending", lambda **kw: {
            "source_url": "https://github.com/trending",
            "items": [
                {"full_name": "a/b", "description": "示例一", "stars_today": 10},
                {"full_name": "c/d", "description": "", "stars_today": 8},
                {"full_name": "e/f", "description": "", "stars_today": 6},
                {"full_name": "g/h", "description": "第四条不该进消息", "stars_today": 4},
            ],
        })
        sent = []
        monkeypatch.setattr(notify, "_post",
                            lambda url, payload: sent.append(payload) or (200, '{"code":0}'))

        # 默认关闭：只落盘不推送
        svc.generate_briefing("2026-11-27", language="")
        assert sent == []

        runtime_settings.set_many({
            "notify_enabled": True,
            "notify_webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/demo",
        })
        svc.generate_briefing("2026-11-28", language="")
        assert len(sent) == 1
        text = sent[0]["content"]["text"]
        assert "2026-11-28" in text and "a/b" in text and "e/f" in text
        assert "g/h" not in text          # 只推 Top3

        # 推送失败不能反向影响简报：_post 抛错时简报仍成功落盘
        monkeypatch.setattr(notify, "_post", lambda url, payload: (_ for _ in ()).throw(OSError("x")))
        payload = svc.generate_briefing("2026-11-29", language="")
        assert payload["date"] == "2026-11-29"
