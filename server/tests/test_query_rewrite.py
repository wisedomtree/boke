"""查询改写（设置中心 query_rewrite）：开关、回退、缓存与检索接线。

验收口径：
- 默认关闭或无 LLM 时不调用模型，原样返回；
- 改写失败 / 输出无效时静默回退原 query；
- 结果按 query 短 TTL 缓存，重复查询不再调用模型；
- `unified_search` 回显原 query，并用改写词召回（rewrite=False 供评测固定口径）。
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


def test_rewrite_off_by_default(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge import query_rewrite

        called: list = []

        def fake(messages):
            called.append(messages)
            return "不应被调用"

        assert query_rewrite.rewrite("向量检索", llm_call=fake) == "向量检索"
        assert not called
        assert query_rewrite.rewrite("   ") == ""


def test_rewrite_enabled_uses_llm_and_caches(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app import runtime_settings
        from app.knowledge import query_rewrite

        runtime_settings.set("query_rewrite", True)
        calls: list = []

        def fake(messages):
            calls.append(messages)
            return "改写：向量检索 (vector retrieval)"

        monkeypatch.setattr(query_rewrite, "_default_llm", fake)
        monkeypatch.setattr("app.ai.llm_adapter.has_llm", lambda: True)

        first = query_rewrite.rewrite("怎么用向量检索")
        second = query_rewrite.rewrite("怎么用向量检索")
        # 清洗掉「改写：」前缀；同 query 第二次命中缓存，不再调用模型
        assert first == second == "向量检索 (vector retrieval)"
        assert len(calls) == 1
        snap = query_rewrite.snapshot()
        assert snap["calls"] == 1 and snap["rewritten"] == 1 and snap["cache_hits"] >= 1


def test_rewrite_failure_and_invalid_output_fall_back(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app import runtime_settings
        from app.knowledge import query_rewrite

        runtime_settings.set("query_rewrite", True)
        monkeypatch.setattr("app.ai.llm_adapter.has_llm", lambda: True)

        def boom(messages):
            raise RuntimeError("模型不可用")

        assert query_rewrite.rewrite("原问题", llm_call=boom) == "原问题"
        assert query_rewrite.rewrite("原问题", llm_call=lambda m: "   ") == "原问题"
        assert query_rewrite.snapshot()["errors"] == 1


def test_unified_search_rewrites_for_recall_but_echoes_original(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app import runtime_settings
        from app.knowledge import personal_service, query_rewrite, search_service
        from app.models.schemas import DocUpsert

        personal_service.create_doc(DocUpsert(
            kind="article", title="混合召回实践",
            content="混合召回依赖关键词与向量的融合排序。",
            tags=["检索"], category="技术", public=True))
        runtime_settings.set("query_rewrite", True)
        monkeypatch.setattr(query_rewrite, "rewrite",
                            lambda q, enabled=None: q if enabled is False else "混合召回")

        res = search_service.unified_search("这个怎么弄", scope="personal")
        assert res["query"] == "这个怎么弄"
        assert res["rewritten_query"] == "混合召回"
        assert res["hits"], "应按改写后的查询召回"

        # 评测/基线口径：显式关闭改写，回显为空
        res2 = search_service.unified_search("这个怎么弄", scope="personal", rewrite=False)
        assert res2["query"] == "这个怎么弄" and res2["rewritten_query"] == ""
