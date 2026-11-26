"""双向链接 P2 回归：`[[标题]]` 解析 / 出链入链 / 悬空 / 标题出现即补链 / 鉴权。

覆盖口径（阶段任务卡 P2 验收）：
  - 链接往返一致：正文 `[[标题]]` → 出链可见，目标存在时回填 doc_id；
  - 悬空链只存占位、不建文件；标题日后出现时自动补链（无需全量重建）；
  - `/api/links/*` 整路由 require_author：未登录 401、reader 403。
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
    r = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return r.json()["token"]


def _register_reader(c: TestClient, name: str = "bob") -> str:
    r = c.post("/api/auth/register", json={"username": name, "password": "secret1"})
    return r.json()["token"]


def test_outlinks_and_backlinks_roundtrip(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        target = c.post("/api/kb/docs", json={
            "kind": "note", "title": "深度学习基础", "content": "正文"}, headers=h).json()
        src = c.post("/api/kb/docs", json={
            "kind": "note", "title": "反向传播",
            "content": "参见 [[深度学习基础]]、[[深度学习基础|基础]] 与 [[尚未创建]]"},
            headers=h).json()

        # 出链：重复标题去重、命中回填、悬空 doc_id 为空
        outs = c.get(f"/api/links/outlinks?doc_id={src['id']}", headers=h).json()
        got = {o["title"]: o["doc_id"] for o in outs}
        assert got["深度学习基础"] == target["id"]
        assert got["尚未创建"] is None
        assert len(outs) == 2                                # 去重：别名不新增边

        # 入链：目标侧看到引用方
        backs = c.get(f"/api/links/backlinks?doc_id={target['id']}", headers=h).json()
        assert any(b["doc_id"] == src["id"] and b["title"] == "反向传播" for b in backs)

        # 悬空清单
        dangle = c.get("/api/links/dangling", headers=h).json()
        assert any(d["title"] == "尚未创建" and d["count"] == 1 for d in dangle)


def test_dangling_resolves_when_target_appears(tmp_path):
    """先写悬空引用，再创建同名条目：入链自动点亮（无需全量重建）。"""
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        src = c.post("/api/kb/docs", json={
            "kind": "note", "title": "笔记甲", "content": "参考 [[未来条目]]"}, headers=h).json()
        # 初始悬空
        outs = c.get(f"/api/links/outlinks?doc_id={src['id']}", headers=h).json()
        assert outs[0]["doc_id"] is None

        # 目标条目出现
        created = c.post("/api/kb/docs", json={
            "kind": "note", "title": "未来条目", "content": "内容"}, headers=h).json()

        # 再查：出链已解析、入链出现在新条目侧
        outs2 = c.get(f"/api/links/outlinks?doc_id={src['id']}", headers=h).json()
        assert outs2[0]["doc_id"] == created["id"]
        backs = c.get(f"/api/links/backlinks?doc_id={created['id']}", headers=h).json()
        assert any(b["doc_id"] == src["id"] for b in backs)


def test_links_auth_guard(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        assert c.get("/api/links/dangling").status_code == 401
        _author(c)
        reader = _register_reader(c)
        assert c.get("/api/links/dangling", headers=_headers(reader)).status_code == 403


def test_links_unknown_doc_404(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        assert c.get("/api/links/backlinks?doc_id=nope", headers=h).status_code == 404
        assert c.get("/api/links/outlinks?doc_id=nope", headers=h).status_code == 404
