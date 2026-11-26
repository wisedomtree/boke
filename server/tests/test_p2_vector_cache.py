"""P2-7 阶段 A：进程内向量缓存 + 批量余弦（语义不变，写操作失效）。"""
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


def test_vector_search_order_and_kind_filter(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge import vector_store

        vector_store.add_doc_vectors("d1", "compiled", [
            ("近", {"title": "A"}, [1.0, 0.0]),
            ("远", {"title": "B"}, [0.0, 1.0]),
        ])
        vector_store.add_doc_vectors("d2", "raw_cut", [
            ("近2", {"title": "C"}, [0.9, 0.1]),
        ])

        hits = vector_store.search([1.0, 0.0], top_k=5)
        assert [h.content for h in hits] == ["近", "近2", "远"]
        only_compiled = vector_store.search([1.0, 0.0], kind="compiled")
        assert {h.kind for h in only_compiled} == {"compiled"}
        assert vector_store.search([1.0, 0.0], kind=[]) == []


def test_vector_cache_reused_until_write(tmp_path, monkeypatch):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge import vector_store

        vector_store.add_doc_vectors("d1", "compiled", [
            ("一", {}, [1.0, 0.0]), ("二", {}, [0.0, 1.0])])

        calls = {"n": 0}
        real = vector_store._unpack

        def counted(blob):
            calls["n"] += 1
            return real(blob)

        monkeypatch.setattr(vector_store, "_unpack", counted)
        vector_store.search([1.0, 0.0])
        first = calls["n"]
        assert first == 2

        # 第二次检索应命中进程内缓存，不再反序列化
        vector_store.search([1.0, 0.0])
        assert calls["n"] == first

        # 写操作 bump 代数 → 下次检索重新加载
        vector_store.add_doc_vectors("d2", "compiled", [("三", {}, [1.0, 0.0])])
        vector_store.search([1.0, 0.0])
        assert calls["n"] == first + 3


def test_vector_cache_invalidated_on_delete_and_supersede(tmp_path):
    with _fresh_client(tmp_path) as c:
        c.get("/api/health")
        from app.knowledge import vector_store

        vector_store.add_doc_vectors("d1", "raw_cut", [("块", {"title": "X"}, [1.0, 0.0])])
        assert len(vector_store.search([1.0, 0.0])) == 1

        vector_store.mark_kind_superseded("d1", "raw_cut")
        assert vector_store.search([1.0, 0.0]) == []

        vector_store.delete_kind_vectors("d1", "raw_cut")
        assert vector_store.search([1.0, 0.0]) == []
