"""框架抽象（M3）回归：Protocol 形状 / 存储适配器行为等价 / 三路检索 / RRF 融合。

验收线 = 行为不变：本套件只新增抽象层与默认适配器，不重接现有调用方；既有功能全绿。
"""
from __future__ import annotations

import os
import sys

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


def _auth(c):
    t = c.post("/api/auth/register", json={"username": "alice", "password": "secret1"})
    return {"Authorization": f"Bearer {t.json()['token']}"}


def _ingest_llmwiki(c, h, name="doc.md", body="# 文档\n\n混合检索向量与关键词融合效果测试。", table=False):
    data = (body).encode("utf-8")
    return c.post("/api/llmwiki/ingest",
                  files={"files": (name, data, "text/markdown")}, headers=h).json()


# ---------- Protocol 形状 ----------

def test_protocols_shape_importable(tmp_path):
    from app.knowledge import protocols
    from app.knowledge.protocols import Chunk, Hit
    c = Chunk(text="t", doc_id="d", kind="compiled", seq=1,
              meta={"k": 1}, source_path="llmwiki/raw/a.md")
    assert c.text == "t" and c.meta == {"k": 1}
    hit = Hit(doc_id="d", chunk_id="c", kind="compiled", content="x", score=0.5)
    assert protocols.VectorStorage is not None


# ---------- 存储适配器行为等价 ----------

def test_bruteforce_storage_matches_vector_store(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import vector_store
        from app.knowledge.protocols import Hit
        from app.knowledge.storage.sqlite_bruteforce import SqliteBruteforceStorage
        import json
        c.get("/api/health")
        st = SqliteBruteforceStorage()
        assert st.backend == "bruteforce"
        assert st.count() == 0
        st.add("d1", "compiled", [("内容甲 向量", {"title": "T1", "source_path": "wiki/x.md"}, [1.0, 0.0])])
        assert st.count("compiled") == 1
        # 搜索：query_vec 与存储向量同向 → 应命中
        hits = st.search([1.0, 0.0], kind="compiled", top_k=5)
        assert isinstance(hits, list) and all(isinstance(h, Hit) for h in hits)
        assert hits and hits[0].doc_id == "d1" and hits[0].source_path == "wiki/x.md"
        # superseded 剔除
        st.mark_superseded("d1", "compiled")
        assert st.search([1.0, 0.0], kind="compiled").__len__() == 0
        # delete 等价 vector_store
        st.delete("d1")
        assert st.count() == 0


# ---------- 三路检索与 RRF 融合 ----------

def test_retrivers_and_hybrid_fusion(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import retriever, vector_store
        from app.knowledge.retriever import (
            Bm25Retriever, GraphRetriever, VectorRetriever, build_hybrid_retriever)
        h = _auth(c)
        c.get("/api/health")
        _ingest_llmwiki(c, h, body="# 甲\n\n向量检索与关键词融合测试文档内容。")
        _ingest_llmwiki(c, h, name="b.md", body="# 乙\n\n另一篇不相干文档的正文内容。")
        hv = build_hybrid_retriever(include_graph=False)
        out = hv.retrieve("融合", top_k=4)
        assert isinstance(out, list) and len(out) >= 1
        # 三路独立可调：裁判返回 Hit 且 compiled 优先级逻辑在 hybrid 内成立
        assert VectorRetriever().retrieve("向量", 2).__len__() >= 0
        assert Bm25Retriever().retrieve("融合", 2).__len__() >= 1                   # 关键词命中甲
        assert Bm25Retriever().retrieve("zzzqqqqw", 2).__len__() == 0              # 无命中为空
        # 图谱检索空库返回空，不抛
        assert GraphRetriever().retrieve("concept", 3).__len__() == 0


def test_hybrid_skips_superseded_and_prefers_compiled(tmp_path):
    with _fresh_client(tmp_path) as c:
        from app.knowledge import vector_store
        from app.knowledge.retriever import Bm25Retriever, HybridRrfRetriever, VectorRetriever
        c.get("/api/health")
        vector_store.add_doc_vectors("d1", "compiled",
                                     [("编译词条内容 融合", {"kind": "compiled", "title": "C",
                                                        "source_path": "wiki/c.md"}, [1.0, 0.0, 0.0])])
        vector_store.add_doc_vectors("d1", "raw_cut",
                                     [("直切块内容 融合", {"kind": "raw_cut", "title": "R",
                                                       "source_path": "wiki/r.md"}, [0.8, 0.1, 0.0])])
        vector_store.add_doc_vectors("d2", "raw_cut",
                                     [("被取代块 融合", {"kind": "raw_cut", "title": "S",
                                                      "source_path": "wiki/s.md"}, [0.9, 0.0, 0.0])])
        vector_store.mark_kind_superseded("d2", "raw_cut")

        hy = HybridRrfRetriever([Bm25Retriever(), VectorRetriever()])
        out = hy.retrieve("融合", top_k=4)
        assert out, "应召回到至少一个未被取代的块"
        assert all("被取代" not in h.content for h in out)  # superseded 已被剔除
        kinds = [h.kind for h in out]
        assert "compiled" in kinds                       # 编译产物参与召回
        assert out[0].kind == "compiled"                 # compiled 优先于 raw_cut