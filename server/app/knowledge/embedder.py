"""Embedding 提供方：DeepSeek/OpenAI 兼容（可选）+ 内置确定性哈希向量回退。

MVP 要求离线可跑：未配置 BOKE_LLM_KEY 时，用带权词袋哈希生成确定性向量，
保证 RAG 管线可整链路运行且零网络/零费用；配置 key 后可切换到真实 embedding。
"""
from __future__ import annotations

import hashlib
import math
import re

from ..config import settings
from .. import runtime_settings
from ..resilience import CircuitBreaker, CircuitOpenError, with_retry

_WORD = re.compile(r"[\u4e00-\u9fa5]|[A-Za-z0-9_]+")

_embed_breaker = CircuitBreaker(fail_threshold=3, cooldown=30.0, name="embedding")
_EMBED_TIMEOUT = 30.0


class BaseEmbedder:
    def dim(self) -> int:
        raise NotImplementedError

    def embed(self, text: str) -> list[float]:
        raise NotImplementedError

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]


class HashEmbedder(BaseEmbedder):
    """确定性、无依赖的哈希向量（8 桶）双精度感知；足够区分语义相近片段。"""

    def __init__(self, dim: int | None = None):
        self._dim = settings.vector_dim if dim is None else dim

    def dim(self) -> int:
        return self._dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        tokens = _WORD.findall((text or "").lower())
        for tok in tokens:
            h = int(hashlib.md5(tok.encode("utf-8")).hexdigest()[:8], 16)
            bucket = h % self._dim
            sign = 1.0 if (h >> 16) & 1 else -1.0
            vec[bucket] += sign
        # L2 归一化
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


class RemoteEmbedder(BaseEmbedder):
    """OpenAI 兼容 embedding；未初始化时按需懒加载。"""

    def __init__(self):
        self._remote = None

    def dim(self) -> int:
        return settings.vector_dim

    def _client(self):
        if self._remote is None:
            from openai import OpenAI  # 延迟导入
            c = runtime_settings.llm_config()
            self._remote = OpenAI(api_key=c["api_key"], base_url=c["base_url"],
                                  timeout=_EMBED_TIMEOUT, max_retries=1)
        return self._remote

    def _embed_once(self, text: str) -> list[float]:
        resp = self._client().embeddings.create(
            model=str(runtime_settings.get("embedding_model")), input=text[:8000])
        return resp.data[0].embedding

    def embed(self, text: str) -> list[float]:
        if not _embed_breaker.acquire():
            raise CircuitOpenError("向量服务熔断中，请稍后再试")
        try:
            return with_retry(
                lambda: self._embed_once(text),
                attempts=3, breaker=None,  # 熔断已在本层守卫，避免双重计数
                expect=(ConnectionError, TimeoutError, OSError),
            )
        except (ConnectionError, TimeoutError, OSError) as e:
            _embed_breaker.record_failure()
            raise
        else:
            _embed_breaker.record_success()


def get_embedder() -> BaseEmbedder:
    if runtime_settings.llm_config()["api_key"]:
        try:
            return RemoteEmbedder()
        except Exception:  # noqa: BLE001 远程不可用则回退
            pass
    return HashEmbedder()


# 全局复用单例（多调共享，避免重复建客户端）
_embedder: BaseEmbedder | None = None


def embed(text: str) -> list[float]:
    global _embedder
    if _embedder is None:
        _embedder = get_embedder()
    return _embedder.embed(text)


def embed_batch(texts: list[str]) -> list[list[float]]:
    global _embedder
    if _embedder is None:
        _embedder = get_embedder()
    return _embedder.embed_batch(texts)