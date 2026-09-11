"""P0 安全修复回归：写接口鉴权 + 上传内容校验 + 登录限流。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_security_p0.py -q
说明：每个用例使用独立临时 BOKE_DATA_ROOT，并重载 app 模块以持有干净的 settings/内存态。
"""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")  # demo 模式，不产生外部调用

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    """隔离数据目录并重载 app，返回已进入 lifespan 的客户端。"""
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_unauthenticated_writes_are_rejected(tmp_path):
    """关于页 PUT、展示页写接口未登录一律 401（此前匿名可写）。"""
    with _fresh_client(tmp_path) as c:
        assert c.put("/api/about", json={"content": "# hi"}).status_code == 401
        assert c.post("/api/showcase", json={"name": "x"}).status_code == 401
        # 匿名删除同样拒绝
        assert c.delete("/api/showcase/whatever").status_code == 401
        assert c.delete("/api/showcase/p/download/f").status_code == 401


def test_author_can_write_reader_cannot(tmp_path):
    """首个用户为 author 可写关于页；第二个为 reader 写关于页被 403。"""
    with _fresh_client(tmp_path) as c:
        author = _reg(c, "alice", "secret1")
        assert author["role"] == "author"
        assert c.put("/api/about", json={"content": "# 关于我"},
                     headers=_headers(author["token"])).status_code == 200
        # 校验真正落库（单一事实来源）
        r = c.get("/api/about")
        assert "# 关于我" in r.json()["content"]

        reader = _reg(c, "bob", "secret2")
        assert reader["role"] == "reader"
        assert c.put("/api/about", json={"content": "# x"},
                     headers=_headers(reader["token"])).status_code == 403
        assert c.post("/api/showcase", json={"name": "x"},
                      headers=_headers(reader["token"])).status_code == 403


def test_upload_rejects_spoofed_content(tmp_path):
    """文本冒充 .png 或魔数不符 → 415；伪名扩展名同样拒绝。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "u1", "secret1")["token"]
        # 内容为文本却声明 .png
        r = c.post("/api/upload/image", files={"file": ("a.png", b"not an image", "image/png")},
                   headers=_headers(t))
        assert r.status_code in (415, 400)
        # 伪造魔数 PNG 头 + 后缀 .jpg
        r2 = c.post("/api/upload/image", files={"file": ("a.jpg", b"\x89PNG\r\n\x1a\nzzz", "image/jpeg")},
                    headers=_headers(t))
        assert r2.status_code == 415


def test_upload_accepts_valid_image_and_sanitizes_svg(tmp_path):
    """合法 PNG 通过；SVG 中 script / onload / javascript: 被剥离。"""
    with _fresh_client(tmp_path) as c:
        t = _reg(c, "s", "secret1")["token"]
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        r = c.post("/api/upload/image", files={"file": ("pic.png", png, "image/png")},
                   headers=_headers(t))
        assert r.status_code == 200
        assert r.json()["url"].startswith("/api/images/img-")

        evil = (b"<svg xmlns='http://www.w3.org/2000/svg'>"
                b"<script>alert(1)</script>"
                b"<circle onload='evil()' xlink:href='javascript:evil()'/></svg>")
        r2 = c.post("/api/upload/image", files={"file": ("x.svg", evil, "image/svg+xml")},
                    headers=_headers(t))
        assert r2.status_code == 200
        url = r2.json()["url"]
        stored = c.get(url).content
        assert b"script" not in stored.lower()
        assert b"onload" not in stored.lower()
        assert b"javascript:" not in stored.lower()


def test_login_throttle_after_repeated_failures(tmp_path):
    """同 IP 连续失败超过阈值后被限流 429，且正确口令也被拦。"""
    with _fresh_client(tmp_path) as c:
        _reg(c, "throttled", "secret1")
        body = {"username": "throttled", "password": "wrong!!"}
        codes = [c.post("/api/auth/login", json=body).status_code for _ in range(10)]
        assert 401 in codes
        # 第 11 次（含任意成功尝试）被限流
        assert c.post("/api/auth/login", json={"username": "throttled",
                                               "password": "secret1"}).status_code == 429


def _reg(c, name, pw):
    r = c.post("/api/auth/register", json={"username": name, "password": pw})
    return r.json()