"""P0 数据真实性基线：/api/blog/stats 的口径必须与 /api/blog/meta、word_count 一致。

运行：server\\.venv\\Scripts\\python -m pytest tests/test_p0_blog_stats.py -q
隔离方式同 test_batch_b_interactions.py：独立 BOKE_DATA_ROOT + 重载 app。
注意：必须 `with` 进入 TestClient，才会触发 lifespan 建表。
"""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from datetime import date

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


@contextmanager
def _seeded(tmp_path):
    """进入 app 上下文，注册作者 + 两篇公开文章 + 一篇草稿。"""
    with _fresh_client(tmp_path) as c:
        author = _reg(c, "boss")
        from app.knowledge import personal_service
        from app.models.schemas import DocUpsert
        docs = [
            personal_service.create_doc(DocUpsert(
                kind="article", title="长文", category="技术", tags=["RAG", "LLM"],
                content="# 标题\n\nHello world 你好世界", public=True)),
            personal_service.create_doc(DocUpsert(
                kind="article", title="未分类短文", content="短文", public=True)),
            personal_service.create_doc(DocUpsert(
                kind="article", title="草稿", category="技术", tags=["RAG"],
                content="草稿正文不应计入", public=False)),
        ]
        yield c, author, docs


def test_stats_match_meta_and_word_count(tmp_path):
    with _seeded(tmp_path) as (c, author, docs):
        stats = c.get("/api/blog/stats").json()
        meta = c.get("/api/blog/meta").json()
        from app.knowledge import markdown_util

        # 文章数：与 /meta 完全同源
        assert stats["total_posts"] == meta["total"] == 2
        # 字数：只认后端 word_count，且只统计公开文章
        expect_words = sum(markdown_util.word_count(d.body) for d in docs if d.public)
        assert stats["total_words"] == expect_words
        assert stats["avg_words"] == round(expect_words / 2)
        # 三维度分组之和必须回到总数（每篇恰好一个分类/形态）
        assert sum(r["posts"] for r in stats["monthly"]) == stats["total_posts"]
        assert sum(r["posts"] for r in stats["types"]) == stats["total_posts"]
        assert sum(r["posts"] for r in stats["categories"]) == stats["total_posts"]
        cats = {r["k"]: r for r in stats["categories"]}
        assert cats["技术"]["words"] == markdown_util.word_count(docs[0].body)
        assert cats["未分类"]["posts"] == 1
        # 标签全量返回（/meta 会截断到 24），草稿标签不出现
        assert {r["k"] for r in stats["tags"]} == {"RAG", "LLM"}
        # 建站天数按最早的公开文章创建日
        assert stats["first_published_at"].startswith(date.today().isoformat())
        assert stats["site_days"] == 0


def test_created_at_persisted_not_read_time(tmp_path):
    """frontmatter 必须带 created_at：否则重建索引会把「读取时刻」当成创建时间。"""
    with _seeded(tmp_path) as (c, author, docs):
        from app.knowledge import personal_service

        path = docs[0].abs_path
        text = path.read_text(encoding="utf-8")
        assert "created_at:" in text and "updated_at:" in text
        # 人为改成历史时间，读回必须保持历史值（而不是被 now() 覆盖）
        path.write_text(
            text.replace(docs[0].created_at, "2025-01-02T03:04:05"), encoding="utf-8")
        personal_service.invalidate_public_stats()
        reloaded = {d.id: d for d in personal_service.list_docs(public_only=True)}
        assert reloaded[docs[0].id].created_at == "2025-01-02T03:04:05"
        stats = c.get("/api/blog/stats").json()
        assert stats["first_published_at"] == "2025-01-02T03:04:05"
        assert stats["site_days"] > 300


def test_blog_posts_excerpt_and_body_search(tmp_path):
    """列表摘要与正文搜索依赖 include_body；此前正文被丢弃，excerpt 恒为空。"""
    with _seeded(tmp_path) as (c, author, docs):
        items = c.get("/api/blog/posts").json()["items"]
        assert items and all(i["excerpt"] for i in items)
        hit = c.get("/api/blog/posts", params={"q": "Hello"}).json()
        assert hit["total"] == 1


def test_overview_and_public_site_days(tmp_path):
    with _seeded(tmp_path) as (c, author, docs):
        ov = c.get("/api/stats/overview", headers=_headers(author["token"])).json()
        assert ov["uptime_seconds"] >= 0 and ov["started_at"]
        assert ov["site_days"] == 0
        assert ov["first_published_at"].startswith(date.today().isoformat())

        pub = c.get("/api/stats/public").json()
        assert pub["site_days"] == 0
        # 访客概览仍然只有总量，不泄露来源/设备/热门
        assert "sources" not in pub and "devices" not in pub
