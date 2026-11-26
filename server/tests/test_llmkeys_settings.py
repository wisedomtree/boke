"""设置中心重设计（G3/G1）测试：LLM Key 后端接入 / 账号 avatar_style·links 数组契约。

验收：
- /api/settings/ai 读需登录、写需作者；llm_keys 持久化到 settings.json；
- llm_config() 优先级：运行时启用的 Key > 环境变量；
- 账号 GET 公开、PUT 需作者；avatar_style/links 用数组结构往返一致。
"""
from __future__ import annotations

import os
import sys

import pytest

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


# ---------- LLM Key 后端接入（G3） ----------

def test_llm_settings_requires_auth_and_dedupes_keys(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        # 匿名不可读/写
        assert c.get("/api/settings/ai").status_code in (401, 403)
        assert c.put("/api/settings/ai", json={"llm_keys": []}).status_code in (401, 403)
        h = _auth(c)
        g = c.get("/api/settings/ai", headers=h)
        assert g.status_code == 200
        assert g.json()["llm_keys"] == []
        assert g.json()["active"]["source"] == "env" and g.json()["active"]["has_key"] is False

        keys = [
            {"id": "ak-1", "name": "豆包主号", "provider": "doubao",
             "base_url": "https://ark.cn-beijing.volces.com/api/v3",
             "key": "sk-123", "model": "doubao-seed-1-6", "enabled": True},
            {"id": "ak-2", "name": "关闭的号", "provider": "openai",
             "base_url": "", "key": "sk-456", "model": "", "enabled": False},
        ]
        p = c.put("/api/settings/ai", headers=h, json={"llm_keys": keys})
        assert p.status_code == 200 and p.json()["saved"] is True
        assert p.json()["active"]["source"] == "runtime" and p.json()["active"]["has_key"] is True

        g2 = c.get("/api/settings/ai", headers=h).json()
        assert g2["llm_keys"][0]["model"] == "doubao-seed-1-6"
        # C-4：出站不回显明文，只给 has_key / 尾号
        assert g2["llm_keys"][0]["key"] == "" and g2["llm_keys"][0]["has_key"] is True
        assert p.json()["llm_keys"][0]["key"] == ""
        # 非法 provider 归一化为 openai
        assert p.json()["llm_keys"][1]["provider"] == "openai"

        # C-4：写回掩码（空 key）表示「不修改」，真 Key 不被覆盖
        masked = [dict(k, key="") for k in keys]
        c.put("/api/settings/ai", headers=h, json={"llm_keys": masked})
        from app import runtime_settings
        cfg = runtime_settings.llm_config()
        assert cfg["api_key"] == "sk-123"                      # 仅第一个启用者生效
        assert cfg["base_url"] == "https://ark.cn-beijing.volces.com/api/v3"
        assert cfg["model"] == "doubao-seed-1-6"
        # 关闭启用后回落到环境变量（此处为空 → demo）
        runtime_settings.set("llm_keys", [{**keys[0], "enabled": False}])
        assert runtime_settings.llm_config()["source"] == "env"


# ---------- 账号：avatar_style + links 数组契约（G1） ----------

def test_account_avatar_style_and_links_roundtrip(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        # 公开 GET，默认值
        g = c.get("/api/account")
        assert g.status_code == 200
        body = g.json()
        assert body["avatar_style"] in ("none", "ring", "accent", "gradient")
        assert body["avatar_style"] == "ring"
        assert isinstance(body["links"], list)
        default_ids = {l["id"] for l in body["links"]}
        assert {"github", "rss", "mail"}.issubset(default_ids)

        # 匿名不可写
        assert c.put("/api/account", json=body).status_code in (401, 403)

        # 作者写入：自定义链接数组 + 边框样式
        h = _auth(c)
        payload = {
            "name": "星萤", "bio": "简介", "avatar": "",
            "avatar_style": "gradient",
            "links": [
                {"id": "github", "label": "GitHub", "url": "https://github.com/x", "show": True},
                {"id": "custom-x", "label": "博客", "url": "https://x.example.com", "show": True},
                {"id": "hidden", "label": "隐藏", "url": "https://hidden.dev", "show": False},
            ],
        }
        p = c.put("/api/account", headers=h, json=payload)
        assert p.status_code == 200
        out = p.json()
        assert out["avatar_style"] == "gradient"
        assert [l["id"] for l in out["links"]] == ["github", "custom-x", "hidden"]
        assert out["links"][1]["show"] is True and out["links"][2]["show"] is False
        # 非法边框样式被 schema 严格校验拒绝（422，落入 ring 之外的兜底由 schema 承担）
        bad = c.put("/api/account", headers=h, json={**payload, "avatar_style": "weird"})
        assert bad.status_code == 422