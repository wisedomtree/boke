"""P2-5：LLM 客户端缓存、并发闸、上传路由移出事件循环。

验收口径：并发超限返回明确错误而非无限排队；上传期间事件循环不被阻塞。
"""
from __future__ import annotations

import inspect
import os
import sys
import threading

os.environ.setdefault("BOKE_LLM_KEY", "")

import pytest
from fastapi.testclient import TestClient


def _fresh_client(tmp_path):
    os.environ["BOKE_DATA_ROOT"] = str(tmp_path)
    for mod in [m for m in list(sys.modules) if m == "app" or m.startswith("app.")]:
        del sys.modules[mod]
    from app.main import app
    return TestClient(app)


def test_client_is_cached_by_api_key_and_base_url(tmp_path, monkeypatch):
    with _fresh_client(tmp_path):
        import openai
        from app.ai import llm_adapter

        made: list[dict] = []

        class FakeClient:
            def __init__(self, **kw):
                made.append(kw)

        monkeypatch.setattr(openai, "OpenAI", FakeClient)
        monkeypatch.setattr(llm_adapter, "_resolve_llm",
                            lambda: {"api_key": "k", "base_url": "https://a"})
        c1 = llm_adapter._client()
        c2 = llm_adapter._client()
        assert c1 is c2 and len(made) == 1

        monkeypatch.setattr(llm_adapter, "_resolve_llm",
                            lambda: {"api_key": "k", "base_url": "https://b"})
        llm_adapter._client()
        assert len(made) == 2


def test_slot_rejects_when_concurrency_exhausted(tmp_path, monkeypatch):
    with _fresh_client(tmp_path):
        from app.ai import llm_adapter

        class FullSem:
            def acquire(self, timeout=None):
                return False

            def release(self):
                pass

        monkeypatch.setattr(llm_adapter, "_sem", FullSem())
        with pytest.raises(llm_adapter.LLMOverloaded):
            with llm_adapter._slot():
                pass


def test_slot_is_released_on_exception(tmp_path, monkeypatch):
    with _fresh_client(tmp_path):
        from app.ai import llm_adapter

        monkeypatch.setattr(llm_adapter, "_sem", threading.BoundedSemaphore(1))
        monkeypatch.setattr(llm_adapter, "_SEM_WAIT_S", 0.05)
        with pytest.raises(ValueError):
            with llm_adapter._slot():
                raise ValueError("boom")
        # 未释放的话这里会因等不到槽位抛 LLMOverloaded
        with llm_adapter._slot():
            pass


def test_upload_routes_are_sync_functions(tmp_path):
    with _fresh_client(tmp_path):
        from app.routers import music, upload

        assert not inspect.iscoroutinefunction(upload.upload_image)
        assert not inspect.iscoroutinefunction(music.upload_audio)
