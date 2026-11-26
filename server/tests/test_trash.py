"""C-7 回收站：删除 → 回收站登记 → 恢复 / 彻底清除。

运行：server\\.venv\\Scripts\\python.exe -m pytest tests/test_trash.py -q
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


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _make_doc(**over):
    base = {"title": "回收站测试", "content": "# 回收站\n\n正文。", "kind": "note",
            "content_type": "article", "tags": ["trash"], "category": "技术",
            "public": False, "source": "human", "version": 1, "folder": ""}
    base.update(over)
    return base


def test_delete_moves_to_trash_and_restores(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        token = c.post("/api/auth/register",
                       json={"username": "alice", "password": "secret1"}).json()["token"]
        h = _headers(token)

        doc = c.post("/api/kb/docs", json=_make_doc(), headers=h).json()
        assert c.delete(f"/api/kb/docs/{doc['id']}", headers=h).status_code == 204
        # 删除后普通读取 404，但回收站能列出
        assert c.get(f"/api/kb/docs/{doc['id']}", headers=h).status_code == 404
        trash = c.get("/api/kb/trash", headers=h).json()
        assert [t["id"] for t in trash] == [doc["id"]]
        assert trash[0]["title"] == "回收站测试"

        # 恢复后回到原位置，可正常读取，回收站清空
        r = c.post(f"/api/kb/trash/{doc['id']}/restore", headers=h)
        assert r.status_code == 200 and r.json()["ok"] is True
        assert c.get(f"/api/kb/docs/{doc['id']}", headers=h).status_code == 200
        assert c.get("/api/kb/trash", headers=h).json() == []


def test_purge_trash_removes_files(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        token = c.post("/api/auth/register",
                       json={"username": "alice", "password": "secret1"}).json()["token"]
        h = _headers(token)
        doc = c.post("/api/kb/docs", json=_make_doc(title="待清除"), headers=h).json()
        c.delete(f"/api/kb/docs/{doc['id']}", headers=h)

        assert c.delete(f"/api/kb/trash/{doc['id']}", headers=h).status_code == 204
        assert c.get("/api/kb/trash", headers=h).json() == []
        from app.config import settings
        assert not list(settings.kb_trash_dir.rglob("*.md"))

        # 清空接口对空回收站幂等
        assert c.delete("/api/kb/trash", headers=h).status_code == 204


def test_trash_requires_author(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        assert c.get("/api/kb/trash").status_code == 401
        assert c.delete("/api/kb/trash").status_code == 401
