"""动态域 P0 回归：域实体事实源 / 条目归属 / 链接派生 / 删库重建 / 鉴权。

运行：server\\.venv\\Scripts\\python.exe -m pytest tests/test_domains_p0.py -q
范式：每用例独立临时 BOKE_DATA_ROOT 并重载 app 模块（与 test_m1_factsource 一致），
      `with _fresh_client(tmp_path) as c` 触发 lifespan 建表。
覆盖口径（阶段任务卡 P0 验收）：
  - 域 CRUD 落事实源 `domains/*.md`，重启后仍在；
  - 改名 id 不变、文件重命名、旧文件删除；
  - 条目归属写回 frontmatter（manual），单条目同步不动 auto 归属；
  - 删库 → init_db → 重建索引 → 域与人工归属完好；
  - `[[标题]]` 按标题解析回填入链，悬空/自引用不建边；
  - 整路由 require_author：未登录 401、reader 403。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")  # 本套件手动驱动，避免启动线程干扰

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _register(c: TestClient, username: str, pw: str = "secret1") -> str:
    """注册并返回 token；首个注册用户为 author。"""
    r = c.post("/api/auth/register", json={"username": username, "password": pw})
    assert r.status_code in (200, 201), r.text
    return r.json()["token"]


def _author(c: TestClient) -> str:
    return _register(c, "alice")


# ---------- 域 CRUD 与事实源持久化 ----------

def test_domain_crud_and_persistence(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.config import settings
        h = _headers(_author(c))
        c.get("/api/health")

        r = c.post("/api/domains", json={"name": "数据结构", "summary": "树与图"}, headers=h)
        assert r.status_code == 201, r.text
        d = r.json()
        assert d["id"].startswith("dom_")          # 稳定身份
        assert d["lifecycle"] == "active"
        assert d["members"] == 0
        # 事实源落盘：domains/数据结构.md
        assert (settings.domains_dir / "数据结构.md").exists()

        # 列表可见
        lst = c.get("/api/domains", headers=h).json()
        assert [x["id"] for x in lst] == [d["id"]]

        # 空名拒绝
        assert c.post("/api/domains", json={"name": " "}, headers=h).status_code in (400, 422)

        # 重启（同库同目录、同 token）：会话与域均持久化
        with _fresh_client(tmp_path) as c2:
            c2.get("/api/health")
            lst2 = c2.get("/api/domains", headers=h).json()
            assert any(x["id"] == d["id"] for x in lst2)


def test_domain_rename_keeps_id(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.config import settings
        h = _headers(_author(c))
        c.get("/api/health")
        d = c.post("/api/domains", json={"name": "前端"}, headers=h).json()
        old = settings.domains_dir / "前端.md"
        assert old.exists()

        r = c.put(f"/api/domains/{d['id']}", json={"name": "前端工程"}, headers=h)
        assert r.status_code == 200, r.text
        upd = r.json()
        assert upd["id"] == d["id"]                       # id 是不变量
        assert upd["name"] == "前端工程"
        assert (settings.domains_dir / "前端工程.md").exists()
        assert not old.exists()                           # 旧文件已清理

        # 钉住（§4.4 第四道闸门）
        p = c.post(f"/api/domains/{d['id']}/pin?pinned=true", headers=h).json()
        assert p["pinned"] is True
        # 空 patch 拒绝
        assert c.put(f"/api/domains/{d['id']}", json={}, headers=h).status_code == 400
        # 改不存在的域
        assert c.put("/api/domains/dom_不存在", json={"name": "x"}, headers=h).status_code == 404


# ---------- 条目归属（manual 写事实源，不动 auto） ----------

def test_doc_assignment_manual_preserves_auto(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.db import database as db
        from app.knowledge import domain_index, personal_service
        h = _headers(_author(c))
        c.get("/api/health")
        dom = c.post("/api/domains", json={"name": "数据结构"}, headers=h).json()
        other = c.post("/api/domains", json={"name": "算法"}, headers=h).json()
        auto_dom = c.post("/api/domains", json={"name": "工程实践"}, headers=h).json()

        doc = c.post("/api/kb/docs", json={
            "kind": "note", "title": "二叉树的遍历", "content": "正文",
            "domain": "数据结构", "domains": ["算法"]}, headers=h).json()
        did = doc["id"]

        refs = c.get(f"/api/domains/doc/{did}", headers=h).json()
        by_dom = {x["domain_id"]: x for x in refs}
        assert by_dom[dom["id"]]["role"] == "primary"
        assert by_dom[dom["id"]]["source"] == "manual"
        assert by_dom[other["id"]]["role"] == "secondary"

        # 归属写回了条目 frontmatter（事实源）
        loaded = personal_service.get_doc(did)
        assert loaded.domain == "数据结构" and loaded.domains == ["算法"]

        # 注入一条 auto 归属（另一域），验证 manual 同步不会误删 auto
        with db.db() as con:
            con.execute(
                "INSERT INTO domain_members(doc_id,domain_id,role,confidence,source,updated_at)"
                " VALUES(?,?,?,?,?,?)",
                (did, auto_dom["id"], "secondary", 0.71, "auto", "2026-01-01T00:00:00"))

        # 改归属为「仅主域」→ manual 行重建，auto 行必须保留
        r = c.post(f"/api/domains/doc/{did}/assign",
                   json={"domain": "算法", "domains": []}, headers=h)
        assert r.status_code == 200, r.text
        rows = domain_index.doc_domains(did)
        pairs = {(x["domain_id"], x["source"]) for x in rows}
        assert (other["id"], "manual") in pairs         # 新 manual 生效
        assert (auto_dom["id"], "auto") in pairs        # auto 未被清除
        assert (dom["id"], "manual") not in pairs       # 旧 manual 已被替换

        # 归属未知域应 400
        assert c.post(f"/api/domains/doc/{did}/assign",
                      json={"domain": "不存在域"}, headers=h).status_code == 400
        # 不存在条目 404
        assert c.get("/api/domains/doc/nope", headers=h).status_code == 404


def test_delete_db_and_rebuild_restores_domains(tmp_path):
    """删库 → init_db → 重建：域与人工归属由事实源完好恢复。"""
    with _fresh_client(tmp_path) as c:
        from app.config import settings
        from app.db import database as db
        from app.knowledge import domain_index, domain_service, personal_service
        h = _headers(_author(c))
        c.get("/api/health")
        dom = c.post("/api/domains", json={"name": "数据结构"}, headers=h).json()
        doc = c.post("/api/kb/docs", json={
            "kind": "note", "title": "图的遍历", "content": "正文",
            "domain": "数据结构"}, headers=h).json()

        for suffix in ("", "-wal", "-shm"):
            p = Path(str(settings.sqlite_path) + suffix)
            if p.exists():
                p.unlink()
        db.init_db()
        n = personal_service.rebuild_index()
        stats = domain_index.rebuild_all()

        assert n >= 1 and stats["domains"] >= 1
        assert domain_service.get_domain(dom["id"]) is not None
        refs = domain_index.doc_domains(doc["id"])
        assert any(x["domain_id"] == dom["id"] and x["source"] == "manual" for x in refs)


# ---------- 链接派生：[[标题]] 按标题解析 ----------

def test_links_backlinks_and_dangling(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import domain_index
        h = _headers(_author(c))
        c.get("/api/health")
        target = c.post("/api/kb/docs", json={
            "kind": "note", "title": "深度学习基础", "content": "目标正文"}, headers=h).json()
        src = c.post("/api/kb/docs", json={
            "kind": "note", "title": "反向传播",
            "content": "参见 [[深度学习基础]] 与 [[尚未创建]]；自引用 [[反向传播]] 不建自环。"},
            headers=h).json()

        outs = domain_index.outlinks(src["id"])
        got = {o["title"]: o["doc_id"] for o in outs}
        assert got["深度学习基础"] == target["id"]      # 命中解析回填
        assert got["尚未创建"] is None                  # 悬空保留占位
        assert "反向传播" not in got                    # 自引用跳过

        backs = c.get(f"/api/domains/doc/{target['id']}/backlinks", headers=h).json()
        assert any(b["doc_id"] == src["id"] for b in backs)
        dangle = domain_index.dangling_links()
        assert any(d["title"] == "尚未创建" for d in dangle)


# ---------- 鉴权：整路由 require_author ----------

def test_domain_auth_guard(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        # 未登录 401
        assert c.get("/api/domains").status_code == 401
        assert c.post("/api/domains", json={"name": "x"}).status_code == 401
        # reader 403
        _author(c)
        reader = _register(c, "bob")
        assert c.get("/api/domains", headers=_headers(reader)).status_code == 403
        assert c.post("/api/domains", json={"name": "x"},
                      headers=_headers(reader)).status_code == 403


# ---------- 路由顺序：/suggest、/doc 不被 /{domain_id} 吞掉 ----------

def test_route_order_suggest_and_doc_not_swallowed(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _headers(_author(c))
        c.get("/api/health")
        s = c.get("/api/domains/suggest", headers=h)
        assert s.status_code == 200, s.text
        body = s.json()
        assert body["enabled"] in (True, False) and body["candidates"] == []
        assert c.get("/api/domains/doc/nope", headers=h).status_code == 404
        # /{domain_id} 只注册了 PUT/POST/DELETE，GET 落到该路径应为 405
        assert c.get("/api/domains/nope", headers=h).status_code in (404, 405)
