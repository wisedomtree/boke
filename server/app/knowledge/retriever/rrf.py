"""Reciprocal Rank Fusion（RRF）—— 多路检索融合的唯一实现（P0 收敛）。

`HybridRrfRetriever` 与 `search_service` 共用同一算法，避免两处各写一遍。
只依赖排名，天然免疫多路分数量纲差异。
"""
from __future__ import annotations

from typing import Iterable


def rrf(ranked_lists: Iterable[Iterable[tuple[str, float]]], k: int = 60) -> dict[str, float]:
    """多路 [(id, score)] 按排名融合 → {id: 融合分}；k 为 RRF 常数（默认 60）。"""
    scores: dict[str, float] = {}
    for lst in ranked_lists:
        for rank, (cid, _) in enumerate(lst):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
    return scores