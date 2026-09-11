"""默认实现：向量检索（全量余弦）。只依赖 Protocol 与常量，不反向依赖服务层。"""
from __future__ import annotations

from typing import Any

from .. import embedder as embedder_module
from ..constants import KIND_COMPILED, KIND_RAW_CUT
from ..protocols import Hit
from ..storage.base import get_vector_storage


class VectorRetriever:
    """向量召回：query → embedding → VectorStorage.search（compiled/raw_cut 双类）。"""

    def __init__(self, storage: Any | None = None, embedder: Any | None = None):
        self._storage = storage or get_vector_storage()
        # embedder 传对象用其 .embed，不传则用模块默认（均为 callable: text -> vec）
        if embedder is None:
            self._embed = embedder_module.embed
        elif hasattr(embedder, "embed"):
            self._embed = embedder.embed
        else:
            self._embed = embedder

    def retrieve(self, query: str, top_k: int = 5) -> list[Hit]:
        qvec = self._embed(query or "")
        return self._storage.search(
            qvec, kind=[KIND_COMPILED, KIND_RAW_CUT], top_k=top_k)