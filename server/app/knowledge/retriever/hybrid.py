"""混合检索组合器：RRF 融合多路 Retriever（ADR 保留 Reranker 插槽，默认关）。"""
from __future__ import annotations

from typing import Any

from ..constants import KIND_COMPILED
from ..protocols import Hit
from .rrf import rrf as _rrf_merge


class HybridRrfRetriever:
    """把多个 Retriever 的排名用 Reciprocal Rank Fusion 融合，输出去 superseded + compiled 优先的 Hit。"""

    def __init__(self, retrievers: list[Any], k: int = 60):
        self._retrievers = retrievers
        self._k = k

    def retrieve(self, query: str, top_k: int = 5) -> list[Hit]:
        ranked: list[list[Hit]] = [r.retrieve(query, top_k) for r in self._retrievers]

        # RRF：只依赖每路排名（共享 rrf 实现）；同时记录每 chunk 的最高分 Hit 供输出
        fused = _rrf_merge([[(h.chunk_id, h.score) for h in lst] for lst in ranked], self._k)
        best: dict[str, Hit] = {}
        for lst in ranked:
            for h in lst:
                cur = best.get(h.chunk_id)
                if cur is None or h.score > cur.score:
                    best[h.chunk_id] = h

        merged: list[Hit] = []
        for cid, score in sorted(fused.items(), key=lambda kv: kv[1], reverse=True):
            h = best[cid]
            if h.meta.get("superseded"):
                continue  # 被编译产物取代的直切块不参与召回
            h.score = score
            merged.append(h)
        # compiled 优先于 raw_cut（同分时避免直切块抢占编译产物）
        merged.sort(key=lambda h: (0 if h.kind == KIND_COMPILED else 1, -h.score))
        return merged[:top_k]