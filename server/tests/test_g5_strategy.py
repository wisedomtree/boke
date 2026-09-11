"""设置中心重设计 G5：切分策略框架 + Schema 高级编辑。

验收：
- 4 策略注册表 + build_chunker 工厂；markdown_structural 输出与历史 chunk_document 一致（回归锁定）。
- /api/settings/strategies、/api/settings/retrieve、/api/settings/compile、/api/llmwiki/schema 读写与鉴权。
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


def _auth(c):
    t = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return {"Authorization": f"Bearer {t.json()['token']}"}


_SAMPLE = ("# 章节一\n\n这是一段用于切分的正文，内容足够长以覆盖多个分块行为。\n\n"
           "## 小节\n\n段落二，继续补充语义信息保持长度。\n\n"
           "```python\ncode = 'block'\n```") * 5


def test_registry_and_default_parity(tmp_path):
    from app.knowledge.chunkers import REGISTRY, build_chunker, strategy_manifest
    from app.knowledge.chunker import chunk_document
    assert set(REGISTRY) == {"markdown_structural", "fixed_window", "recursive", "semantic"}
    assert len(strategy_manifest()) == 4
    # 默认策略与历史 chunk_document 逐块（text）一致（回归锁定）
    new = build_chunker("markdown_structural", size=600, overlap=80)
    a = chunk_document(_SAMPLE, 600, 80)
    b = new.chunk(_SAMPLE)
    # chunk_document 默认读取 runtime settings，显式传同参则与策略一致
    assert [c.text for c in build_chunker("markdown_structural", 600, 80).chunk(_SAMPLE)] \
        == [c.text for c in chunk_document(_SAMPLE, 600, 80)]
    assert all(hasattr(c, "seq") and hasattr(c, "meta") for c in b)


def test_strategies_endpoint_and_retrieve(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        h = _auth(c)
        # 匿名不可读策略
        assert c.get("/api/settings/strategies").status_code in (401, 403)
        g = c.get("/api/settings/strategies", headers=h)
        assert g.status_code == 200
        strat = g.json()
        assert len(strat["strategies"]) == 4 and strat["current"] == "markdown_structural"
        # retrieve 读写：切换策略并带参数
        g = c.get("/api/settings/retrieve", headers=h)
        assert g.json()["chunker_strategy"] == "markdown_structural"
        p = c.put("/api/settings/retrieve", headers=h, json={
            "retrieval_mode": "balanced",
            "top_k": 5, "min_score": 0, "rrf_k": 60, "query_rewrite": False,
            "chunker_strategy": "recursive",
            "chunker_params": {"recursive_min_chunk_size": 120},
            "chunk_size": 600, "chunk_overlap": 80,
            "embedding_model": "text-embedding-v1", "embed_batch_size": 32,
        })
        assert p.status_code == 200 and p.json()["chunker_strategy"] == "recursive"
        assert p.json()["chunker_params"]["recursive_min_chunk_size"] == 120
        # 非法策略拒绝
        assert c.put("/api/settings/retrieve", headers=h,
                     json={"chunker_strategy": "nope"}).status_code == 400


def test_compile_and_schema(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        # schema 需登录
        assert c.get("/api/llmwiki/schema").status_code in (401, 403)
        from app.knowledge.llmwiki_service import schema_manifest
        m = schema_manifest()
        assert m["fields"] and m["example"] and m["frontmatter_rules"]
        field_names = {f["name"] for f in m["fields"]}
        assert {"title", "summary", "tags", "key_points", "sections"}.issubset(field_names)

        h = _auth(c)
        g = c.get("/api/llmwiki/schema", headers=h)
        assert g.status_code == 200
        # compile 读写
        g = c.get("/api/settings/compile", headers=h)
        assert g.json()["compile_advanced"]["summary_len"] == 160
        p = c.put("/api/settings/compile", headers=h, json={"compile_advanced": {
            "summary_len": 200, "tags_min": 2, "tags_max": 6,
            "key_points_min": 3, "key_points_max": 8, "aliases_max": 5, "sections_max": 6,
        }})
        assert p.status_code == 200 and p.json()["compile_advanced"]["summary_len"] == 200
        assert p.json()["compile_advanced"]["tags_max"] == 6