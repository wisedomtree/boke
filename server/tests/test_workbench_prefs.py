"""工作台个人化偏好（ADR-102）：作者校验、严格归一化、落 settings.json 后可回读。"""
from __future__ import annotations

import os

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")


def _fresh_client(tmp_path):
    import sys

    from fastapi.testclient import TestClient

    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app

    return TestClient(app)


def _author(c) -> dict:
    token = c.post("/api/auth/register", json={"username": "bob", "password": "secret1"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def _valid_prefs() -> dict:
    return {
        "pinned": ["trending", "web"],
        "desktop": [
            {"key": "panel:trending", "x": 0, "y": 0},
            {"key": "panel:chat", "x": 1, "y": 0},
            {"key": "fav:f1", "x": 2, "y": 0},
        ],
        "favorites": [
            {"id": "f1", "title": "示例站", "url": "https://example.com/a", "icon": "link"},
        ],
        "apps": {"trending": {"title": "热点", "icon": "trending"}},
        "wallpaper": {"kind": "paper", "pattern": "grid", "src": "", "dim": 0.2},
    }


def test_prefs_requires_author(tmp_path):
    with _fresh_client(tmp_path) as c:
        assert c.get("/api/workbench/prefs").status_code in (401, 403)
        assert c.put("/api/workbench/prefs", json=_valid_prefs()).status_code in (401, 403)


def test_prefs_default_is_empty(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        r = c.get("/api/workbench/prefs", headers=h)
        assert r.status_code == 200
        assert r.json()["prefs"] is None


def test_prefs_roundtrip(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        r = c.put("/api/workbench/prefs", json=_valid_prefs(), headers=h)
        assert r.status_code == 200
        saved = r.json()["prefs"]
        assert saved["pinned"] == ["trending", "web"]
        assert saved["desktop"][2] == {"key": "fav:f1", "x": 2, "y": 0}
        assert saved["wallpaper"]["pattern"] == "grid"
        again = c.get("/api/workbench/prefs", headers=h).json()["prefs"]
        assert again == saved


def test_prefs_rejects_unknown_pin_and_duplicates(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        bad = _valid_prefs()
        bad["pinned"] = ["chat"]  # 预置面板不可固定
        assert c.put("/api/workbench/prefs", json=bad, headers=h).status_code == 400
        bad["pinned"] = ["web", "web"]
        assert c.put("/api/workbench/prefs", json=bad, headers=h).status_code == 400


def test_prefs_rejects_bad_desktop_keys_and_coords(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        bad = _valid_prefs()
        bad["desktop"][0]["key"] = "panel:unknown"
        assert c.put("/api/workbench/prefs", json=bad, headers=h).status_code == 400
        bad = _valid_prefs()
        bad["desktop"][0]["x"] = 99
        # 坐标越界由 pydantic 字段约束拦下（422），语义同 400
        assert c.put("/api/workbench/prefs", json=bad, headers=h).status_code in (400, 422)


def test_prefs_rejects_bad_favorites(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        bad = _valid_prefs()
        bad["favorites"][0]["url"] = "javascript:alert(1)"
        assert c.put("/api/workbench/prefs", json=bad, headers=h).status_code == 400
        bad = _valid_prefs()
        bad["favorites"].append({"id": "f2", "title": "重复", "url": "https://example.com/a", "icon": "link"})
        assert c.put("/api/workbench/prefs", json=bad, headers=h).status_code == 400
        bad = _valid_prefs()
        bad["favorites"][0]["icon"] = "http://evil"
        assert c.put("/api/workbench/prefs", json=bad, headers=h).status_code == 400


def test_prefs_rejects_external_wallpaper(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _author(c)
        bad = _valid_prefs()
        bad["wallpaper"] = {"kind": "upload", "pattern": "plain", "src": "javascript:alert(1)", "dim": 0.2}
        assert c.put("/api/workbench/prefs", json=bad, headers=h).status_code == 400
        ok = _valid_prefs()
        ok["wallpaper"] = {"kind": "upload", "pattern": "plain", "src": "/api/images/a.png", "dim": 0.2}
        assert c.put("/api/workbench/prefs", json=ok, headers=h).status_code == 200
