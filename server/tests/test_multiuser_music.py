"""多用户架构 + 音乐路由（redesign-multiuser-music-hero T2/T5.1）。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_multiuser_music.py -q
说明：与 test_security_p0.py 同款隔离（独立 BOKE_DATA_ROOT + 重载 app）。
"""
from __future__ import annotations

import os
import sqlite3
import sys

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


# ---------- T2.1 users 表迁移 ----------

def test_users_migration_adds_columns_and_keeps_data(tmp_path):
    """旧库（users 无新列）启动自动迁移：新列出现、旧数据完整保留、旧作者可登录。"""
    db_path = tmp_path / "boke.db"
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.auth import _hash_password
    legacy_hash = _hash_password("oldpass1")
    con = sqlite3.connect(str(db_path))
    con.execute("""CREATE TABLE users (
        id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'reader',
        created_at TEXT)""")
    con.execute("INSERT INTO users(id, username, password_hash, role, created_at) "
                "VALUES('legacy-uid','legacy',?,'author','2026-01-01T00:00:00')",
                (legacy_hash,))
    con.commit()
    con.close()

    with _fresh_client(tmp_path) as c:
        con = sqlite3.connect(str(db_path))
        cols = {r[1] for r in con.execute("PRAGMA table_info(users)")}
        row = con.execute("SELECT username, password_hash, role FROM users "
                          "WHERE id='legacy-uid'").fetchone()
        con.close()
        assert {"display_name", "bio", "avatar", "avatar_style", "links", "settings"} <= cols
        # 旧数据不丢：用户名/密码哈希/角色原样保留
        assert row == ("legacy", legacy_hash, "author")
        # 迁移后旧作者可正常登录，me 返回回填后的完整资料
        r = c.post("/api/auth/login", json={"username": "legacy", "password": "oldpass1"})
        assert r.status_code == 200 and r.json()["role"] == "author"
        me = c.get("/api/auth/me", headers=_headers(r.json()["token"])).json()
        assert me["display_name"] == "legacy"  # 迁移回填 display_name=username
        assert me["profile"]["avatar_style"] == "ring" and me["settings"] == {}


# ---------- T2.2/T2.3 自己资料与偏好 ----------

def test_reader_updates_own_profile(tmp_path):
    with _fresh_client(tmp_path) as c:
        _reg(c, "boss", "secret1")
        reader = _reg(c, "r1", "secret1")
        h = _headers(reader["token"])
        r = c.put("/api/auth/me/profile", json={
            "display_name": "小星", "bio": "读者简介", "avatar": "",
            "avatar_style": "accent",
            "links": [{"id": "github", "label": "GitHub",
                       "url": "https://github.com/r1", "show": True}]}, headers=h)
        assert r.status_code == 200
        body = r.json()
        assert body["display_name"] == "小星"
        assert body["profile"]["bio"] == "读者简介"
        assert body["profile"]["links"][0]["url"] == "https://github.com/r1"
        # 持久化一致（重新读取）
        me = c.get("/api/auth/me", headers=h).json()
        assert me["display_name"] == "小星" and me["profile"]["avatar_style"] == "accent"
        # 非法 avatar_style 被 422 拒绝
        assert c.put("/api/auth/me/profile", json={"avatar_style": "blink"},
                     headers=h).status_code == 422
        # 未登录不可更新
        assert c.put("/api/auth/me/profile", json={"bio": "x"}).status_code == 401


def test_me_returns_extended_fields(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "u1", "secret1")
        me = c.get("/api/auth/me", headers=_headers(u["token"])).json()
        assert me["username"] == "u1" and me["role"] == "author"
        assert me["display_name"] == "u1"
        assert me["profile"] == {"display_name": "u1", "bio": "", "avatar": "",
                                 "avatar_style": "ring", "links": []}
        assert me["settings"] == {}
        assert "password" not in me and "password_hash" not in me


def test_update_user_settings_merges(tmp_path):
    with _fresh_client(tmp_path) as c:
        u = _reg(c, "s1", "secret1")
        h = _headers(u["token"])
        r1 = c.put("/api/auth/me/settings", json={"settings": {"music": {"volume": 0.5}}}, headers=h)
        assert r1.status_code == 200 and r1.json()["settings"]["music"]["volume"] == 0.5
        # 二次写入为合并而非覆盖
        r2 = c.put("/api/auth/me/settings",
                   json={"settings": {"hero": {"autoplay": True}}}, headers=h)
        assert r2.json()["settings"]["music"]["volume"] == 0.5
        assert r2.json()["settings"]["hero"]["autoplay"] is True


# ---------- T2.2/T2.3 作者用户管理 ----------

def test_reader_cannot_access_user_management(tmp_path):
    with _fresh_client(tmp_path) as c:
        _reg(c, "boss", "secret1")
        reader = _reg(c, "r1", "secret1")
        h = _headers(reader["token"])
        assert c.get("/api/auth/users", headers=h).status_code == 403
        assert c.get("/api/auth/users").status_code == 401
        rid = reader["id"]
        assert c.post(f"/api/auth/users/{rid}/reset-password",
                      json={"new_password": "hacked9"}, headers=h).status_code == 403
        assert c.delete(f"/api/auth/users/{rid}", headers=h).status_code == 403


def test_author_manages_users(tmp_path):
    with _fresh_client(tmp_path) as c:
        author = _reg(c, "boss", "secret1")
        ah = _headers(author["token"])
        reader = _reg(c, "reader9", "secret1")
        rid = reader["id"]
        # 列表：含全部用户且不含密码哈希
        users = c.get("/api/auth/users", headers=ah).json()
        assert {u["username"] for u in users} >= {"boss", "reader9"}
        assert all("password" not in u and "password_hash" not in u for u in users)
        # 重置读者密码：旧密码失效、新密码可登录
        assert c.post(f"/api/auth/users/{rid}/reset-password",
                      json={"new_password": "newpass9"}, headers=ah).status_code == 200
        assert c.post("/api/auth/login",
                      json={"username": "reader9", "password": "secret1"}).status_code == 401
        assert c.post("/api/auth/login",
                      json={"username": "reader9", "password": "newpass9"}).status_code == 200
        # 删除读者
        assert c.delete(f"/api/auth/users/{rid}", headers=ah).status_code == 200
        assert c.post("/api/auth/login",
                      json={"username": "reader9", "password": "newpass9"}).status_code == 401
        # 不可删除作者（含自己）
        assert c.delete(f"/api/auth/users/{author['id']}", headers=ah).status_code == 403
        # 目标不存在 404
        assert c.delete("/api/auth/users/no-such-uid", headers=ah).status_code == 404


# ---------- T2.4 PUT /api/account 放宽 ----------

def test_account_put_reader_writes_own_author_writes_md(tmp_path):
    with _fresh_client(tmp_path) as c:
        author = _reg(c, "a1", "secret1")
        ah = _headers(author["token"])
        # 作者写 account.md（现状不变，仍是前台单一事实源）
        r = c.put("/api/account", json={"name": "作者昵称", "bio": "作者简介", "avatar": "",
                                        "avatar_style": "ring", "links": []}, headers=ah)
        assert r.status_code == 200 and r.json()["name"] == "作者昵称"
        # 读者写自己的 users 行 profile，不影响作者展示资料
        reader = _reg(c, "r2", "secret1")
        rh = _headers(reader["token"])
        r2 = c.put("/api/account", json={"name": "读者昵称", "bio": "读者简介", "avatar": "",
                                         "avatar_style": "gradient", "links": []}, headers=rh)
        assert r2.status_code == 200
        me = c.get("/api/auth/me", headers=rh).json()
        assert me["display_name"] == "读者昵称" and me["profile"]["bio"] == "读者简介"
        # 访客读到的仍是作者资料（向后兼容）
        assert c.get("/api/account").json()["name"] == "作者昵称"
        # 未登录不可写
        assert c.put("/api/account", json={"name": "x", "bio": "", "avatar": "",
                                           "avatar_style": "ring", "links": []}).status_code == 401


# ---------- T5.1 音乐路由 ----------

def test_music_empty_dir_returns_empty_tracks(tmp_path):
    with _fresh_client(tmp_path) as c:
        r = c.get("/api/music")
        assert r.status_code == 200 and r.json() == {"tracks": []}


def test_music_lists_tracks_and_serves_files(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.config import settings
        settings.ensure_dirs()
        (settings.music_dir / "silent.m4a").write_bytes(b"\x00\x00")
        (settings.music_dir / "星河.mp3").write_bytes(b"ID3fake-audio")
        (settings.music_dir / "星河.lrc").write_text("[00:01.00]歌词行", encoding="utf-8")
        (settings.music_dir / "notes.txt").write_text("not audio", encoding="utf-8")

        tracks = c.get("/api/music").json()["tracks"]
        assert [t["id"] for t in tracks] == ["silent", "星河"]  # 仅音频扩展名、按名排序
        star = next(t for t in tracks if t["id"] == "星河")
        assert star["name"] == "星河" and star["lrc"] == "[00:01.00]歌词行"
        assert star["url"] == "/api/music/file/星河.mp3"
        silent = next(t for t in tracks if t["id"] == "silent")
        assert silent["lrc"] is None
        # 音频/歌词可静态播放
        assert c.get(star["url"]).content == b"ID3fake-audio"
        assert c.get(star["url"].rsplit(".", 1)[0] + ".lrc").text == "[00:01.00]歌词行"
        assert c.get("/api/music/file/缺失.mp3").status_code == 404


def test_music_file_rejects_path_traversal(tmp_path):
    with _fresh_client(tmp_path) as c:
        # 相对路径 / 反斜杠 / 编码穿越均拒绝（400/404，绝不返回 music 目录外文件）
        assert c.get("/api/music/file/..%2F..%2Fboke.db").status_code in (400, 404)
        assert c.get("/api/music/file/..\\boke.db").status_code in (400, 404)
        assert c.get("/api/music/file/sub%2Fsecret.mp3").status_code in (400, 404)


# ---------- 第 30 轮：外链音源（from-url） ----------

def _serve_remote(tmp_path):
    """本地 HTTP 服务：/audio.mp3 返回假音频，/lrc 返回歌词文本。返回 (base_url, 关闭函数)。"""
    import http.server
    import threading

    AUDIO = b"ID3remote-audio-bytes"
    LRC = "[00:00.50]远程歌词行"

    class _H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path.startswith("/audio"):
                body = AUDIO
                ctype = "audio/mpeg"
            elif self.path.startswith("/lrc"):
                body = LRC.encode("utf-8")
                ctype = "text/plain"
            else:
                self.send_response(404); self.end_headers(); return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):  # noqa: N802
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return f"http://127.0.0.1:{srv.server_address[1]}", srv.shutdown


def test_music_from_url_download_and_reference(tmp_path):
    base, close = _serve_remote(tmp_path)
    try:
        with _fresh_client(tmp_path) as c:
            author = _reg(c, "a1", "secret1")
            h = _headers(author["token"])
            # 下载落盘：音频入 music_dir、歌词文本入库、url 走本地播放
            r = c.post("/api/music/from-url", json={
                "url": f"{base}/audio.mp3", "lrc_url": f"{base}/lrc",
                "name": "远程歌", "download": True}, headers=h)
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["name"] == "远程歌" and body["lrc"] == "[00:00.50]远程歌词行"
            assert body["url"].startswith("/api/music/file/")
            assert c.get(body["url"]).content == b"ID3remote-audio-bytes"
            # 仅引用外链：url 透传原链接
            r2 = c.post("/api/music/from-url", json={
                "url": f"{base}/audio.mp3", "download": False}, headers=h)
            assert r2.status_code == 200
            assert r2.json()["url"] == f"{base}/audio.mp3"
            assert r2.json()["name"] == "audio"  # 缺省歌名取 URL 文件名
            # 非作者 403
            reader = _reg(c, "r9", "secret1")
            assert c.post("/api/music/from-url", json={"url": f"{base}/audio.mp3"},
                          headers=_headers(reader["token"])).status_code == 403
    finally:
        close()


def test_music_from_url_rejects_bad_input(tmp_path):
    with _fresh_client(tmp_path) as c:
        author = _reg(c, "a1", "secret1")
        h = _headers(author["token"])
        # 非 http/https 协议拒绝
        assert c.post("/api/music/from-url", json={"url": "ftp://x/a.mp3"},
                      headers=h).status_code == 400
        # 下载非音频内容拒绝（本测试不起服务，用不可达链接验证 502 分支）
        assert c.post("/api/music/from-url", json={"url": "http://127.0.0.1:1/a.mp3",
                      "download": True}, headers=h).status_code == 502
