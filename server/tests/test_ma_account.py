"""设置中心重设计 M-A：修改密码 + 账号模型（链接列表/头像样式/移除头像）。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_ma_account.py -q
说明：与 test_security_p0.py 同款隔离（独立 BOKE_DATA_ROOT + 重载 app）。
"""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")  # demo 模式，不产生外部调用
os.environ["BOKE_REBUILD_ON_STARTUP"] = "0"  # 关启动重建线程，避免与测试事务并发写 SQLite 锁冲突

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _reg(c, name, pw):
    return c.post("/api/auth/register", json={"username": name, "password": pw}).json()


# ---------- 修改密码 ----------

def test_change_password_success(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "alice", "oldpass1")
        h = _headers(u["token"])
        r = c.post("/api/auth/change-password", json={"old_password": "oldpass1", "new_password": "newpass1"},
                   headers=h)
        assert r.status_code == 200 and r.json()["ok"] is True
        # 旧密码不可再登录，新密码可登录
        assert c.post("/api/auth/login", json={"username": "alice", "password": "oldpass1"}).status_code == 401
        assert c.post("/api/auth/login", json={"username": "alice", "password": "newpass1"}).status_code == 200


def test_change_password_wrong_old(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "bob", "secret1")
        r = c.post("/api/auth/change-password", json={"old_password": "wrong!!", "new_password": "secret2"},
                   headers=_headers(u["token"]))
        assert r.status_code == 401


def test_change_password_validation(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "carol", "secret1")
        h = _headers(u["token"])
        assert c.post("/api/auth/change-password", json={"old_password": "secret1", "new_password": "123"},
                      headers=h).status_code == 400  # 太短
        assert c.post("/api/auth/change-password", json={"old_password": "secret1", "new_password": "secret1"},
                      headers=h).status_code == 400  # 相同
        assert c.post("/api/auth/change-password", json={"old_password": "secret1", "new_password": "secret2"}).status_code == 401  # 未登录


def test_change_password_keeps_current_session_kills_others(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "dave", "secret1")
        token1 = u["token"]
        token2 = c.post("/api/auth/login", json={"username": "dave", "password": "secret1"}).json()["token"]
        assert c.get("/api/auth/me", headers=_headers(token2)).status_code == 200
        r = c.post("/api/auth/change-password",
                   json={"old_password": "secret1", "new_password": "secret2"}, headers=_headers(token1))
        assert r.status_code == 200
        # 当前会话保留，另一会话被作废
        assert c.get("/api/auth/me", headers=_headers(token1)).status_code == 200
        assert c.get("/api/auth/me", headers=_headers(token2)).status_code == 401


# ---------- 账号：链接列表 + 头像样式 + 移除头像 ----------

def _account(c, h=None):
    return c.get("/api/account", headers=h).json()


def test_account_defaults(tmp_path):
    with _fresh_client(tmp_path) as c:
        a = _account(c)
        assert a["avatar_style"] == "ring"
        ids = [l["id"] for l in a["links"]]
        assert ids == ["github", "rss", "mail"]
        assert all(l["show"] is True for l in a["links"])


def test_account_save_links_and_style(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "u1", "secret1")
        h = _headers(u["token"])
        links = [
            {"id": "github", "label": "GitHub", "url": "https://github.com/me", "show": True},
            {"id": "rss", "label": "RSS", "url": "https://me/feed.xml", "show": False},
            {"id": "telegram", "label": "Telegram", "url": "https://t.me/me", "show": True},
        ]
        r = c.put("/api/account", json={"name": "n", "bio": "b", "avatar": "",
                                        "avatar_style": "accent", "links": links}, headers=h)
        assert r.status_code == 200
        body = r.json()
        assert body["avatar_style"] == "accent"
        assert [l["id"] for l in body["links"]] == ["github", "rss", "telegram"]
        assert body["links"][1]["show"] is False
        # 读取持久化一致
        a = _account(c, h)
        assert a["links"][2]["url"] == "https://t.me/me"


def test_account_links_reject_javascript(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "u2", "secret1")
        h = _headers(u["token"])
        r = c.put("/api/account", json={"name": "n", "bio": "", "avatar": "",
                                        "avatar_style": "ring",
                                        "links": [{"id": "x", "label": "X", "url": "javascript:alert(1)", "show": True}]},
                                  headers=h)
        assert r.status_code == 422  # pydantic 校验拒绝


def test_account_links_migrate_from_dict(tmp_path):
    """旧 account.md（dict 形式 links）读取时自动迁移为列表。"""
    import frontmatter as fm
    with _fresh_client(tmp_path) as c:
        from app.config import settings  # 必须在重载后导入，指向本用例数据根
        settings.ensure_dirs()
        meta = {"name": "旧用户", "bio": "", "avatar": "", "avatar_style": "ring",
                "links": {"github": "https://github.com/old", "mail": "old@example.com"}, "updated_at": "x"}
        settings.account_path.write_text(
            fm.dumps(fm.Post("# 账号", **meta), sort_keys=False), encoding="utf-8")
        a = _account(c)
        ids = [l["id"] for l in a["links"]]
        assert ids == ["github", "mail"]  # rss 为空则省略
        assert a["links"][0]["url"] == "https://github.com/old"
        assert a["links"][0]["show"] is True


def test_account_remove_avatar_deletes_file(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "u3", "secret1")
        h = _headers(u["token"])
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        r = c.post("/api/account/avatar", files={"file": ("a.png", png, "image/png")}, headers=h)
        assert r.status_code == 200
        url = r.json()["url"]
        from app.config import settings as s2
        fname = url.rsplit("/", 1)[-1]
        assert (s2.avatars_dir / fname).exists()
        # 移除头像（avatar=""）→ 文件被清理、avatar 为空
        r2 = c.put("/api/account", json={"name": "n", "bio": "", "avatar": "",
                                         "avatar_style": "ring", "links": []}, headers=h)
        assert r2.status_code == 200 and r2.json()["avatar"] == ""
        assert not (s2.avatars_dir / fname).exists()
