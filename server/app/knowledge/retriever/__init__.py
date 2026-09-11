"""knowledge.retriever 包入口：装配默认混合检索组合。"""
from __future__ import annotations

from typing import Any

from ..protocols import Retriever  # noqa: F401
from .bm25 import Bm25Retriever  # noqa: F401
from .graph import GraphRetriever  # noqa: F401
from .hybrid import HybridRrfRetriever  # noqa: F401
from .vector import VectorRetriever  # noqa: F401


def build_hybrid_retriever(include_graph: bool = False) -> HybridRrfRetriever:
    """默认装配：向量 + BM25（+ 可选图谱），RRF 融合。"""
    parts: list[Any] = [VectorRetriever(), Bm25Retriever()]
    if include_graph:
        parts.append(GraphRetriever())
    return HybridRrfRetriever(parts)


__all__ = ["Retriever", "Bm25Retriever", "GraphRetriever", "VectorRetriever",
           "HybridRrfRetriever", "build_hybrid_retriever"]