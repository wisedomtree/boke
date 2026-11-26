"""P2-1 / P2-2：性能基线命令、慢请求日志、列表 SQL 下推与聚合缓存。

验收口径（stage-20261123-p2-plan.md §1.1）：
- bench 命令可一键跑热路径并输出中位数/P95；
- ≥ 阈值请求产生 slow_request 日志（只含方法/路径/状态/耗时）；
- 列表过滤/分页在 SQL 完成，`EXPLAIN QUERY PLAN` 命中公开列表索引；
- 重建空窗（documents 空但磁盘有 md）回退扫盘，不返回 0 篇。
"""
from __future__ import annotations

import logging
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


def _mk(title: str, *, public=True, category="技术", tags=None,
        content_type="article", body="正文内容"):
    from app.knowledge.personal_service import create_doc
    from app.models.schemas import DocUpsert
    return create_doc(DocUpsert(kind="article", title=title, content=body,
                                content_type=content_type, tags=tags or [],
                                category=category, public=public))


def test_list_docs_page_paginates_and_filters(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge.personal_service import list_docs_page

        for i in range(5):
            _mk(f"公开文章 {i}", category="技术" if i % 2 == 0 else "生活",
                tags=["RAG"] if i < 2 else ["其他"],
                content_type="article" if i < 4 else "video")
        _mk("私有草稿", public=False, category="技术")

        items, total = list_docs_page(public_only=True, page=1, page_size=2)
        assert total == 5 and len(items) == 2
        items3, _ = list_docs_page(public_only=True, page=3, page_size=2)
        assert len(items3) == 1

        cat_items, cat_total = list_docs_page(public_only=True, category="生活")
        assert cat_total == 2 and all(i["category"] == "生活" for i in cat_items)

        tag_items, tag_total = list_docs_page(public_only=True, tag="RAG")
        assert tag_total == 2 and all("RAG" in i["tags"] for i in tag_items)

        type_items, type_total = list_docs_page(public_only=True, content_type="video")
        assert type_total == 1 and type_items[0]["content_type"] == "video"

        # 私有文档不进入公开列表
        all_items, all_total = list_docs_page(public_only=True, page_size=100)
        assert all_total == 5 and all(i["public"] for i in all_items)

        # 摘要与字数由当页读盘补齐
        assert items[0]["excerpt"] and items[0]["words"] > 0


def test_list_docs_page_keyword_uses_fts_and_matches_blog_api(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge.personal_service import list_docs_page

        _mk("RAG 混合检索实践", body="向量与关键词融合")
        _mk("无关主题", body="音乐与旅行")

        items, total = list_docs_page(public_only=True, q="RAG")
        assert total == 1 and "RAG" in items[0]["title"]

        # 中文正文关键词：unicode61 不分词 → 零命中时回退子串匹配（不回归）
        zh_items, zh_total = list_docs_page(public_only=True, q="旅行")
        assert zh_total == 1 and "旅行" in zh_items[0]["excerpt"]

        r = c.get("/api/blog/posts", params={"q": "RAG", "page": 1, "page_size": 6})
        assert r.status_code == 200
        body = r.json()
        assert body["total"] == 1 and "RAG" in body["items"][0]["title"]

        r2 = c.get("/api/blog/posts", params={"q": "旅行"})
        assert r2.status_code == 200 and r2.json()["total"] == 1


def test_public_list_query_plan_hits_index(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.db.database import db

        with db() as con:
            rows = con.execute(
                "EXPLAIN QUERY PLAN SELECT id FROM documents WHERE public = 1"
                " ORDER BY updated_at DESC LIMIT 6").fetchall()
        detail = " ".join(str(r["detail"]) for r in rows)
        assert "idx_documents_public_updated" in detail, detail


def test_rebuild_window_falls_back_to_disk_scan(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.db.database import db
        from app.knowledge.personal_service import list_docs_page

        _mk("重建窗口文章一")
        _mk("重建窗口文章二")
        # 模拟 rebuild_index 的「先删后写」空窗：表清空，但 Markdown 仍在
        with db() as con:
            con.execute("DELETE FROM documents")
            con.execute("DELETE FROM fts5_docs")

        items, total = list_docs_page(public_only=True, page=1, page_size=10)
        assert total == 2 and len(items) == 2

        r = c.get("/api/blog/posts")
        assert r.status_code == 200
        assert r.json()["total"] == 2


def test_public_meta_is_cached_and_invalidated_on_write(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        _mk("缓存文章一", tags=["缓存"])
        from app.knowledge import personal_service as ps

        calls = {"n": 0}
        real = ps.list_docs

        def counted(*a, **k):
            calls["n"] += 1
            return real(*a, **k)

        monkeypatch.setattr(ps, "list_docs", counted)
        first = c.get("/api/blog/meta").json()
        second = c.get("/api/blog/meta").json()
        # 60s 窗口内只扫一趟盘，两次响应一致
        assert calls["n"] == 1
        assert first["total"] == second["total"] == 1

        # 写路径显式失效后才重新聚合
        ps.invalidate_public_stats()
        third = c.get("/api/blog/meta").json()
        assert calls["n"] == 2 and third["total"] == 1


def test_slow_request_middleware_logs_without_query_string(tmp_path, monkeypatch):
    # settings 是 frozen dataclass，这里用环境变量在模块重建时注入阈值
    os.environ["BOKE_SLOW_REQUEST_MS"] = "0"
    calls: list[tuple[str, dict]] = []
    try:
        with _fresh_client(tmp_path) as c:
            c.get("/api/health")
            from app import main as main_mod

            # 项目 logger 关闭了向上传播，caplog 抓不到；直接监视 warning 调用
            monkeypatch.setattr(main_mod.logger, "warning",
                                lambda msg, **kw: calls.append((msg, kw)))
            c.get("/api/blog/posts", params={"q": "隐私词"})
    finally:
        os.environ.pop("BOKE_SLOW_REQUEST_MS", None)

    hits = [kw["extra"]["extra"] for msg, kw in calls if msg == "slow_request"]
    assert hits
    assert hits[-1]["method"] == "GET" and hits[-1]["path"] == "/api/blog/posts"
    assert "隐私词" not in str(hits[-1])


def test_bench_cli_outputs_table(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from typer.testing import CliRunner
        from app.cli.main import app as cli

        r = CliRunner().invoke(cli, ["bench", "--repeat", "1"])
        assert r.exit_code == 0, r.output
        assert "median" in r.output and "search(unified)" in r.output
