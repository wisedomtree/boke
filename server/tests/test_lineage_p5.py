"""P5 词条血缘回归：来源推断 + 阶段轨迹 + 鉴权。

覆盖口径（阶段任务卡 P5 验收）：
  - `wiki_lineage` 由既有 `superseded` 标记派生（不新建血缘表）；
  - `_origin_of` 只读推断：`kb-<id>.md`→record / collect 目录同名→collect / 否则 upload；
  - 上传摄入的条目标 `origin=upload`，记录进入的条目 `origin=record & origin_ref=<doc_id>`；
  - 不存在词条 404；整路由 require_author。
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


def test_origin_inference_is_readonly(tmp_path):
    """来源归类：命名约定 + collect 目录存在性，纯只读推断。"""
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")                      # 触发 lifespan 建目录
        from app.config import settings
        from app.knowledge import llmwiki_service as svc

        assert svc._origin_of("kb-abc123.md") == ("record", "abc123")
        settings.collect_dir.mkdir(parents=True, exist_ok=True)
        (settings.collect_dir / "外部资料.md").write_text("x", encoding="utf-8")
        assert svc._origin_of("外部资料.md") == ("collect", "外部资料.md")
        assert svc._origin_of("无来源.md") == ("upload", "无来源.md")


def test_lineage_structure_via_upload(tmp_path):
    """上传摄入 → 血缘结构完整（stages 三键 + 时间戳），origin=upload。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        files = {"files": ("report.md", "# 报告\n\n片段 alpha beta".encode("utf-8"), "text/markdown")}
        r = c.post("/api/llmwiki/ingest", files=files, headers=h)
        assert r.status_code == 200, r.text
        docs = c.get("/api/llmwiki/docs", headers=h).json()
        assert docs, "上传后应出现词条"
        did = docs[0]["id"]

        lin = c.get(f"/api/llmwiki/docs/{did}/lineage", headers=h).json()
        assert lin["id"] == did
        assert lin["origin"] == "upload"
        assert set(lin["stages"]) == {"raw", "raw_superseded", "compiled"}
        assert lin["stages"]["raw"] >= 0 and lin["stages"]["compiled"] >= 0
        assert lin["created_at"]                    # 时间线所需时间戳


def test_lineage_record_origin(tmp_path):
    """记录进入知识库 → 词条名 `kb-<id>.md` → origin=record 且 origin_ref 为记录 id。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        doc = c.post("/api/kb/docs", json={
            "kind": "note", "title": "我的记录", "content": "正文内容"}, headers=h).json()
        r = c.post("/api/llmwiki/ingest-source",
                   json={"source_type": "record", "id": doc["id"], "path": ""}, headers=h)
        assert r.status_code == 200, r.text
        did = r.json()["wiki_id"]

        lin = c.get(f"/api/llmwiki/docs/{did}/lineage", headers=h).json()
        assert lin["origin"] == "record"
        assert lin["origin_ref"] == doc["id"]
        assert lin["name"] == f"kb-{doc['id']}.md"


def test_lineage_404_and_auth(tmp_path):
    """不存在词条 404；未登录 401；reader 403。"""
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        assert c.get("/api/llmwiki/docs/nope/lineage").status_code == 401
        author = _headers(_author(c))
        assert c.get("/api/llmwiki/docs/nope/lineage", headers=author).status_code == 404
        reader = c.post("/api/auth/register",
                        json={"username": "bob", "password": "secret1"}).json()["token"]
        assert c.get("/api/llmwiki/docs/nope/lineage", headers=_headers(reader)).status_code == 403
