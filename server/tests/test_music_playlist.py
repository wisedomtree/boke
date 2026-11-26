"""歌单读取（E1 本地文件 + E2 酷狗公开歌单）：纯函数单测 + 路由集成测试。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_music_playlist.py -q
说明：与 test_multiuser_music.py 同款隔离（独立 BOKE_DATA_ROOT + 重载 app）。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("BOKE_LLM_KEY", "")          # demo 模式，不产生外部调用
os.environ["BOKE_REBUILD_ON_STARTUP"] = "0"        # 关启动重建线程，避免与测试事务抢 SQLite 锁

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


# ---------- E1 本地歌单解析（纯函数） ----------

def test_parse_m3u(tmp_path):
    from app.knowledge import music_import
    text = ("#EXTM3U\n"
            "#EXTINF:210,周杰伦 - 晴天\n"
            "/legacy/晴天.mp3\n"
            "#EXTINF:198,Taylor Swift - Love Story\n"
            "https://cdn.example.com/love-story.mp3\n")
    entries = music_import.parse_playlist(text, "list.m3u")
    assert [(e.name, e.artist) for e in entries] == [
        ("晴天", "周杰伦"), ("Love Story", "Taylor Swift")]
    assert entries[0].ref == "/legacy/晴天.mp3"
    assert entries[1].ref.startswith("https://")


def test_parse_txt_splits_artist_and_ref(tmp_path):
    from app.knowledge import music_import
    text = "晴天.mp3\n周杰伦 - 稻香\n# 注释行\n\n"
    entries = music_import.parse_playlist(text, "list.txt")
    assert [(e.name, e.artist, e.ref) for e in entries] == [
        ("晴天", None, "晴天.mp3"), ("稻香", "周杰伦", None)]


def test_parse_csv_and_json(tmp_path):
    from app.knowledge import music_import
    csv_text = "name,artist,album,url\n晴天,周杰伦,叶惠美,晴天.mp3\n,林俊杰,,\n"
    rows = music_import.parse_playlist(csv_text, "list.csv")
    assert len(rows) == 1                       # 第二行无歌名亦无引用 → 丢弃
    assert (rows[0].name, rows[0].artist, rows[0].album, rows[0].ref) == (
        "晴天", "周杰伦", "叶惠美", "晴天.mp3")

    json_text = '{"tracks":[{"title":"起风了","singer":"买辣椒也用券","url":"a.mp3"}]}'
    jrows = music_import.parse_playlist(json_text, "list.json")
    assert [(r.name, r.artist, r.ref) for r in jrows] == [("起风了", "买辣椒也用券", "a.mp3")]


def test_parse_content_sniff_without_ext(tmp_path):
    from app.knowledge import music_import
    # 无扩展名时按内容嗅探：JSON / M3U 都能识别
    assert music_import.parse_playlist('[{"name":"A"}]')[0].name == "A"
    assert music_import.parse_playlist("#EXTM3U\n#EXTINF:1,X - Y\nref.mp3")[0].name == "Y"
    assert music_import.parse_playlist("") == []


def test_parse_dedupes_adjacent(tmp_path):
    from app.knowledge import music_import
    entries = music_import.parse_playlist("a.mp3\na.mp3\nb.mp3", "l.txt")
    assert [e.name for e in entries] == ["a", "b"]


# ---------- E2 平台识别与酷狗读取 ----------

def test_detect_provider_and_extract_id():
    from app.knowledge import music_platform
    assert music_platform.detect_provider("https://www.kugou.com/yy/special/single/123456.html") == "kugou"
    assert music_platform.detect_provider("654321") == "kugou"
    assert music_platform.detect_provider("https://music.163.com/#/playlist?id=1") is None
    assert music_platform.detect_provider("") is None

    assert music_platform.extract_kugou_id("https://www.kugou.com/yy/special/single/123456.html") == "123456"
    assert music_platform.extract_kugou_id("https://m.kugou.com/plist/list/778899") == "778899"
    assert music_platform.extract_kugou_id("https://x.com/a?specialid=42") == "42"
    assert music_platform.extract_kugou_id("not-a-link") is None


def test_fetch_kugou_playlist_parses_and_strips_prefix(tmp_path, monkeypatch):
    with _fresh_client(tmp_path):
        from app.knowledge import music_platform as mp

        def fake_page(special_id, page, timeout):
            return {"info": [
                {"filename": "周杰伦 - 晴天", "singername": "周杰伦", "album_name": "叶惠美"},
                {"filename": "纯音乐", "singername": "群星", "album_name": ""},
            ]}

        monkeypatch.setattr(mp, "_kugou_page", fake_page)
        entries = mp.fetch_kugou_playlist("123456")
        assert [(e.name, e.artist) for e in entries] == [("晴天", "周杰伦"), ("纯音乐", "群星")]
        assert all(e.ref is None for e in entries)      # 公开接口不落地音源


def test_fetch_public_playlist_rejects_other_platform(tmp_path):
    with _fresh_client(tmp_path):
        from app.knowledge import music_platform as mp
        try:
            mp.fetch_public_playlist("https://music.163.com/playlist?id=1")
            raise AssertionError("应抛 PlaylistFetchError")
        except mp.PlaylistFetchError:
            pass


# ---------- 路由：鉴权 ----------

def test_import_playlist_requires_author(tmp_path):
    with _fresh_client(tmp_path) as c:
        assert c.post("/api/music/import-playlist", json={"content": "a.mp3"}).status_code == 401
        _reg(c, "boss", "secret1")                      # 首个用户 = 作者
        reader = _reg(c, "r1", "secret1")
        r = c.post("/api/music/import-playlist", json={"content": "a.mp3"},
                   headers=_headers(reader["token"]))
        assert r.status_code == 403


def test_import_playlist_requires_source(tmp_path):
    with _fresh_client(tmp_path) as c:
        author = _reg(c, "boss", "secret1")
        r = c.post("/api/music/import-playlist", json={}, headers=_headers(author["token"]))
        assert r.status_code == 400


# ---------- 路由：本地歌单预览与写入 ----------

def test_import_local_playlist_preview_then_commit(tmp_path):
    with _fresh_client(tmp_path) as c:
        author = _reg(c, "boss", "secret1")
        ah = _headers(author["token"])
        from app.config import settings
        settings.ensure_dirs()
        (settings.music_dir / "晴天.mp3").write_bytes(b"ID3fake")
        # missing.mp3 故意不创建，用于校验「引用文件不存在」→ 不可入库

        content = "晴天.mp3\nmissing.mp3\nhttps://cdn.example.com/remote.mp3\n"
        # 预览：零副作用
        r = c.post("/api/music/import-playlist",
                   json={"content": content, "filename": "list.txt"}, headers=ah)
        assert r.status_code == 200
        body = r.json()
        assert body["provider"] == "file" and body["total"] == 3
        assert body["created"] == 0
        assert [row["playable"] for row in body["rows"]] == [True, False, True]
        assert body["rows"][0]["url"] == "/api/music/file/晴天.mp3"
        assert body["rows"][1]["url"] is None
        assert body["rows"][2]["url"] == "https://cdn.example.com/remote.mp3"

        # 写入：仅具备音源的 2 条入库
        r2 = c.post("/api/music/import-playlist",
                    json={"content": content, "filename": "list.txt", "commit": True}, headers=ah)
        assert r2.json()["created"] == 2
        tracks = c.get("/api/music").json()["tracks"]
        assert {t["url"] for t in tracks} == {
            "/api/music/file/晴天.mp3", "https://cdn.example.com/remote.mp3"}

        # 二次提交：按 audio_path 去重，全部跳过
        r3 = c.post("/api/music/import-playlist",
                    json={"content": content, "filename": "list.txt", "commit": True}, headers=ah)
        assert r3.json()["created"] == 0
        assert len(c.get("/api/music").json()["tracks"]) == 2


# ---------- 路由：酷狗公开歌单 ----------

def test_import_playlist_from_kugou_url(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import music_platform as mp
        from app.knowledge.music_import import PlaylistEntry
        monkeypatch.setattr(mp, "fetch_public_playlist", lambda *a, **k: (
            "kugou", [PlaylistEntry("晴天", "周杰伦", "叶惠美", None),
                      PlaylistEntry("稻香", "周杰伦", "魔杰座", None)]))
        author = _reg(c, "boss", "secret1")
        r = c.post("/api/music/import-playlist",
                   json={"url": "https://www.kugou.com/yy/special/single/123456.html"},
                   headers=_headers(author["token"]))
        body = r.json()
        assert body["provider"] == "kugou" and body["total"] == 2
        assert body["playable"] == 0                    # 平台仅元数据，无音源
        assert body["rows"][0]["artist"] == "周杰伦" and body["rows"][0]["url"] is None


def test_import_playlist_kugou_failure_returns_502(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import music_platform as mp

        def boom(*a, **k):
            raise mp.PlaylistFetchError("酷狗接口不可达：timed out")

        monkeypatch.setattr(mp, "fetch_public_playlist", boom)
        author = _reg(c, "boss", "secret1")
        r = c.post("/api/music/import-playlist", json={"url": "654321"},
                   headers=_headers(author["token"]))
        assert r.status_code == 502
        assert "本地歌单文件" in r.json()["detail"]["message"]      # 提示降级方案