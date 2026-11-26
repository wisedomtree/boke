"""批次 B：评论（状态机 / 回复 / 屏蔽词 / 编辑撤回 / 限流）+ 点赞 + 访问看板。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_batch_b_interactions.py -q
隔离方式同 test_multiuser_music.py：独立 BOKE_DATA_ROOT + 重载 app。
注意：必须 `with` 进入 TestClient，才会触发 lifespan 建表。
"""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ["BOKE_REBUILD_ON_STARTUP"] = "0"

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _reg(c, name, pw="secret1"):
    return c.post("/api/auth/register", json={"username": name, "password": pw}).json()


def _public_doc(title="公开文章", public=True):
    from app.knowledge import personal_service
    from app.models.schemas import DocUpsert
    return personal_service.create_doc(
        DocUpsert(kind="article", title=title, content="正文内容", public=public))


@contextmanager
def _seeded(tmp_path):
    """进入 app 上下文，注册作者 + 读者 + 一篇公开文章。"""
    with _fresh_client(tmp_path) as c:
        author = _reg(c, "boss")
        reader = _reg(c, "reader1")
        doc = _public_doc()
        yield c, author, reader, doc.id


# ---------- 状态机：先审后发 ----------

def test_reader_comment_is_pending_then_approved(tmp_path):
    with _seeded(tmp_path) as (c, author, reader, doc):
        rh, ah = _headers(reader["token"]), _headers(author["token"])
        r = c.post(f"/api/posts/{doc}/comments", json={"content": "你好"}, headers=rh)
        assert r.status_code == 201 and r.json()["status"] == "pending"
        cid = r.json()["id"]
        assert c.get(f"/api/posts/{doc}/comments").json()["total"] == 0  # 未登录看不到待审
        q = c.get("/api/admin/comments?status=pending", headers=ah).json()
        assert q["total"] == 1 and q["items"][0]["id"] == cid
        assert c.post(f"/api/admin/comments/{cid}/moderate",
                      json={"action": "approve"}, headers=ah).status_code == 200
        pub = c.get(f"/api/posts/{doc}/comments").json()
        assert pub["total"] == 1 and pub["items"][0]["content"] == "你好"


def test_author_comment_publishes_immediately(tmp_path):
    with _seeded(tmp_path) as (c, author, _reader, doc):
        r = c.post(f"/api/posts/{doc}/comments", json={"content": "作者发言"},
                   headers=_headers(author["token"]))
        assert r.status_code == 201 and r.json()["status"] == "published"
        assert c.get(f"/api/posts/{doc}/comments").json()["total"] == 1


def test_reader_sees_own_pending_but_not_others(tmp_path):
    with _seeded(tmp_path) as (c, _author, reader, doc):
        r2 = _reg(c, "reader2")
        c.post(f"/api/posts/{doc}/comments", json={"content": "r1 的待审"},
               headers=_headers(reader["token"]))
        c.post(f"/api/posts/{doc}/comments", json={"content": "r2 的待审"},
               headers=_headers(r2["token"]))
        mine = c.get(f"/api/posts/{doc}/comments", headers=_headers(reader["token"])).json()
        assert mine["total"] == 1 and mine["items"][0]["content"] == "r1 的待审"
        assert c.get(f"/api/posts/{doc}/comments").json()["total"] == 0


# ---------- 屏蔽词 ----------

def test_banned_word_block_and_flag(tmp_path):
    with _seeded(tmp_path) as (c, author, reader, doc):
        ah, rh = _headers(author["token"]), _headers(reader["token"])
        assert c.post("/api/admin/banned-words", json={"word": "坏词", "action": "block"},
                      headers=ah).status_code == 201
        assert c.post("/api/admin/banned-words", json={"word": "广告", "action": "flag"},
                      headers=ah).status_code == 201
        r = c.post(f"/api/posts/{doc}/comments", json={"content": "这里有个坏词啊"}, headers=rh)
        assert r.json()["status"] == "rejected"
        r2 = c.post(f"/api/posts/{doc}/comments", json={"content": "这是广告内容"}, headers=rh)
        assert r2.json()["status"] == "pending" and r2.json()["flagged"] is True
        assert "广告" in r2.json()["flag_words"]
        # 归一化：全角 + 分隔符绕过失效
        c.post("/api/admin/banned-words", json={"word": "badword", "action": "block"}, headers=ah)
        r3 = c.post(f"/api/posts/{doc}/comments", json={"content": "ＢＡＤ*ＷＯＲＤ"}, headers=rh)
        assert r3.json()["status"] == "rejected"


def test_banned_words_author_only_and_crud(tmp_path):
    with _seeded(tmp_path) as (c, author, reader, _doc):
        rh, ah = _headers(reader["token"]), _headers(author["token"])
        assert c.get("/api/admin/banned-words", headers=rh).status_code == 403
        wid = c.post("/api/admin/banned-words", json={"word": "测试词"}, headers=ah).json()["id"]
        assert c.post("/api/admin/banned-words", json={"word": "测试词"}, headers=ah).status_code == 409
        assert c.put(f"/api/admin/banned-words/{wid}",
                     json={"word": "测试词2", "action": "block"}, headers=ah).status_code == 200
        assert c.delete(f"/api/admin/banned-words/{wid}", headers=ah).status_code == 204
        assert c.get("/api/admin/banned-words", headers=ah).json() == []


# ---------- 回复（两层结构） ----------

def test_reply_two_level_structure(tmp_path):
    with _seeded(tmp_path) as (c, author, reader, doc):
        ah, rh = _headers(author["token"]), _headers(reader["token"])
        top = c.post(f"/api/posts/{doc}/comments", json={"content": "楼主"}, headers=ah).json()
        r1 = _reg(c, "reader2")
        rep = c.post(f"/api/posts/{doc}/comments",
                     json={"content": "回复楼主", "parent_id": top["id"]}, headers=rh).json()
        assert rep["status"] == "pending" and rep["root_id"] == top["id"]
        c.post(f"/api/admin/comments/{rep['id']}/moderate", json={"action": "approve"}, headers=ah)
        lst = c.get(f"/api/posts/{doc}/comments").json()
        assert lst["total"] == 1  # 仅顶层楼
        assert lst["items"][0]["reply_count"] == 1
        assert lst["items"][0]["replies"][0]["content"] == "回复楼主"
        assert lst["items"][0]["replies"][0]["reply_to"] == "boss"
        # 回复的回复仍归属同一楼（深度恒两层）
        rep2 = c.post(f"/api/posts/{doc}/comments",
                      json={"content": "回复里的回复", "parent_id": rep["id"]},
                      headers=_headers(r1["token"])).json()
        assert rep2["root_id"] == top["id"]
        full = c.get(f"/api/comments/{top['id']}/replies").json()
        assert full["total"] == 1  # rep2 待审，未登录看不到


# ---------- 编辑 / 撤回 / 删除 ----------

def test_edit_pending_then_locked_after_publish(tmp_path):
    with _seeded(tmp_path) as (c, author, reader, doc):
        ah, rh = _headers(author["token"]), _headers(reader["token"])
        cid = c.post(f"/api/posts/{doc}/comments", json={"content": "原始"}, headers=rh).json()["id"]
        assert c.put(f"/api/comments/{cid}", json={"content": "改过的"}, headers=rh).status_code == 200
        c.post(f"/api/admin/comments/{cid}/moderate", json={"action": "approve"}, headers=ah)
        assert c.put(f"/api/comments/{cid}", json={"content": "再改"}, headers=rh).status_code == 409
        r2 = _reg(c, "reader2")
        cid2 = c.post(f"/api/posts/{doc}/comments", json={"content": "x"},
                      headers=_headers(r2["token"])).json()["id"]
        assert c.put(f"/api/comments/{cid2}", json={"content": "y"}, headers=rh).status_code == 403


def test_reader_withdraw_and_author_delete_others(tmp_path):
    with _seeded(tmp_path) as (c, author, reader, doc):
        ah, rh = _headers(author["token"]), _headers(reader["token"])
        top = c.post(f"/api/posts/{doc}/comments", json={"content": "顶楼"}, headers=ah).json()
        rep = c.post(f"/api/posts/{doc}/comments",
                     json={"content": "回复", "parent_id": top["id"]}, headers=rh).json()
        c.post(f"/api/admin/comments/{rep['id']}/moderate", json={"action": "approve"}, headers=ah)
        assert c.delete(f"/api/comments/{rep['id']}", headers=rh).status_code == 204
        assert c.get(f"/api/comments/{top['id']}/replies").json()["total"] == 0
        # 作者删评（他人顶楼）→ 无子回复，整条消失
        assert c.delete(f"/api/comments/{top['id']}", headers=ah).status_code == 204
        assert c.get(f"/api/posts/{doc}/comments").json()["total"] == 0
        top2 = c.post(f"/api/posts/{doc}/comments", json={"content": "作者楼"}, headers=ah).json()
        assert c.delete(f"/api/comments/{top2['id']}", headers=rh).status_code == 403


def test_deleted_parent_keeps_thread_placeholder(tmp_path):
    with _seeded(tmp_path) as (c, author, reader, doc):
        ah, rh = _headers(author["token"]), _headers(reader["token"])
        top = c.post(f"/api/posts/{doc}/comments", json={"content": "会被删的楼"}, headers=ah).json()
        rep = c.post(f"/api/posts/{doc}/comments",
                     json={"content": "子回复", "parent_id": top["id"]}, headers=rh).json()
        c.post(f"/api/admin/comments/{rep['id']}/moderate", json={"action": "approve"}, headers=ah)
        c.delete(f"/api/comments/{top['id']}", headers=ah)
        lst = c.get(f"/api/posts/{doc}/comments").json()
        assert lst["total"] == 1
        item = lst["items"][0]
        assert item["deleted"] is True and item["content"] is None
        assert item["replies"][0]["content"] == "子回复"


# ---------- 校验与限流 ----------

def test_comment_validation_and_duplicate(tmp_path):
    with _seeded(tmp_path) as (c, _author, reader, doc):
        rh = _headers(reader["token"])
        assert c.post(f"/api/posts/{doc}/comments", json={"content": "   "},
                      headers=rh).status_code == 400
        assert c.post(f"/api/posts/{doc}/comments", json={"content": "a" * 501},
                      headers=rh).status_code == 400
        assert c.post(f"/api/posts/{doc}/comments",
                      json={"content": "http://a.com http://b.com http://c.com"},
                      headers=rh).status_code == 400
        assert c.post(f"/api/posts/{doc}/comments", json={"content": "x"}).status_code == 401
        assert c.post(f"/api/posts/{doc}/comments", json={"content": "重复"},
                      headers=rh).status_code == 201
        assert c.post(f"/api/posts/{doc}/comments", json={"content": "重复"},
                      headers=rh).status_code == 409


def test_comment_rate_limit(tmp_path):
    with _seeded(tmp_path) as (c, _author, reader, doc):
        rh = _headers(reader["token"])
        for i in range(5):
            assert c.post(f"/api/posts/{doc}/comments", json={"content": f"内容{i}"},
                          headers=rh).status_code == 201
        assert c.post(f"/api/posts/{doc}/comments", json={"content": "第六条"},
                      headers=rh).status_code == 429


def test_comment_on_non_public_post_404(tmp_path):
    with _seeded(tmp_path) as (c, _author, reader, _doc):
        private = _public_doc(title="私密", public=False)
        assert c.post(f"/api/posts/{private.id}/comments", json={"content": "x"},
                      headers=_headers(reader["token"])).status_code == 404
        assert c.get(f"/api/posts/{private.id}/comments").status_code == 404


# ---------- 点赞（访客可参与） ----------

def test_guest_like_is_idempotent_and_batch(tmp_path):
    with _seeded(tmp_path) as (c, _author, _reader, doc):
        vh = {"X-Visitor-Id": "visitor-abc123"}
        assert c.post(f"/api/posts/{doc}/like", headers=vh).json() == {"likes": 1, "liked": True}
        assert c.post(f"/api/posts/{doc}/like", headers=vh).json() == {"likes": 1, "liked": True}
        assert c.post(f"/api/posts/{doc}/like",
                      headers={"X-Visitor-Id": "visitor-xyz789"}).json()["likes"] == 2
        assert c.post(f"/api/posts/{doc}/like").status_code == 400
        assert c.delete(f"/api/posts/{doc}/like", headers=vh).json() == {"likes": 1, "liked": False}
        inter = c.get(f"/api/posts/{doc}/interactions", headers=vh).json()
        assert inter == {"likes": 1, "comments": 0, "liked": False}
        batch = c.get(f"/api/posts/interactions?ids={doc},nope", headers=vh).json()["items"]
        assert batch[doc]["likes"] == 1 and batch["nope"]["likes"] == 0


# ---------- 访问看板 ----------

def test_track_and_dashboard(tmp_path):
    with _seeded(tmp_path) as (c, author, reader, doc):
        sh = {"X-Session-Id": "sess-aaaaaa", "X-Visitor-Id": "visitor-abc123"}
        assert c.post("/api/track/view", json={"page": "home"}, headers=sh).status_code == 200
        c.post("/api/track/view", json={"page": "home"}, headers=sh)  # 去重
        c.post("/api/track/view", json={"page": "post:" + doc, "post_id": doc}, headers=sh)
        assert c.get("/api/stats/overview", headers=_headers(reader["token"])).status_code == 403
        ah = _headers(author["token"])
        ov = c.get("/api/stats/overview", headers=ah).json()
        assert ov["pv_today"] == 2 and ov["uv_today"] == 1
        assert c.get("/api/stats/trend?days=7", headers=ah).json()["items"][-1]["pv"] == 2
        assert c.get("/api/stats/top-posts", headers=ah).json()["items"][0]["post_id"] == doc
        assert c.get("/api/stats/devices", headers=ah).status_code == 200


# ---------- 文章删除清理评论/点赞 ----------

def test_delete_doc_purges_interactions(tmp_path):
    with _seeded(tmp_path) as (c, author, _reader, doc):
        ah = _headers(author["token"])
        c.post(f"/api/posts/{doc}/comments", json={"content": "评论"}, headers=ah)
        c.post(f"/api/posts/{doc}/like", headers={"X-Visitor-Id": "visitor-abc123"})
        from app.knowledge import personal_service
        from app.db import database as dbmod
        assert personal_service.delete_doc(doc) is True
        with dbmod.db() as con:
            assert con.execute("SELECT COUNT(*) n FROM post_comments WHERE post_id=?",
                               (doc,)).fetchone()["n"] == 0
            assert con.execute("SELECT COUNT(*) n FROM post_likes WHERE post_id=?",
                               (doc,)).fetchone()["n"] == 0