"""音乐账号绑定（第 42 轮）：签名固定向量 / 状态解析 / 加密往返 / 路由门禁。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_music_account.py -q
说明：路由用例与 test_ma_account.py 同款隔离（独立 BOKE_DATA_ROOT + 重载 app），不触网。
"""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")          # demo 模式，不产生外部调用
os.environ["BOKE_REBUILD_ON_STARTUP"] = "0"        # 关启动重建线程，避免与测试事务并发争锁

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


# ---------- 上游签名（固定向量，防无意改动破坏上游协议） ----------

def test_sign_web_fixed_vector():
    from app.knowledge._kugou import sign_web
    assert sign_web({"b": "你好", "a": 1}) == "c793de8b1a44feeae4ff39bb92f89177"


def test_sign_android_fixed_vector():
    from app.knowledge._kugou import sign_android
    assert sign_android({"b": "你好", "a": 1}) == "f3eaf77806621c75c106d31c2d684066"


def test_url_sign_key_fixed_vector():
    from app.knowledge._kugou import url_sign_key
    assert url_sign_key("HASH123", "MID9", "77") == "bed1831be50a26a951715d4f98b9c759"


def test_sign_is_key_order_independent():
    from app.knowledge._kugou import sign_web
    assert sign_web({"a": 1, "b": 2, "c": 3}) == sign_web({"c": 3, "b": 2, "a": 1})


# ---------- 设备指纹 ----------

def test_device_shape():
    from app.knowledge._kugou import new_device
    d = new_device()
    assert d["dfid"] == "-"
    assert len(d["guid"]) == 32 and len(d["mid"]) >= 20 and d["mid"].isdigit()
    assert len(d["dev"]) == 10 and d["mac"] == "02:00:00:00:00:00"


# ---------- 状态与响应解析 ----------

def test_qr_state_mapping():
    from app.knowledge._kugou import qr_state
    assert qr_state(0) == "expired"
    assert qr_state(1) == "waiting"
    assert qr_state(2) == "scanned"
    assert qr_state(4) == "confirmed"
    assert qr_state(None) == "waiting"        # 未知/缺字段按等待处理


def test_success_judgement():
    from app.knowledge._kugou import _success
    assert _success({"status": 1, "error_code": 0, "data": {}}) is True
    assert _success({"status": 0, "error_code": 0, "data": {}}) is False      # status==0 失败
    assert _success({"status": 1, "error_code": 20010, "data": {}}) is False  # 业务错误码
    assert _success({"status": 1, "error_code": 0}) is False                  # 缺 data
    assert _success(None) is False


def test_song_meta_split_and_fallback():
    from app.knowledge._kugou import KugouClient
    m = KugouClient._song_meta({"filename": "周杰伦 - 晴天", "hash": "H1", "audio_id": 42, "duration": 269})
    assert m["name"] == "晴天" and m["artist"] == "周杰伦"
    assert m["hash"] == "H1" and m["audio_id"] == "42" and m["duration"] == 269
    # 无分隔符且缺 hash：name 取原名，hash 空（后续不可播放）
    m2 = KugouClient._song_meta({"name": "纯音乐", "singer_name": "X"})
    assert m2["name"] == "纯音乐" and m2["artist"] == "X" and m2["hash"] == ""


def test_song_meta_real_upstream_shape():
    """回归（实测）：真实歌单条目的字段名与旧假设不同——name 带扩展名、歌手在 singerinfo、
    时长 timelen 为毫秒、album_audio_id 实际来自 mixsongid（raw 的 audio_id 恒为 0）。"""
    from app.knowledge._kugou import KugouClient
    raw = {"name": "金志文 - 自娱自乐.mp3", "hash": "ABC", "audio_id": 0, "mixsongid": 333930650,
           "timelen": 225000, "singerinfo": [{"name": "金志文"}],
           "albuminfo": {"album_name": "自娱自乐"}}
    m = KugouClient._song_meta(raw)
    assert m["name"] == "自娱自乐" and m["artist"] == "金志文"
    assert m["album"] == "自娱自乐" and m["duration"] == 225
    assert m["hash"] == "ABC" and m["audio_id"] == "333930650"


def test_cover_url_normalizes_and_falls_back():
    """封面（第47轮）：上游字段分散，必须按可靠度兜底并统一成可直接 <img src> 的绝对 URL。

    - trans_param.union_cover 最稳，且含 `{size}` 占位符（不替换会 404）；
    - 回退 album_img / albuminfo.img；
    - 协议相对 `//` 补 https:，http: 升 https:；
    - 全部缺失时返回空串，前端用生成封面兜底。
    """
    from app.knowledge._kugou import _cover_url
    assert _cover_url({"trans_param": {"union_cover": "//p1.kugou.com/x/{size}.jpg"}}) \
        == "https://p1.kugou.com/x/240.jpg"
    assert _cover_url({"album_img": "http://p2.kugou.com/a.jpg"}) == "https://p2.kugou.com/a.jpg"
    assert _cover_url({}, {"img": "//p3.kugou.com/b/{size}.png"}) == "https://p3.kugou.com/b/240.png"
    assert _cover_url({"cover": "   "}) == ""
    # _song_meta 透出 cover 字段（空值为 None，前端据此回退生成封面）
    from app.knowledge._kugou import KugouClient
    m = KugouClient._song_meta({"name": "x", "album_img": "//p4.kugou.com/c.jpg"})
    assert m["cover"] == "https://p4.kugou.com/c.jpg"
    assert KugouClient._song_meta({"name": "y"})["cover"] is None


def test_playlists_real_upstream_shape(monkeypatch):
    """回归（实测）：歌单数量字段为 count（非 songcount），创建人为 list_create_username。"""
    from app.knowledge import _kugou
    fake = lambda *a, **k: {"status": 1, "error_code": 0, "data": {"info": [
        {"listid": 1, "name": "默认收藏", "pic": "p", "count": 73, "list_create_username": "摆烂小佳"},
    ]}}
    monkeypatch.setattr(_kugou.KugouClient, "_request", fake)
    got = _kugou.KugouClient(_kugou.new_device()).playlists()
    assert got == [{"id": "1", "name": "默认收藏", "cover": "p", "song_count": 73, "creator": "摆烂小佳"}]


def test_song_url_sends_required_params(monkeypatch):
    """回归（实测）：/v5/url 缺 pidversion 报 "illegal pid or pidversion"、缺 behavior 报
    "illegal behavior"，两个都必须带，否则任何曲目都取不到直链（之前「歌单能取到但不能播放」的根因）。"""
    from app.knowledge import _kugou
    captured: dict = {}

    def fake(self, base, path, method, *, module_params=None, module_data=None,
             encrypt="android", extra_headers=None):
        captured.update(module_params or {})
        return {"status": 1, "error_code": 0, "url": ["http://cdn/x.mp3"]}

    monkeypatch.setattr(_kugou.KugouClient, "_request", fake)
    c = _kugou.KugouClient(_kugou.new_device(), token="t", userid=1)
    assert c.song_url("H", "42") == "http://cdn/x.mp3"
    assert captured.get("pidversion") == 3001 and captured.get("behavior") == "play"
    assert captured.get("album_audio_id") == "42" and "key" in captured


def test_song_url_returns_none_when_upstream_empty(monkeypatch):
    """VIP/加密音源：上游返回无 url → None（前端据此顺延下一首，而非报错）。"""
    from app.knowledge import _kugou
    monkeypatch.setattr(_kugou.KugouClient, "_request",
                        lambda *a, **k: {"status": 0, "error_code": 0, "error": "illegal pid or pidversion"})
    c = _kugou.KugouClient(_kugou.new_device(), token="t", userid=1)
    assert c.song_url("H", "42") is None
    assert c.song_url("", "42") is None


# ---------- 凭据加密 ----------

def test_secret_roundtrip_unicode():
    from app import _secret
    for raw in ("", "hello-token-123", "中文 token / 特殊符!@#"):
        assert _secret.unseal(_secret.seal(raw)) == raw


def test_secret_prefix_and_tamper():
    from app import _secret
    blob = _secret.seal("x")
    assert blob.startswith("dpapi:") or blob.startswith("plain:")
    with pytest.raises(ValueError):
        _secret.unseal("dpapi:not-a-valid-base64-blob")  # 解密失败 → 视为无效凭据


# ---------- 路由门禁 ----------

def test_providers_requires_author(tmp_path):
    with _fresh_client(tmp_path) as c:
        assert c.get("/api/music/account/providers").status_code == 401
        _reg(c, "author1", "secret1")                     # 首个注册 = author
        r = c.post("/api/auth/login", json={"username": "author1", "password": "secret1"}).json()
        res = c.get("/api/music/account/providers", headers=_headers(r["token"]))
        assert res.status_code == 200
        provs = res.json()["providers"]
        assert provs[0]["id"] == "kugou" and provs[0]["bound"] is False


def test_reader_forbidden(tmp_path):
    with _fresh_client(tmp_path) as c:
        _reg(c, "author1", "secret1")
        _reg(c, "reader1", "secret1")                     # 第二个注册 = reader
        r = c.post("/api/auth/login", json={"username": "reader1", "password": "secret1"}).json()
        assert c.get("/api/music/account/providers", headers=_headers(r["token"])).status_code == 403


def test_unbound_playlists_409(tmp_path):
    with _fresh_client(tmp_path) as c:
        _reg(c, "author2", "secret1")
        r = c.post("/api/auth/login", json={"username": "author2", "password": "secret1"}).json()
        h = _headers(r["token"])
        assert c.get("/api/music/account/kugou/playlists", headers=h).status_code == 409
        assert c.get("/api/music/account/kugou/song-url?hash=H", headers=h).status_code == 409
        assert c.get("/api/music/account/kugou/playlists/1/songs", headers=h).status_code == 409


def test_song_url_requires_hash(tmp_path):
    with _fresh_client(tmp_path) as c:
        _reg(c, "author3", "secret1")
        r = c.post("/api/auth/login", json={"username": "author3", "password": "secret1"}).json()
        # 缺 hash 先于绑定检查：400 参数校验
        assert c.get("/api/music/account/kugou/song-url", headers=_headers(r["token"])).status_code == 400


# ---------- 歌词懒取（第 44 轮） ----------

def test_decode_lyric_base64_and_plain():
    import base64
    from app.knowledge._kugou import decode_lyric
    lrc = "[00:01.00]第一句\n[00:03.00]第二句"
    assert decode_lyric(base64.b64encode(lrc.encode()).decode()) == lrc   # 上游 content 为 base64
    assert decode_lyric(lrc) == lrc                                       # 明文 LRC 直接可用
    assert decode_lyric(None) is None and decode_lyric("   ") is None
    assert decode_lyric("just text without tag") is None                   # 无时间标签 → 视为无歌词
    assert decode_lyric("!!!not-base64!!!") is None


def test_kugou_lyric_search_then_download(monkeypatch):
    """歌词两跳：krcs/search 取候选（带 hash + album_audio_id）→ download 取 base64 content。"""
    import base64
    from app.knowledge import _kugou
    calls: list[str] = []

    def fake_plain(self, url):
        calls.append(url)
        if "/search" in url:
            return {"status": 1, "candidates": [{"id": 7, "accesskey": "AK"}]}
        return {"status": 1, "content": base64.b64encode(b"[00:01.00]hi").decode()}

    monkeypatch.setattr(_kugou.KugouClient, "_request_plain", fake_plain)
    c = _kugou.KugouClient(_kugou.new_device())
    assert c.lyric("H1", "42", 200) == "[00:01.00]hi"
    assert len(calls) == 2
    assert "hash=H1" in calls[0] and "album_audio_id=42" in calls[0] and "duration=200" in calls[0]
    assert "id=7" in calls[1] and "accesskey=AK" in calls[1] and "fmt=lrc" in calls[1]


def test_kugou_lyric_none_cases(monkeypatch):
    """无 hash / 无候选 / download 无 content 一律 None（纯音乐与检索失败同样走这条路径）。"""
    from app.knowledge import _kugou
    c = _kugou.KugouClient(_kugou.new_device())
    assert c.lyric("") is None
    monkeypatch.setattr(_kugou.KugouClient, "_request_plain",
                        lambda self, url: {"status": 1, "candidates": []})
    assert c.lyric("H1") is None
    monkeypatch.setattr(_kugou.KugouClient, "_request_plain",
                        lambda self, url: {"status": 1} if "/search" in url else {"status": 1})
    assert c.lyric("H1") is None


def test_music_account_lyric_swallows_upstream_error(monkeypatch):
    """歌词是非关键数据：上游异常必须降级为 None，不能把 502 抛给路由层。"""
    from app.knowledge import _kugou, music_account

    def boom(self, *a, **k):
        raise _kugou.KugouError("upstream down")

    monkeypatch.setattr(_kugou.KugouClient, "lyric", boom)
    monkeypatch.setattr(music_account, "client_for", lambda p: _kugou.KugouClient(_kugou.new_device()))
    assert music_account.lyric("kugou", "H1") is None


def test_lyric_route_returns_null(tmp_path):
    with _fresh_client(tmp_path) as c:
        _reg(c, "author1", "secret1")
        r = c.post("/api/auth/login", json={"username": "author1", "password": "secret1"}).json()
        h = _headers(r["token"])
        assert c.get("/api/music/account/kugou/lyric", headers=h).status_code == 400   # 缺 hash


# ---------- 音源同源代理（第 44 轮） ----------

def test_stream_requires_query_token(tmp_path):
    """<audio> 由浏览器原生发起、无法带 Authorization 头：令牌只能走查询参数 t。"""
    with _fresh_client(tmp_path) as c:
        _reg(c, "author1", "secret1")
        r = c.post("/api/auth/login", json={"username": "author1", "password": "secret1"}).json()
        assert c.get("/api/music/stream?provider=kugou&hash=H").status_code == 401
        # 带有效 t：门禁通过，走到业务层（未绑定 provider → 409）
        assert c.get(f"/api/music/stream?provider=kugou&hash=H&t={r['token']}").status_code == 409


def test_stream_requires_hash(tmp_path):
    with _fresh_client(tmp_path) as c:
        _reg(c, "author1", "secret1")
        r = c.post("/api/auth/login", json={"username": "author1", "password": "secret1"}).json()
        assert c.get(f"/api/music/stream?provider=kugou&t={r['token']}").status_code == 400


def test_stream_404_when_upstream_has_no_source(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import music_account
        monkeypatch.setattr(music_account, "song_url", lambda *a, **k: {"url": None, "quality": None})
        _reg(c, "author1", "secret1")
        r = c.post("/api/auth/login", json={"username": "author1", "password": "secret1"}).json()
        res = c.get(f"/api/music/stream?provider=kugou&hash=H&t={r['token']}")
        assert res.status_code == 404 and "VIP" in res.json()["detail"]["message"]


def test_stream_rejects_non_whitelist_host(tmp_path, monkeypatch):
    """防 SSRF：即便上游（或被篡改的响应）给出站外地址也绝不代取。"""
    with _fresh_client(tmp_path) as c:
        from app.knowledge import music_account
        monkeypatch.setattr(music_account, "song_url",
                            lambda *a, **k: {"url": "http://evil.example/x.mp3"})
        _reg(c, "author1", "secret1")
        r = c.post("/api/auth/login", json={"username": "author1", "password": "secret1"}).json()
        assert c.get(f"/api/music/stream?provider=kugou&hash=H&t={r['token']}").status_code == 400


def test_stream_proxies_range_and_normalizes_ctype(tmp_path, monkeypatch):
    """上游直链多为 application/octet-stream（外层响应带 nosniff，会被浏览器拒收解码），
    故须按扩展名归一为 audio/*；同时必须透传 Range 以支持拖动进度。"""
    captured: dict = {}

    class FakeResp:
        status = 206
        headers = {"Content-Type": "application/octet-stream", "Accept-Ranges": "bytes",
                   "Content-Length": "4", "Content-Range": "bytes 0-3/100"}

        def __init__(self):
            self._chunks = [b"ID3a", b""]

        def read(self, n=-1):
            return self._chunks.pop(0) if self._chunks else b""

        def close(self):
            pass

    def fake_open(req, timeout=None):
        captured["range"] = req.get_header("Range")
        captured["url"] = req.full_url
        return FakeResp()

    with _fresh_client(tmp_path) as c:
        from app.knowledge import music_account
        from app.routers import music as m
        monkeypatch.setattr(music_account, "song_url",
                            lambda *a, **k: {"url": "http://fs.kugou.com/x.mp3"})
        monkeypatch.setattr(m.urllib.request, "urlopen", fake_open)
        _reg(c, "author1", "secret1")
        r = c.post("/api/auth/login", json={"username": "author1", "password": "secret1"}).json()
        res = c.get(f"/api/music/stream?provider=kugou&hash=H&t={r['token']}",
                    headers={"Range": "bytes=0-"})
        assert res.status_code == 206
        assert res.content == b"ID3a"
        assert res.headers["content-type"] == "audio/mpeg"          # octet-stream 已归一
        assert res.headers["content-range"] == "bytes 0-3/100"      # 分段信息透传
        assert captured == {"range": "bytes=0-", "url": "http://fs.kugou.com/x.mp3"}


def test_unknown_provider_unbind_ok(tmp_path):
    """解绑是幂等清理，未知/未绑定 provider 也应返回 ok（前端重试友好）。"""
    with _fresh_client(tmp_path) as c:
        _reg(c, "author4", "secret1")
        r = c.post("/api/auth/login", json={"username": "author4", "password": "secret1"}).json()
        res = c.delete("/api/music/account/kugou", headers=_headers(r["token"]))
        assert res.status_code == 200 and res.json()["ok"] is True
