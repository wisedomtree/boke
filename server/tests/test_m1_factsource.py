"""OKF 事实源 + 一致性（M1）回归：db 迁移 / 事实源扫描与路径安全 / manifest / 增量与全量重建。

运行：server\\.venv\\Scripts\\python.exe -m pytest tests/test_m1_factsource.py -q
说明：每用例独立临时 BOKE_DATA_ROOT 并重载 app；重建用后台线程，轮询 get_status 直到 done。
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault("BOKE_LLM_KEY", "")
os.environ.setdefault("BOKE_REBUILD_ON_STARTUP", "0")  # 本套件手动驱动 rebuild，避免启动线程干扰

from fastapi.testclient import TestClient


def _fresh_client(tmp_path) -> TestClient:
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def _raw(dirpath) -> str:
    p = Path(dirpath) / "llmwiki" / "raw"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def _wiki(dirpath) -> str:
    p = Path(dirpath) / "llmwiki" / "wiki"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def _wait_done(repeat=200):
    from app.knowledge import rebuild
    for _ in range(repeat):
        st = rebuild.get_status()
        if st["status"] in ("done", "failed"):
            return st
        time.sleep(0.05)
    return rebuild.get_status()


_GOOD_ENTRY = {
    "title": "测试编译词条",
    "summary": "这是一段用于验证全量重建从事实源恢复的摘要内容，长度足够覆盖全部校验规则。",
    "type": "concept", "category": "测试", "aliases": ["别名A", "T-Entry"],
    "confidence": "high",
    "sections": [{"heading": "原理", "content": "向量检索捕捉语义，关键词检索捕捉精确命中，两者互补。", "source_anchor": "L1"}],
    "key_points": ["向量与关键词互补", "RRF 融合排名"], "tags": ["test", "rebuild"],
    "links": [{"text": "示例", "url": "https://example.com"}], "source_note": "来源测试",
}


def _fake_llm(entry):
    from app.knowledge import llmwiki_service
    llmwiki_service.llm_adapter.has_llm = lambda: True
    llmwiki_service.llm_adapter.chat = lambda messages, **kw: json.dumps(entry, ensure_ascii=False)


# ---------- db 迁移 ----------

def test_migration_adds_factsource_tables(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.db import database as db
        c.get("/api/health")
        with db.db() as con:
            tabs = {r["name"] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"index_manifest", "index_meta", "rebuild_logs"} <= tabs


# ---------- 事实源扫描与路径安全 ----------

def test_scan_factsource_raw_and_wiki(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.config import settings
        from app.knowledge import okf_io
        c.get("/api/health")
        (Path(_raw(tmp_path)) / "a.md").write_text("# A\n\n正文", encoding="utf-8")
        (Path(_wiki(tmp_path)) / "b.md").write_text(
            "---\nid: abc123\nkind: compiled\ntitle: \"B\"\n---\n# B\n", encoding="utf-8")
        # 隐藏文件 / 非常规扩展名应被跳过
        (Path(_raw(tmp_path)) / ".hidden.md").write_text("x", encoding="utf-8")
        (Path(_raw(tmp_path)) / "bad.exe").write_bytes(b"MZ")
        files = okf_io.scan_factsource()
        rels = sorted(f.rel for f in files)
        assert rels == ["llmwiki/raw/a.md", "llmwiki/wiki/b.md"]
        kinds = {f.rel: f.kind for f in files}
        assert kinds["llmwiki/raw/a.md"] == "raw"
        assert kinds["llmwiki/wiki/b.md"] == "wiki"
        assert all(f.content_hash for f in files)
        # 路径安全：越界拒绝
        with pytest.raises(ValueError):
            okf_io.safe_rel(settings.data_root, settings.data_root.parent)


# ---------- 增量重建：事实源 → 派生索引 ----------

def test_incremental_rebuild_indexes_raw(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import rebuild
        c.get("/api/health")
        p = __import__("pathlib").Path(_raw(tmp_path)) / "note.md"
        p.write_text("# 笔记\n\n一段用于重建验证的中文内容。", encoding="utf-8")
        rebuild.start_rebuild(full=False)
        st = _wait_done()
        assert st["status"] == "done", st
        assert st["processed"] == 1
        from app.db import database as db
        with db.db() as con:
            rows = con.execute("SELECT path,kind,content_hash,doc_id FROM index_manifest").fetchall()
        assert len(rows) == 1 and rows[0]["kind"] == "raw"
        docs = c.get("/api/llmwiki/docs", headers=_auth(c)).json()
        names = [d["name"] for d in docs]
        assert "note.md" in names
        assert (tmp_path / "llmwiki" / "index.md").exists()


def _auth(c):
    t = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return {"Authorization": f"Bearer {t.json()['token']}"}


def test_incremental_rebuild_detects_modify_and_delete(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.db import database as db
        from app.knowledge import rebuild
        c.get("/api/health")
        p = __import__("pathlib").Path(_raw(tmp_path)) / "note.md"
        p.write_text("# 原始\n\n内容一。", encoding="utf-8")
        rebuild.start_rebuild(full=False)
        v1 = _wait_done()["version"]

        # 修改 → 增量命中
        p.write_text("# 原始\n\n内容二，已变更。", encoding="utf-8")
        rebuild.start_rebuild(full=False)
        st = _wait_done()
        assert st["version"] > v1 and st["status"] == "done"
        with db.db() as con:
            mh = con.execute("SELECT content_hash FROM index_manifest WHERE path=?", ("llmwiki/raw/note.md",)).fetchone()
        assert mh and mh["content_hash"]  # 修改后 hash 已更新

        # 删除 → manifest 清理
        p.unlink()
        rebuild.start_rebuild(full=False)
        st = _wait_done()
        assert st["status"] == "done"
        with db.db() as con:
            left = con.execute("SELECT count(*) n FROM index_manifest").fetchone()["n"]
            docs = con.execute("SELECT count(*) n FROM llmwiki_docs").fetchone()["n"]
        assert left == 0 and docs == 0


# ---------- 全量重建兜底（索引损坏可恢复，wiki 免 LLM 重建） ----------

def test_full_rebuild_reconstructs_from_files_without_llm(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.db import database as db
        from app.knowledge import okf_io, rebuild
        h = _auth(c)
        c.get("/api/health")
        _fake_llm(_GOOD_ENTRY)
        r = c.post("/api/llmwiki/ingest",
                   files={"files": ("doc.md", "# 文档\n\n正文内容用于编译。".encode("utf-8"), "text/markdown")},
                   headers=h).json()
        did = r["items"][0]["id"]
        c.post(f"/api/llmwiki/docs/{did}/compile?force=false", headers=h)
        # 模拟索引损坏：清空 chunks / 原文FTS，但事实源文件仍在
        with db.db() as con:
            con.execute("DELETE FROM chunks")
            con.execute("DELETE FROM fts5_wiki_raw")
        before_files = {f.rel for f in okf_io.scan_factsource()}

        rebuild.start_rebuild(full=True)
        st = _wait_done()
        assert st["status"] == "done", st
        assert st["scope"] == "full", st

        with db.db() as con:
            compiled = con.execute(
                "SELECT count(*) n FROM chunks WHERE doc_id=? AND kind='compiled'", (did,)).fetchone()["n"]
            raw_kept = con.execute(
                "SELECT count(*) n FROM chunks WHERE doc_id=? AND kind='raw_cut'"
                " AND json_extract(meta,'$.superseded') IS NOT 1", (did,)).fetchone()["n"]
            fts = con.execute("SELECT count(*) n FROM fts5_wiki_raw WHERE doc_id=?", (did,)).fetchone()["n"]
            mrows = con.execute("SELECT count(*) n FROM index_manifest").fetchone()["n"]
            meta = con.execute("SELECT status,compiled FROM llmwiki_docs WHERE id=?", (did,)).fetchone()
        assert compiled >= 1            # compiled 块由 wiki 词条文件确定性重建（未调 LLM）
        assert raw_kept == 0            # 同源直切让位，防重复
        assert fts >= 1                 # 原文 FTS 兜底恢复
        assert mrows == len(before_files)
        assert meta["status"] == "compiled" and meta["compiled"] == 1


# ---------- 状态机持久化 & frontmatter 安全解析 ----------

def test_index_meta_state_machine_persisted(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.db import database as db
        from app.knowledge import rebuild
        c.get("/api/health")
        (__import__("pathlib").Path(_raw(tmp_path)) / "a.md").write_text("# A", encoding="utf-8")
        rebuild.start_rebuild(full=False)
        _wait_done()
        with db.db() as con:
            m = con.execute("SELECT version,status,scope,scanned,processed,failed_count"
                            " FROM index_meta ORDER BY version DESC LIMIT 1").fetchone()
        assert m["status"] == "done" and m["processed"] >= 1
        assert m["scope"] == "incremental"


def test_wiki_frontmatter_parsed_without_yaml_exec(tmp_path):
    from app.knowledge.rebuild import _parse_wiki
    f = Path(_wiki(tmp_path)) / "x.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    # 恶意 frontmatter 含 JS 字段名，只做纯文本解析，不应执行 / 报错
    f.write_text('---\nid: deadbeef\nkind: compiled\ntitle: "词条"\njs: "()=>x"\n---\n# 词条\n', encoding="utf-8")
    parsed = _parse_wiki(f)
    assert parsed is not None
    did, title, body = parsed
    assert did == "deadbeef" and "词条" in title and body.startswith("# 词条")


# ---------- 自查补充：流式哈希等价 / 畸形词条容错 / 启动自动重建可跑 ----------

def test_file_sha256_equals_content_hash(tmp_path):
    from app.knowledge import okf_io
    data = ("大文件" * 1000).encode("utf-8")
    f = tmp_path / "big.md"
    f.write_bytes(data)
    assert okf_io.file_sha256(f) == okf_io.content_hash(data)


def test_full_rebuild_tolerates_malformed_wiki(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.db import database as db
        from app.knowledge import rebuild
        c.get("/api/health")
        (Path(_raw(tmp_path)) / "ok.md").write_text("# 正常\n\n正文。", encoding="utf-8")
        # 畸形词条：缺 id frontmatter，无法关联，应记录失败而不中断整库重建
        (Path(_wiki(tmp_path)) / "bad.md").write_text("# 无 id 词条\n", encoding="utf-8")
        rebuild.start_rebuild(full=True)
        st = _wait_done()
        assert st["status"] == "done", st
        assert st["failed"] >= 1
        with db.db() as con:
            errs = con.execute("SELECT status FROM rebuild_logs WHERE status='error'").fetchall()
            valid = con.execute(
                "SELECT count(*) n FROM index_manifest WHERE path=?", ("llmwiki/raw/ok.md",)).fetchone()["n"]
        assert len(errs) >= 1 and valid == 1


def test_startup_rebuild_runs_without_crash(tmp_path):
    os.environ["BOKE_REBUILD_ON_STARTUP"] = "1"  # 覆盖套件默认值，验证 lifespan 自动重建
    try:
        with _fresh_client(tmp_path) as c:
            from app.knowledge import rebuild
            c.get("/api/health")
            st = _wait_done()
            assert st["status"] in ("done", "idle")  # 空库增量为 no-op，服务正常启动
    finally:
        os.environ["BOKE_REBUILD_ON_STARTUP"] = "0"