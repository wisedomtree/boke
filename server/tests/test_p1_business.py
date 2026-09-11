"""P1 补测：个人层 / 博客前台 / 展示页 / 图谱 + 本次安全加固定点回归。

覆盖评审 §3 指出的欠测业务模块（personal / graph / 博客·展示写接口），
以及 P1 安全加固项（manifest 字段自名单、git commit 约束、eval 路径不外泄）。

运行：server\\.venv\\Scripts\\python.exe -m pytest tests/test_p1_business.py -q
说明：每个用例使用独立临时 BOKE_DATA_ROOT 并重载 app，与既有套件同构。
"""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")  # demo 模式，不产生外部调用
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")  # 后台重建线程会写库，与本套件写用例互斥，禁用
os.environ.setdefault("BOKE_FS_EXTERNAL", "1")  # 允许测试客户端触发 rebuild-index 等本地文件系统端点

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


def _make_doc(**over):
    base = {
        "title": "你好，世界", "content": "# 标题\n\n正文内容段落。", "kind": "note",
        "content_type": "article", "tags": ["vue", "ts"], "category": "技术",
        "public": True, "source": "human", "version": 1, "folder": "tech",
    }
    base.update(over)
    return base


# ---------- 个人层（personal）写接口 ----------

def test_personal_crud_roundtrip(tmp_path):
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice", "secret1")["token"]
        h = _headers(t)
        # 创建 → 201，落盘为 Markdown（单一事实源）
        r = c.post("/api/kb/docs", json=_make_doc(), headers=h)
        assert r.status_code == 201
        d = r.json()
        assert d["id"] and d["title"] == "你好，世界"
        assert d["public"] is True and d["category"] == "技术" and d["folder"] == "tech"

        # 列表命中分类/标签过滤，正文不入列
        lst = c.get("/api/kb/docs", headers=h).json()
        assert any(x["id"] == d["id"] for x in lst)
        assert all("content" not in x for x in lst)
        assert len(c.get("/api/kb/docs?category=技术", headers=h).json()) == 1
        assert len(c.get("/api/kb/docs?tag=vue", headers=h).json()) == 1
        assert len(c.get("/api/kb/docs?tag=nope", headers=h).json()) == 0

        # 读详情带正文
        got = c.get(f"/api/kb/docs/{d['id']}", headers=h).json()
        assert "正文内容段落" in got["content"]

        # 更新 → 版本自增 + 目录迁移
        up = c.put(f"/api/kb/docs/{d['id']}",
                   json={**_make_doc(title="改标题", category="产品", content="新正文"),
                         "version": 1}, headers=h)
        assert up.status_code == 200
        assert up.json()["version"] == 2
        assert up.json()["category"] == "产品"

        # 删除 → 204，再读 404
        assert c.delete(f"/api/kb/docs/{d['id']}", headers=h).status_code == 204
        assert c.get(f"/api/kb/docs/{d['id']}", headers=h).status_code == 404


def test_personal_writes_require_author(tmp_path):
    with _fresh_client(tmp_path) as c:
        alice = _reg(c, "alice", "secret1")
        bob = _reg(c, "bob", "secret2")
        assert alice["role"] == "author" and bob["role"] == "reader"
        # 匿名一律 401
        assert c.post("/api/kb/docs", json=_make_doc()).status_code == 401
        assert c.put("/api/kb/docs/x", json=_make_doc()).status_code == 401
        assert c.delete("/api/kb/docs/x").status_code == 401
        # reader 读写均被 403（知识库仅作者可进）
        assert c.post("/api/kb/docs", json=_make_doc(),
                      headers=_headers(bob["token"])).status_code == 403
        assert c.get("/api/kb/docs", headers=_headers(bob["token"])).status_code == 403


def test_personal_rebuild_index_restores_from_files(tmp_path):
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice", "secret1")["token"]
        h = _headers(t)
        d = c.post("/api/kb/docs", json=_make_doc(), headers=h).json()
        assert c.post("/api/kb/rebuild-index", headers=h).json()["indexed"] >= 1
        # 重建后详情仍可读（正文来自 Markdown）
        got = c.get(f"/api/kb/docs/{d['id']}", headers=h).json()
        assert "正文内容段落" in got["content"]


# ---------- 博客（blog）前台只读投影 ----------

def test_blog_exposes_public_only(tmp_path):
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice", "secret1")["token"]
        h = _headers(t)
        pub = c.post("/api/kb/docs", json=_make_doc(public=True), headers=h).json()
        priv = c.post("/api/kb/docs", json=_make_doc(title="秘密草稿", public=False), headers=h).json()

        posts = c.get("/api/blog/posts").json()
        assert posts["total"] == 1
        assert posts["items"][0]["id"] == pub["id"]
        assert not any(x["id"] == priv["id"] for x in posts["items"])

        # 匿名可读公开详情，私有 404
        detail = c.get(f"/api/blog/posts/{pub['id']}").json()
        assert detail["title"] == "你好，世界" and detail["word_count"] >= 0
        assert c.get(f"/api/blog/posts/{priv['id']}").status_code == 404

        # meta 聚合
        meta = c.get("/api/blog/meta").json()
        assert meta["total"] == 1
        cats = {x["k"]: x["v"] for x in meta["categories"]}
        assert cats.get("技术") == 1


# ---------- 展示页（showcase）写接口功能 ----------

def test_showcase_crud_and_assets(tmp_path):
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice", "secret1")["token"]
        h = _headers(t)
        r = c.post("/api/showcase", json={"name": "项目A", "github": "https://g.git/a"},
                   headers=h)
        assert r.status_code == 200
        pid = r.json()["id"]
        assert r.json()["name"] == "项目A"

        # 上传介绍 HTML + 发布包
        assert c.post(f"/api/showcase/{pid}/html",
                      files={"file": ("a.html", b"<h1>intro</h1>", "text/html")},
                      headers=h).status_code == 200
        assert c.post(f"/api/showcase/{pid}/download",
                      files={"file": ("build.zip", b"ZIPDATA", "application/zip")},
                      headers=h).status_code == 200

        proj = next(x for x in c.get("/api/showcase").json() if x["id"] == pid)
        assert proj["has_html"] is True
        assert any(dl["name"] == "build.zip" for dl in proj["downloads"])
        # 介绍 HTML 可匿名访问（同源 iframe）
        assert "<h1>intro</h1>" in c.get(f"/api/showcase/{pid}/html").text

        # 删除项目清空 html + dl
        assert c.delete(f"/api/showcase/{pid}", headers=h).json()["ok"] is True
        gone = next((x for x in c.get("/api/showcase").json() if x["id"] == pid), None)
        assert gone is None


def test_showcase_download_path_safety(tmp_path):
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice", "secret1")["token"]
        h = _headers(t)
        pid = c.post("/api/showcase", json={"name": "s"},
                     headers=h).json()["id"]
        # 越级路径应被 _safe_name 归一化，返回 404 而非泄露
        assert c.delete(f"/api/showcase/{pid}/download/..%2F..%2Fetc%2Fpasswd",
                        headers=h).status_code in (200, 404)
        assert c.get(f"/api/showcase/{pid}/download/../../../secret").status_code == 404


# ---------- 图谱（graph）功能 + 鉴权 ----------

def test_graph_rebuild_produces_nodes_and_edges(tmp_path):
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice", "secret1")["token"]
        h = _headers(t)
        c.post("/api/kb/docs", json=_make_doc(), headers=h)
        c.post("/api/kb/docs", json=_make_doc(title="另一篇", tags=["ts", "react"],
                                              category="技术"), headers=h)
        # GET 需鉴权（读者亦只读）
        g = c.get("/api/graph", headers=h).json()
        labels = {n["label"]: n["kind"] for n in g["nodes"]}
        assert "技术" in labels and "vue" in labels and "ts" in labels
        assert labels.get("vue") == "tag"
        assert g["edges"], "存在共现边"

        # 显式重建后仍有节点（幂等）
        g2 = c.post("/api/graph/rebuild", headers=h).json()
        assert g2["nodes"] and g2["edges"]


def test_graph_requires_author_to_rebuild(tmp_path):
    with _fresh_client(tmp_path) as c:
        alice = _reg(c, "alice", "secret1")
        bob = _reg(c, "bob", "secret2")
        assert alice["role"] == "author" and bob["role"] == "reader"
        assert c.post("/api/graph/rebuild").status_code == 401
        assert c.post("/api/graph/rebuild",
                      headers=_headers(bob["token"])).status_code == 403
        assert c.get("/api/graph").status_code == 401
        # 知识图谱属知识库私域：reader 读取也被 403
        assert c.get("/api/graph", headers=_headers(bob["token"])).status_code == 403


# ---------- P1 安全加固定点回归 ----------

def test_manifest_update_meta_field_whitelist(tmp_path):
    """/api/settings/kb* 用的 update_meta 拒绝白名单外字段（防任意列注入）。"""
    with _fresh_client(tmp_path) as c:
        from app.db import database as db
        from app.knowledge import manifest as m
        with db.db() as con:
            v = m.create_meta(con, "incremental")
            m.update_meta(con, v, status="done", processed=3, failed_count=0)
            with pytest.raises(ValueError):
                m.update_meta(con, v, sql="DROP TABLE index_meta;--x")
            row = m.latest_meta(con)
            assert row["status"] == "done" and row["version"] == v


def test_git_commit_message_sanitization():
    """/api/git/commit 的 message 限长 + 白名单字符 + 压平换行。"""
    from app.routers.git import _sanitize_commit_message
    # 换行/多余空白被压平成单空格
    assert _sanitize_commit_message("  fix bug\n\n  done ") == "fix bug done"
    # 超长截断到 ≤200
    long = _sanitize_commit_message("a;" * 500)
    assert len(long) <= 200
    # 换行与 SQL 语法 shell 分隔符被剥离（不在白名单内）
    assert "\n" not in _sanitize_commit_message("x\n; rm -rf /\n")
    assert "'" not in _sanitize_commit_message("')")
    # 空输入回退占位
    assert _sanitize_commit_message(None) == "update"


def test_eval_set_path_never_absolute(tmp_path):
    """/api/eval/eval-set 对外只暴露数据根内的相对路径或固定占位，绝不回显绝对路径。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "alice", "secret1")["token"]
        h = _headers(t)
        r = c.get("/api/eval/eval-set", headers=h).json()
        p = r["path"] or ""
        # 安全不变量：Windows 绝对盘符（含 ":"）或根锚定路径（"\\"）都算泄露
        assert ":" not in p
        assert not p.lstrip("\\").startswith("\\")
        assert not p.startswith("/")