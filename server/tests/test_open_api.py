"""开放 API（只读，ADR-98）：Key 生命周期、哈希存储、开关门禁、限流与 scope 边界。"""
from __future__ import annotations

import hashlib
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


def _create_key(c, h, name="demo", scopes=None):
    body = {"name": name}
    if scopes is not None:
        body["scopes"] = scopes
    r = c.post("/api/open/keys", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _enable(c, h, on=True):
    r = c.put("/api/settings/kb", headers=h, json={"open_api_enabled": on})
    assert r.status_code == 200, r.text
    assert r.json()["open_api_enabled"] is on


def test_key_lifecycle_and_hash_storage(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)

        # 未登录不可管理 Key
        assert c.get("/api/open/keys").status_code == 401

        made = _create_key(c, h)
        raw = made["key"]
        item = made["item"]
        assert raw.startswith("bk_") and len(raw) >= 24
        assert item["prefix"] == raw[:12]
        assert item["scopes"] == ["blog"] and item["revoked_at"] == ""

        # 库中只有哈希与前缀，绝无明文
        from app.db import database
        with database.db() as con:
            row = con.execute("SELECT * FROM api_keys WHERE id=?", (item["id"],)).fetchone()
        assert row["key_hash"] == hashlib.sha256(raw.encode()).hexdigest()
        assert row["key_hash"] != raw and raw not in row["key_hash"]

        # 列表不回显明文
        listed = c.get("/api/open/keys", headers=h).json()
        assert listed["enabled"] is False
        assert len(listed["keys"]) == 1 and "key" not in listed["keys"][0]

        # 非法 scope 拒绝
        assert c.post("/api/open/keys", headers=h,
                      json={"name": "bad", "scopes": ["write"]}).status_code == 400

        # 撤销后状态保留且不可再用
        revoked = c.delete(f"/api/open/keys/{item['id']}", headers=h).json()["item"]
        assert revoked["revoked_at"]
        assert c.delete("/api/open/keys/not-exist", headers=h).status_code == 404


def test_public_endpoints_gated_by_switch_and_key(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        raw = _create_key(c, h)["key"]

        # 默认关闭：即使 Key 正确也 401
        assert c.get("/api/open/v1/health",
                     headers={"Authorization": f"Bearer {raw}"}).status_code == 401

        _enable(c, h)

        assert c.get("/api/open/v1/health",
                     headers={"Authorization": f"Bearer {raw}"}).status_code == 200
        assert c.get("/api/open/v1/health", headers={"X-API-Key": raw}).status_code == 200
        assert c.get("/api/open/v1/health").status_code == 401
        assert c.get("/api/open/v1/health",
                     headers={"X-API-Key": "bk_not-a-real-key"}).status_code == 401

        # 准备公开与私有文档
        from app.knowledge import personal_service
        from app.models.schemas import DocUpsert
        pub = personal_service.create_doc(DocUpsert(
            kind="article", title="Open API Guide",
            content="open api readonly access with api key authorization",
            tags=["api"], category="技术", public=True))
        priv = personal_service.create_doc(DocUpsert(
            kind="article", title="Private Note",
            content="private knowledge base note",
            tags=["private"], category="技术", public=False))

        # 检索：blog 范围可用，私域范围拒绝
        body = c.get("/api/open/v1/search", headers={"X-API-Key": raw},
                     params={"q": "open api", "scope": "blog"}).json()
        assert any(hit["doc_id"] == pub.id for hit in body["hits"])
        assert c.get("/api/open/v1/search", headers={"X-API-Key": raw},
                     params={"q": "note", "scope": "personal"}).status_code == 403

        # 文档：仅公开
        got = c.get(f"/api/open/v1/documents/{pub.id}", headers={"X-API-Key": raw})
        assert got.status_code == 200 and "readonly" in got.json()["content"]
        assert c.get(f"/api/open/v1/documents/{priv.id}",
                     headers={"X-API-Key": raw}).status_code == 404

        # scope 边界：public 视为公开内容全集（可查 blog）；仅 blog 的 Key 不能查 public 全集
        only_public = _create_key(c, h, name="pub-only", scopes=["public"])["key"]
        assert c.get("/api/open/v1/search", headers={"X-API-Key": only_public},
                     params={"q": "open", "scope": "blog"}).status_code == 200
        assert c.get("/api/open/v1/search", headers={"X-API-Key": only_public},
                     params={"q": "open", "scope": "public"}).status_code == 200
        assert c.get("/api/open/v1/search", headers={"X-API-Key": raw},
                     params={"q": "open", "scope": "public"}).status_code == 403

        # 关闭开关立即失效
        _enable(c, h, False)
        assert c.get("/api/open/v1/health",
                     headers={"X-API-Key": raw}).status_code == 401


def test_rate_limit_is_per_key(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        raw = _create_key(c, h)["key"]
        other = _create_key(c, h, name="other")["key"]
        _enable(c, h)

        from app import ratelimit
        from app.config import settings
        ratelimit.reset()

        limit = settings.open_api_rate_per_min
        for _ in range(limit):
            assert c.get("/api/open/v1/health",
                         headers={"X-API-Key": raw}).status_code == 200
        assert c.get("/api/open/v1/health", headers={"X-API-Key": raw}).status_code == 429
        # 限流按 Key 隔离：另一个 Key 不受影响
        assert c.get("/api/open/v1/health",
                     headers={"X-API-Key": other}).status_code == 200
