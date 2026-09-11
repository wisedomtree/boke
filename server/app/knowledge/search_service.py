"""统一检索：混合检索（BM25/FTS + 向量），跨个人层 + LLMwiki，标注来源与所在层。

精选模型（v0.3）：LLMwiki 双类召回 —— compiled（编译产物块）优先，raw_cut（直切块，
含待编译 md 直切 / 表格结构化直切 / 编译失败降级）兜底；同源 superseded 块被向量层剔除，
RRF 融合关键词与向量两路（共享 `retriever.rrf` 实现），防重复召回。
查询流程：标题/目录/标签轻量预筛 → BM25 → 向量。
"""
from __future__ import annotations

import re

from .. import runtime_settings
from ..db import database as db
from ..models.schemas import SearchHit, SourceRef
from . import embedder, personal_service, vector_store
from .constants import KIND_COMPILED, KIND_RAW_CUT
from .retriever import _bm25_score
from .retriever.rrf import rrf as _rrf


def _fts_query(tokens: list[str]) -> str:
    """把用户 token 安全地拼接为 FTS5 MATCH 表达式：
    每个 token 用双引号包裹并转义内部引号，避免用户输入的操作符（AND/OR/引号/括号）注入语义。"""
    return " ".join('"' + t.replace('"', '""') + '"' for t in tokens if t)


def _bm25_personal(q_tokens: list[str]) -> list[tuple[str, float]]:
    """对个人层做 FTS5/关键词评分，返回 [(id, score)]。"""
    scores: dict[str, float] = {}
    with db.db() as con:
        # FTS5 标题+正文打分（token 已安全包裹）
        match_expr = _fts_query(q_tokens)
        if match_expr:
            rows = con.execute(
                "SELECT doc_id, bm25(fts5_docs) AS s FROM fts5_docs "
                "WHERE fts5_docs MATCH ?", (match_expr,),
            ).fetchall()
            for r in rows:
                # bm25 结果越小越好，转成递减分数
                scores[r["doc_id"]] = 1.0 / (1.0 + max(r["s"], 0.0))
        # 标题/标签精确命中加权
        for token in q_tokens:
            rows = con.execute(
                "SELECT id,title,tags FROM documents WHERE title LIKE ? OR tags LIKE ?",
                (f"%{token}%", f"%{token}%"),
            ).fetchall()
            for r in rows:
                weights = 2.0 if token in r["title"] else 1.0
                scores[r["id"]] = scores.get(r["id"], 0.0) + weights
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def _fts_llmwiki_raw(q_tokens: list[str], top_k: int) -> list[tuple[str, str, str, float]]:
    """原文 FTS 兜底（G5）：编译摘要未覆盖的细节 → fts5_wiki_raw 全文召回原文片段。

    返回 [(doc_id, title, snippet, score)]。中文分词下 unicode61 MATCH 不可靠，
    个人库数据量小，用 LIKE 计数打分（与 _bm25_llmwiki 同策略，覆盖范围是全原文）。
    """
    tokens = [t for t in q_tokens if t]
    if not tokens:
        return []
    or_like = " OR ".join(["body LIKE ? OR title LIKE ?"] * len(tokens))
    params: list[str] = []
    for t in tokens:
        params += [f"%{t}%", f"%{t}%"]
    with db.db() as con:
        rows = con.execute(f"SELECT doc_id, title, body FROM fts5_wiki_raw WHERE ({or_like})", params).fetchall()
    scored: list[tuple[str, str, str, float]] = []
    for r in rows:
        low = r["body"].lower()
        s = sum(low.count(t) for t in tokens)
        if s:
            scored.append((r["doc_id"], r["title"] or r["doc_id"], _snippet(r["body"], tokens[0], 120), float(s)))
    scored.sort(key=lambda x: x[3], reverse=True)
    return scored[:top_k]


def _wiki_source_path(doc_id: str) -> str:
    with db.db() as con:
        r = con.execute("SELECT source_path FROM llmwiki_docs WHERE id=?", (doc_id,)).fetchone()
        return (r["source_path"] if r else "") or ""


def unified_search(query: str, scope: str = "unified", top_k: int | None = None,
                   mode: str | None = None) -> dict:
    q = (query or "").strip()
    mode = mode or runtime_settings.get("retrieval_mode")
    k = top_k or runtime_settings.get("top_k")
    min_score = float(runtime_settings.get("min_score") or 0)  # 相似度阈值：0=不过滤
    if mode == "fast":
        k = min(k, 3)
    elif mode == "quality":
        k = max(k, 8)

    import re
    tokens = [t.lower() for t in re.findall(r"[\u4e00-\u9fa5]|[a-z0-9_]+", q.lower())
              if t.strip()]
    hits: list[SearchHit] = []

    # 个人层：走 FTS5(_bm25_personal) 快路径，命中后按 id 补载正文作来源片段
    if scope in ("unified", "personal"):
        if not tokens:
            recent = personal_service.list_docs()[:k]
            for doc in recent:
                hits.append(SearchHit(
                    doc_id=doc.id, title=doc.title, kind=doc.kind,
                    snippet=doc.to_list_item()["excerpt"],
                    tags=doc.tags, category=doc.category, public=doc.public,
                    score=0.0, source=SourceRef(**{**doc.source_ref(), "score": 0.0})))
        else:
            for doc_id, s in _bm25_personal(tokens)[:k]:
                doc = personal_service.get_doc(doc_id, include_body=True)
                if not doc:
                    continue
                body = doc.body or ""
                snippet = _snippet(body, q, 120) if body else doc.to_list_item()["excerpt"]
                hits.append(SearchHit(
                    doc_id=doc.id, title=doc.title, kind=doc.kind, snippet=snippet,
                    tags=doc.tags, category=doc.category, public=doc.public,
                    score=s, source=SourceRef(**{**doc.source_ref(), "score": s})))

    # LLMwiki（双类召回 + RRF 融合：compiled 优先，raw_cut 兜底；superseded 已被向量层剔除）
    if scope in ("unified", "llmwiki"):
        qvec = embedder.embed(q or "")
        vhits = vector_store.search(qvec, kind=[KIND_COMPILED, KIND_RAW_CUT], top_k=k)
        bm = _bm25_score.bm25_llmwiki(tokens, k) if tokens else []
        merged = _rrf([
            [(cid, s) for _, cid, s in bm],
            [(h.chunk_id, h.score) for h in vhits],
        ])
        seen: set[str] = set()
        cand: list[tuple[str, object, float]] = []  # (chunk_id, chunk, rrf_score)
        for cid, s in sorted(merged.items(), key=lambda kv: kv[1], reverse=True):
            if cid in seen:
                continue
            seen.add(cid)
            if min_score and s < min_score:
                continue
            m = _bm25_score.fetch_chunk(cid)
            if not m:
                continue
            cand.append((cid, m, s))
        # compiled 块优先于 raw_cut（同分时），避免直切块抢占编译产物
        cand.sort(key=lambda x: (0 if x[1].meta.get("kind") == KIND_COMPILED else 1, -x[2]))
        for cid, m, s in cand[:k]:
            kind = m.meta.get("kind") or KIND_RAW_CUT
            src = SourceRef(source_type="llmwiki", source_id=m.doc_id,
                            source_path=m.meta.get("source_path", ""),
                            source_content=m.content,
                            source_chunk_id=cid, kind=kind, score=s)
            hits.append(SearchHit(
                doc_id=m.doc_id, title=m.meta.get("title", m.doc_id), kind="llmwiki",
                snippet=_snippet(m.content, q, 120), score=s, source=src))
        # G5 原文 FTS 兜底：主召回不足 k 时，全文召回原文片段（编译摘要未覆盖的细节）
        llmwiki_n = sum(1 for h in hits if h.kind == "llmwiki")
        if llmwiki_n < k and tokens:
            for doc_id, title, snip, s in _fts_llmwiki_raw(tokens, k - llmwiki_n):
                hits.append(SearchHit(
                    doc_id=doc_id, title=title, kind="llmwiki_raw",
                    snippet=snip or title, score=s,
                    source=SourceRef(source_type="llmwiki", source_id=doc_id,
                                     source_path=_wiki_source_path(doc_id),
                                     source_content=snip or "", kind="llmwiki_raw", score=s)))

    # 去重个人层标题
    dedup = {}
    for h in hits:
        key = (h.kind, h.doc_id)
        if key in dedup:
            if h.score > dedup[key].score:
                dedup[key] = h
        else:
            dedup[key] = h
    final = sorted(dedup.values(), key=lambda h: h.score, reverse=True)[:k]
    return {"query": q, "hits": [h.model_dump(mode="json") for h in final], "mode": mode}


def _snippet(text: str, q: str, n: int) -> str:
    import re
    text = re.sub(r"\s+", " ", text or "").strip()
    idx = -1
    if q:
        idx = text.lower().find(q.lower())
    if idx > 0:
        start = max(0, idx - 40)
        snippet = ("…" if start else "") + text[start:start + n]
        return snippet
    return text[:n] if len(text) > n else text