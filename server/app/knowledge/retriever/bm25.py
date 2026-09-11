"""默认实现：BM25/关键词检索（LLMwiki chunk 计数打分，唯一实现见 `_bm25_score`）。"""
from __future__ import annotations

from ..constants import KIND_RAW_CUT
from ..protocols import Hit
from ._bm25_score import bm25_llmwiki, bm25_tokenize, fetch_chunk


class Bm25Retriever:
    """关键词召回：对 LLMwiki compiled/raw_cut chunk 做 token 计数打分。

    复用 `_bm25_score.bm25_llmwiki`（同源评分与 superseded 剔除），与 `search_service` 共用实现。
    """

    def retrieve(self, query: str, top_k: int = 5) -> list[Hit]:
        tokens = bm25_tokenize(query)
        if not tokens:
            return []
        hits: list[Hit] = []
        for doc_id, chunk_id, score in bm25_llmwiki(tokens, top_k):
            node = fetch_chunk(chunk_id)
            if node is None:
                continue
            meta = node.meta
            hits.append(Hit(doc_id=doc_id, chunk_id=chunk_id,
                            kind=meta.get("kind", KIND_RAW_CUT), content=node.content,
                            meta=meta, score=score,
                            source_path=meta.get("source_path", "")))
        return hits