"""P2-3：检索热路径（FTS snippet / 批量取块 / 查询向量 LRU）。

验收口径：`unified_search` 契约不变（字段与 hit_via 语义），现有检索测试全绿；
常规关键词命中不再逐条读盘；同 query 的 embedding 只算一次。
"""
from __future__ import annotations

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


def test_personal_search_uses_fts_snippet_without_reading_disk(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge import personal_service, search_service
        from app.models.schemas import DocUpsert

        personal_service.create_doc(DocUpsert(
            kind="article", title="Hybrid Retrieval",
            content="vector retrieval with hybrid recall strategy and ranking",
            tags=["retrieval"], category="技术", public=True))
        personal_service.create_doc(DocUpsert(
            kind="article", title="向量检索实践",
            content="这篇文章讨论向量检索与混合召回的具体做法。",
            tags=["检索"], category="技术", public=True))

        def boom(*a, **k):
            raise AssertionError("命中片段可自给时不应逐条读盘")

        monkeypatch.setattr(personal_service, "get_doc", boom)

        # 英文：FTS5 正常分词 → snippet 直接可用
        res = search_service.unified_search("hybrid", scope="personal")
        hits = res["hits"] if isinstance(res, dict) else res
        assert hits and "hybrid" in hits[0]["snippet"].lower()

        # 中文：unicode61 零命中 → 子串回退也直接产出片段，不读盘
        res2 = search_service.unified_search("混合召回", scope="personal")
        hits2 = res2["hits"] if isinstance(res2, dict) else res2
        assert hits2 and "混合召回" in hits2[0]["snippet"]


def test_query_vector_is_cached_per_query(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge import search_service

        calls = {"n": 0}
        real = search_service.embedder.embed

        def counted(text):
            calls["n"] += 1
            return real(text)

        monkeypatch.setattr(search_service.embedder, "embed", counted)
        search_service.unified_search("缓存查询词", scope="llmwiki")
        search_service.unified_search("缓存查询词", scope="llmwiki")
        assert calls["n"] == 1

        search_service.unified_search("另一个查询词", scope="llmwiki")
        assert calls["n"] == 2


def test_fetch_chunks_batch_reads_in_one_query(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.db.database import db
        from app.knowledge.retriever import _bm25_score

        assert _bm25_score.fetch_chunks([]) == {}
        assert _bm25_score.fetch_chunks(["不存在"]) == {}

        with db() as con:
            con.execute("INSERT INTO chunks (id,doc_id,kind,seq,content,meta) VALUES (?,?,?,?,?,?)",
                        ("c1", "d1", "compiled", 1, "内容一", '{"title":"文档一"}'))
            con.execute("INSERT INTO chunks (id,doc_id,kind,seq,content,meta) VALUES (?,?,?,?,?,?)",
                        ("c2", "d1", "raw_cut", 2, "内容二", "{}"))
        got = _bm25_score.fetch_chunks(["c1", "c2", "缺失"])
        assert set(got) == {"c1", "c2"}
        assert got["c1"].meta["title"] == "文档一" and got["c2"].content == "内容二"
