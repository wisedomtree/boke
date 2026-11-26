"""数据后台 G?：白名单表的通用增删改查 + 写审计。

验收：
- 整路由要求 author（匿名 401 / 读者 403）；
- 表/列元数据由注册表下发，未登记表名 404、未登记或不可编辑列 400、只读表 403；
- 增删改查可用且写审计留痕（仅登记真正变化的字段）；
- users 护栏：不可降级作者、不可删除作者/自己，建号需初始密码；
- documents 删除联动删除磁盘 Markdown（file_removed）。
"""
from __future__ import annotations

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
    """首个注册用户即 author（后台唯一可访问角色）。"""
    t = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return {"Authorization": f"Bearer {t.json()['token']}"}


def test_tables_metadata_and_auth(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        # 匿名不可读
        assert c.get("/api/admin/tables").status_code in (401, 403)
        r = c.get("/api/admin/tables", headers=h)
        assert r.status_code == 200
        tables = {t["name"]: t for t in r.json()["tables"]}
        # 白名单业务表在列，内部/涉凭据表不暴露
        assert {"users", "music_tracks", "documents", "ai_call_logs"} <= set(tables)
        assert "sessions" not in tables and "chunks" not in tables
        # users：虚拟密码列可见，password_hash 不登记（脱敏边界）
        ucols = {x["name"]: x for x in tables["users"]["columns"]}
        assert ucols["password"]["virtual"] is True and ucols["password"]["required"] is True
        assert "password_hash" not in ucols
        # 复合主键表只读、派生表打标
        assert tables["graph_edges"]["writable"] is False
        assert tables["documents"]["derived"] is True
        assert tables["users"]["count"] == 1


def test_reader_forbidden(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        _auth(c)                                     # alice = author
        t = c.post("/api/auth/register", json={"username": "bob", "password": "secret2"})
        rh = {"Authorization": f"Bearer {t.json()['token']}"}   # 第二个用户 = reader
        assert c.get("/api/admin/tables", headers=rh).status_code == 403
        assert c.get("/api/admin/audit", headers=rh).status_code == 403


def test_crud_music_and_audit(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        # 新增（bool / int 类型转换）
        r = c.post("/api/admin/tables/music_tracks", headers=h, json={"row": {
            "name": "夜曲", "audio_path": "nocturne.mp3", "sort": 5, "visible": True}})
        assert r.status_code == 200, r.text
        row = r.json()["row"]
        assert row["name"] == "夜曲" and row["sort"] == 5 and row["visible"] is True
        rid = row["id"]
        # 分页 + 跨文本列搜索
        g = c.get("/api/admin/tables/music_tracks", headers=h, params={"q": "夜曲"})
        assert g.status_code == 200 and g.json()["total"] == 1 and g.json()["pk"] == "id"
        # 部分更新：只提交 sort，其余字段保持
        u = c.put(f"/api/admin/tables/music_tracks/{rid}", headers=h, json={"row": {"sort": 9}})
        assert u.status_code == 200 and u.json()["row"]["sort"] == 9
        assert u.json()["row"]["name"] == "夜曲"
        # 空更新体被拒
        assert c.put(f"/api/admin/tables/music_tracks/{rid}", headers=h,
                     json={"row": {}}).status_code == 400
        # 写审计：insert/update 均留痕，且 update 只登记真正变化的字段
        logs = c.get("/api/admin/audit", headers=h, params={"table": "music_tracks"}).json()["logs"]
        acts = [x["action"] for x in logs]
        assert "insert" in acts and "update" in acts
        upd = [x for x in logs if x["action"] == "update"][0]
        assert "sort" in upd["changes"] and "name" not in upd["changes"]
        assert upd["username"] == "alice"
        # 删除
        d = c.delete(f"/api/admin/tables/music_tracks/{rid}", headers=h)
        assert d.status_code == 200 and d.json()["ok"] is True
        assert c.get("/api/admin/tables/music_tracks", headers=h).json()["total"] == 0
        # 再删同一条 → 404
        assert c.delete(f"/api/admin/tables/music_tracks/{rid}", headers=h).status_code == 404


def test_unknown_table_column_and_readonly(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        # 未登记表（含涉凭据的 sessions）一律 404
        assert c.get("/api/admin/tables/sessions", headers=h).status_code == 404
        assert c.post("/api/admin/tables/sessions", headers=h, json={"row": {}}).status_code == 404
        # 未登记列 → 400（不静默丢弃）
        assert c.post("/api/admin/tables/music_tracks", headers=h,
                      json={"row": {"name": "x", "audio_path": "a.mp3", "evil": "1"}}
                      ).status_code == 400
        # 不可编辑列 → 400（id 由服务端生成）
        assert c.post("/api/admin/tables/music_tracks", headers=h,
                      json={"row": {"name": "x", "audio_path": "a.mp3", "id": "hack"}}
                      ).status_code == 400
        # 只读表 → 403
        assert c.post("/api/admin/tables/graph_edges", headers=h,
                      json={"row": {}}).status_code == 403
        # 必填缺失 → 400
        assert c.post("/api/admin/tables/music_tracks", headers=h,
                      json={"row": {"name": "x"}}).status_code == 400


def test_users_guards(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        alice = c.get("/api/admin/tables/users", headers=h).json()["rows"][0]
        # 不可降级作者账号
        assert c.put(f"/api/admin/tables/users/{alice['id']}", headers=h,
                     json={"row": {"role": "reader"}}).status_code == 403
        # 不可删除作者账号
        assert c.delete(f"/api/admin/tables/users/{alice['id']}", headers=h).status_code == 403
        # 建号：需虚拟列初始密码（≥6 位），且不回显密码/哈希
        bad = c.post("/api/admin/tables/users", headers=h,
                     json={"row": {"username": "weak", "role": "reader", "password": "123"}})
        assert bad.status_code == 400
        ok = c.post("/api/admin/tables/users", headers=h,
                    json={"row": {"username": "bob", "role": "reader", "password": "pw12345"}})
        assert ok.status_code == 200, ok.text
        bob = ok.json()["row"]
        assert "password" not in bob and "password_hash" not in bob
        # 新账号真的能登录（密码哈希已落库）
        t = c.post("/api/auth/login", json={"username": "bob", "password": "pw12345"})
        assert t.status_code == 200
        # 删除读者账号成功
        assert c.delete(f"/api/admin/tables/users/{bob['id']}", headers=h).status_code == 200


def test_document_delete_removes_file(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        from app.knowledge import personal_service
        from app.models.schemas import DocUpsert
        doc = personal_service.create_doc(
            DocUpsert(title="待删文档", content="正文", kind="note"))
        path = doc.abs_path
        assert path.exists()
        d = c.delete(f"/api/admin/tables/documents/{doc.id}", headers=h)
        assert d.status_code == 200 and d.json().get("file_removed") is True
        # 事实源同步删除：否则下次重建会让记录"复活"
        assert not path.exists()
        assert c.delete(f"/api/admin/tables/documents/{doc.id}", headers=h).status_code == 404
