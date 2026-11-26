"""知识库文件夹（真实子目录）回归：收集 / LLMwiki 的建目、移入、删除与 id 迁移。

覆盖口径（第57轮需求④「文件夹→文件列表→打开」三级导航的后端契约）：
  - 收集：上传可指定 folder；list 带 folder；move 真实落盘；空目录可删、非空拒绝；
  - LLMwiki：ingest 可指定 folder；move 后 doc_id 变化但**派生数据不丢**
    （状态 / 分块数 / 向量 / FTS 都在新 id 上，词条不会退化成「从未摄入」）；
  - 目录名来自前端一律不可信：路径穿越被清洗，不会写出数据根。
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


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _author(c: TestClient) -> str:
    return c.post("/api/auth/register",
                  json={"username": "alice", "password": "secret1"}).json()["token"]


def test_collect_folders_crud(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _headers(_author(c))

        r = c.post("/api/kb/collect/folders", json={"name": "论文", "parent": ""}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["path"] == "论文"

        files = {"file": ("note.md", "# 笔记\n\n正文".encode("utf-8"), "text/markdown")}
        r = c.post("/api/kb/collect/upload", files=files, data={"folder": "论文"}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["folder"] == "论文"

        items = c.get("/api/kb/collect", headers=h).json()
        assert [i["path"] for i in items] == ["论文/note.md"]
        assert items[0]["folder"] == "论文"

        folders = c.get("/api/kb/collect/folders", headers=h).json()
        assert folders[0]["path"] == "论文"
        assert folders[0]["count"] == 1

        # 移回根目录 = 未归类
        r = c.post("/api/kb/collect/move", json={"path": "论文/note.md", "folder": ""}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["folder"] == ""

        # 非空目录拒绝删除；清空后可删
        r = c.post("/api/kb/collect/move", json={"path": "note.md", "folder": "论文"}, headers=h)
        assert r.status_code == 200
        r = c.delete("/api/kb/collect/folders?path=论文", headers=h)
        assert r.status_code == 400, "非空目录应拒绝"
        c.post("/api/kb/collect/move", json={"path": "论文/note.md", "folder": ""}, headers=h)
        r = c.delete("/api/kb/collect/folders?path=论文", headers=h)
        assert r.status_code == 200, r.text


def test_collect_folder_name_traversal_is_sanitized(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _headers(_author(c))
        r = c.post("/api/kb/collect/folders", json={"name": "../逃逸", "parent": ""}, headers=h)
        assert r.status_code == 200, r.text
        # 清洗后落在 collect 根内，不会建到数据根之外
        assert r.json()["path"] == "逃逸"
        from app.config import settings
        assert (settings.collect_dir / "逃逸").is_dir()
        assert not (settings.data_root.parent / "逃逸").exists()


def test_wiki_move_keeps_derived_index(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _headers(_author(c))

        r = c.post("/api/llmwiki/folders", json={"name": "笔记", "parent": ""}, headers=h)
        assert r.status_code == 200, r.text

        files = {"files": ("report.md", "# 报告\n\n片段 alpha beta gamma".encode("utf-8"), "text/markdown")}
        r = c.post("/api/llmwiki/ingest?folder=笔记", files=files, headers=h)
        assert r.status_code == 200, r.text
        doc = r.json()["items"][0]
        old_id, chunks = doc["id"], doc["chunk_count"]
        assert chunks > 0

        docs = c.get("/api/llmwiki/docs", headers=h).json()
        assert docs[0]["folder"] == "笔记"

        # 移到「笔记」下的另一个目录：id 会变（路径派生），派生索引必须跟着迁移
        c.post("/api/llmwiki/folders", json={"name": "归档", "parent": ""}, headers=h)
        r = c.post(f"/api/llmwiki/docs/{old_id}/move", json={"folder": "归档"}, headers=h)
        assert r.status_code == 200, r.text
        new_id = r.json()["id"]
        assert new_id != old_id

        docs = c.get("/api/llmwiki/docs", headers=h).json()
        assert docs[0]["id"] == new_id
        assert docs[0]["folder"] == "归档"
        assert docs[0]["chunk_count"] == chunks
        assert docs[0]["status"] in ("ready", "pending_compile")

        det = c.get(f"/api/llmwiki/docs/{new_id}/detail", headers=h).json()
        assert det["chunk_count"] == chunks
        assert det["chunks"], "向量块应仍挂在迁移后的 id 上"
        assert det["chunks"][0]["source_path"] == "归档/report.md"

        # 旧 id 已不存在
        assert c.get(f"/api/llmwiki/docs/{old_id}/detail", headers=h).status_code == 404
