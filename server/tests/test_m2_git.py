"""Git 版本化（M2）回归：启用/禁用安全降级 / init+提交 / .gitignore 排除派生 / 自动提交 / API。

运行：server\\.venv\\Scripts\\python.exe -m pytest tests/test_m2_git.py -q
说明：GitPython 封装无 shell 拼接；未启用 git 时空操作不抛异常。
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _enable_git(tmp_path, auto=False):
    from app import runtime_settings
    runtime_settings.set("git_enabled", True)
    if auto:
        runtime_settings.set("git_auto_commit", True)


def _auth(c):
    t = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return {"Authorization": f"Bearer {t.json()['token']}"}


def _raw(tmp_path) -> Path:
    p = Path(tmp_path) / "llmwiki" / "raw"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------- 未启用：安全降级 ----------

def test_git_disabled_safe_noop(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import git_service
        c.get("/api/health")
        # 未启用 git_enabled（默认关）→ commit/ensure 空操作
        assert git_service.commit("x") is False
        assert git_service.ensure_repo() is False
        st = git_service.status()
        assert st.enabled is False and st.dirty == []


def test_git_disabled_api_reports(tmp_path):
    with _fresh_client(tmp_path) as c:
        h = _auth(c)
        c.get("/api/health")
        r = c.get("/api/git/status", headers=h).json()
        assert r["enabled"] is False
        assert c.post("/api/git/commit", headers=h, params={"message": "x"}).json()["committed"] is False


# ---------- 启用：init / commit / gitignore ----------

def test_git_enabled_commit_and_ignore_derived(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import git_service
        c.get("/api/health")
        _enable_git(tmp_path)
        assert git_service.ensure_repo() is True
        ( _raw(tmp_path) / "note.md").write_text("# 笔记\n\n正文", encoding="utf-8")
        committed = git_service.commit("首次导入")
        assert committed is True
        st = git_service.status()
        assert st.enabled and st.repo and st.committed >= 1
        # .gitignore 存在；派生索引未入库
        gi = Path(tmp_path) / ".gitignore"
        assert gi.exists() and "boke.db" in gi.read_text(encoding="utf-8")
        tracked = git_service.log()[0]["message"] if git_service.log() else ""
        assert "首次导入" in tracked
        # 无改动 → 不产生空提交
        assert git_service.commit("空提交") is False


def test_git_commits_only_factsource(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import git_service
        c.get("/api/health")
        _enable_git(tmp_path)
        git_service.ensure_repo()
        ( _raw(tmp_path) / "note.md").write_text("# 笔记", encoding="utf-8")
        git_service.commit("入库")
        import git
        repo = git.Repo(Path(tmp_path))
        files = set(b.path for b in repo.head.commit.tree.traverse())
        assert any("llmwiki/raw/note.md" in f for f in files)
        assert not any(f in ("boke.db", "settings.json") for f in files)


def test_auto_commit_on_ingest(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import git_service
        h = _auth(c)
        c.get("/api/health")
        _enable_git(tmp_path, auto=True)
        git_service.ensure_repo()
        c.post("/api/llmwiki/ingest",
               files={"files": ("auto.md", "# 自动提交\n\n正文".encode("utf-8"), "text/markdown")},
               headers=h)
        msgs = [l["message"] for l in git_service.log()]
        assert any("导入" in m for m in msgs)


def test_git_api_endpoint_is_author_only(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        # 首个注册用户自动成为作者；推第二个用户为 reader
        c.post("/api/auth/register", json={"username": "author1", "password": "secret1"})
        reader = c.post("/api/auth/register", json={"username": "reader2", "password": "secret1"})
        rh = {"Authorization": f"Bearer {reader.json()['token']}"}
        from app import runtime_settings
        runtime_settings.set("git_enabled", True)
        # reader 禁止写提交（require_author）
        assert c.post("/api/git/commit", headers=rh, params={"message": "x"}).status_code == 403