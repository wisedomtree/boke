"""semantic：语义切分。句子切分→embedding→相似度阈值贪心合并；无远程 embedder 时自动回退到 markdown_structural。"""
from __future__ import annotations

import re

from ..protocols import Chunk
from .base import ChunkStrategy
from . import markdown_structural

_SENT_SEP = re.compile(r"(?<=[。！？!?])")

_THRESH_DEFAULT = 0.62


def _sentences(text: str) -> list[str]:
    parts = _SENT_SEP.split(text or "")
    return [p for p in parts if p.strip()]


class Semantic(ChunkStrategy):
    id = "semantic"
    name = "语义切分"
    desc = "句子切分后按向量相似度贪心合并，语义相近的句子聚成一块，代价是需要 embedding。"
    scene = "高质量 RAG、对语义单元要求高且已配置远程 embedding model 的场景。"
    params = [
        {"name": "size", "label": "目标块大小(字符)", "type": "int", "default": 600,
         "min": 100, "max": 2000, "step": 100, "hint": "每块目标字符数（上限）"},
        {"name": "overlap", "label": "重叠(字符)", "type": "int", "default": 80,
         "min": 0, "max": 400, "step": 20, "hint": "相邻块重叠长度"},
        {"name": "semantic_threshold", "label": "相似度阈值", "type": "float", "default": 0.62,
         "min": 0.3, "max": 0.95, "step": 0.01,
         "hint": "相邻句子相似度低于此值的边界处被迫分块"},
    ]

    def __init__(self, size: int, overlap: int, **extra) -> None:
        ChunkStrategy.__init__(self, size, overlap)
        self.threshold = float(extra.get("semantic_threshold") or _THRESH_DEFAULT)

    def chunk(self, text: str) -> list[Chunk]:
        embedder = _current_embedder()
        if not embedder or not _is_remote(embedder):
            # 无远程 embedding → 回退默认结构切分（保持一致输出）
            return markdown_structural.MarkdownStructural(
                size=self.size, overlap=self.overlap).chunk(text)
        return self._semantic_chunk(text, embedder)

    def _semantic_chunk(self, text: str, embedder) -> list[Chunk]:
        sents = _sentences(text)
        if not sents:
            return []
        vecs = embedder.embed_batch([s for s in sents if s]) or []
        if len(vecs) != len(sents):
            return markdown_structural.MarkdownStructural(
                size=self.size, overlap=self.overlap).chunk(text)

        def _cos(a: list[float], b: list[float]) -> float:
            dot = sum(x * y for x, y in zip(a, b))
            na = sum(x * x for x in a) ** 0.5 or 1.0
            nb = sum(y * y for y in b) ** 0.5 or 1.0
            return dot / (na * nb)

        chunks: list[Chunk] = []
        seq = 0
        window = sents[0]
        prev = vecs[0]
        for i in range(1, len(sents)):
            sim = _cos(prev, vecs[i])
            would_len = len(window) + len(sents[i])
            if sim >= self.threshold and would_len <= self.size:
                window += sents[i]
            else:
                chunks.append(Chunk(text=window, seq=seq))
                seq += 1
                window = sents[i]
            prev = vecs[i]
        if window:
            chunks.append(Chunk(text=window, seq=seq))
        return chunks


def _current_embedder():
    try:
        from ..embedder import get_embedder, RemoteEmbedder
        e = get_embedder()
        return e if isinstance(e, RemoteEmbedder) else None
    except Exception:  # noqa: BLE001
        return None


def _is_remote(embedder) -> bool:
    return embedder is not None