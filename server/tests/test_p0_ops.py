"""P0 上线收敛回归：缓存头分级 / 设置批量写盘 / db 目录检查去重 / 文档开关 / 索引 / 健康检查。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_p0_ops.py -q
说明：需要干净 settings 的用例沿用 test_security_p0 的做法——隔离临时数据根并重载 app 模块。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from fastapi.testclient import TestClient


def _reload_app(data_root: Path, monkeypatch, **env: str):
    """隔离数据根并重载 app，返回未进入 lifespan 的 app 实例。"""
    monkeypatch.setenv("BOKE_DATA_ROOT", str(data_root))
    monkeypatch.setenv("BOKE_LLM_KEY", "")
    # 测试不跑后台重建：避免 index_meta 状态在断言期间抖动
    monkeypatch.setenv("BOKE_REBUILD_ON_STARTUP", "0")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return app


def test_cache_headers_are_graded_by_path(tmp_path, monkeypatch):
    """动态接口 no-store；上传物 7 天；Vite hash 产物 immutable；页面入口协商缓存。"""
    web_dist = tmp_path / "web_dist"
    (web_dist / "assets").mkdir(parents=True)
    (web_dist / "assets" / "app-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (web_dist / "index.html").write_text("<html></html>", encoding="utf-8")

    app = _reload_app(tmp_path, monkeypatch, BOKE_DOCS_ENABLED="0")
    from app.config import settings

    with TestClient(app) as c:
        assert c.get("/api/health").headers["cache-control"] == "no-store"

        settings.images_dir.mkdir(parents=True, exist_ok=True)
        (settings.images_dir / "p0.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        r = c.get("/api/images/p0.png")
        assert r.status_code == 200
        assert r.headers["cache-control"] == "public, max-age=604800"

        r2 = c.get("/assets/app-abc123.js")
        assert r2.status_code == 200
        assert r2.headers["cache-control"] == "public, max-age=31536000, immutable"

        # SPA 入口：no-cache（协商缓存），保证发版后立即生效
        assert c.get("/").headers["cache-control"] == "no-cache"


def test_health_reports_db_and_index(tmp_path, monkeypatch):
    """/api/health 保持 200 语义，附加 db/index 诊断字段。"""
    app = _reload_app(tmp_path, monkeypatch, BOKE_DOCS_ENABLED="0")
    with TestClient(app) as c:
        r = c.get("/api/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["db"] == "ok"
        assert "index" in body


def test_p0_indexes_are_created(tmp_path, monkeypatch):
    """存量/新库都由 init_db 幂等补齐两条 documents 索引。"""
    app = _reload_app(tmp_path, monkeypatch, BOKE_DOCS_ENABLED="0")
    with TestClient(app):
        pass  # 触发 lifespan.init_db()
    from app.db.database import db
    with db() as con:
        names = {row["name"] for row in con.execute("PRAGMA index_list(documents)")}
    assert {"idx_documents_public_updated", "idx_documents_category"} <= names


def test_docs_enabled_switch(tmp_path, monkeypatch):
    """默认开启在线文档；BOKE_DOCS_ENABLED=0 时 /api/docs 与 openapi.json 均 404。"""
    app_on = _reload_app(tmp_path / "on", monkeypatch, BOKE_DOCS_ENABLED="1")
    with TestClient(app_on) as c:
        assert c.get("/api/docs").status_code == 200
        assert c.get("/api/openapi.json").status_code == 200

    app_off = _reload_app(tmp_path / "off", monkeypatch, BOKE_DOCS_ENABLED="0")
    with TestClient(app_off) as c:
        assert c.get("/api/docs").status_code == 404
        assert c.get("/api/openapi.json").status_code == 404


def test_set_many_writes_settings_file_once(tmp_path, monkeypatch):
    """批量保存只读一次 + 写一次盘（逐键 set 会产生 9~11 次全量写回）。"""
    from app import runtime_settings

    target = tmp_path / "settings.json"
    monkeypatch.setattr(runtime_settings, "_PATH", target)
    saved = dict(runtime_settings._overrides)

    writes = {"n": 0}
    orig_write_text = Path.write_text

    def counting_write_text(self, *args, **kwargs):
        if self == target:
            writes["n"] += 1
        return orig_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", counting_write_text)
    try:
        runtime_settings.set_many({
            "top_k": 9, "min_score": 0.3, "chunk_size": 512, "chunk_overlap": 64,
        })
        assert writes["n"] == 1
        data = json.loads(target.read_text(encoding="utf-8"))
        assert data["top_k"] == 9
        assert data["chunk_size"] == 512
    finally:
        runtime_settings._overrides.clear()
        runtime_settings._overrides.update(saved)


def test_db_ensure_dirs_runs_once_per_process(tmp_path, monkeypatch):
    """db() 连续两次只触发一次目录检查（10 次 mkdir 不在高频路径重复执行）。"""
    from app.db import database

    class _StubSettings:
        sqlite_path = tmp_path / "t.db"
        calls = 0

        @classmethod
        def ensure_dirs(cls):
            cls.calls += 1

    monkeypatch.setattr(database, "_dirs_ready", False)
    monkeypatch.setattr(database, "settings", _StubSettings)

    with database.db() as con:
        con.execute("SELECT 1")
    with database.db() as con:
        con.execute("SELECT 1")

    assert _StubSettings.calls == 1


def test_factsource_roots_include_memory():
    """memory/ 是事实源，必须纳入 git 版本化与备份口径。"""
    from app.config import Settings

    s = Settings()
    assert s.memory_dir in s.factsource_roots()
    assert "memory" in {p.name for p in s.factsource_roots()}


def test_env_example_kept_tracked():
    """`.env.*` 全局忽略时，样例文件仍应可入库（防止样例被静默忽略）。"""
    root = Path(__file__).resolve().parents[2]
    assert (root / ".env.example").is_file()
    rules = (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "!.env.example" in [line.strip() for line in rules]
