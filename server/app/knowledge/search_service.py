"""统一检索：混合检索（BM25/FTS + 向量），跨个人层 + LLMwiki，标注来源与所在层。

精选模型（v0.3）：LLMwiki 双类召回 —— compiled（编译产物块）优先，raw_cut（直切块，
含待编译 md 直切 / 表格结构化直切 / 编译失败降级）兜底；同源 superseded 块被向量层剔除，
RRF 融合关键词与向量两路（共享 `retriever.rrf` 实现），防重复召回。
查询流程：标题/目录/标签轻量预筛 → BM25 → 向量。

P4 扩展（blueprint §6.2）：
- `scope` 支持 `domain:<id>` / `tag:<name>` 过滤（域含 primary + secondary(置信≥τ)，auto 低置信不参与）；
- `balanced/quality` 档对命中条目做 1-hop 图谱扩散（`links`），`fast` 档跳过（保延迟）；
- 结果标注 `domain` / `tags` / `hit_via`（keyword|vector|graph）。
"""
from __future__ import annotations

import json
import re
import time
from collections import OrderedDict

from .. import runtime_settings
from ..config import settings
from ..db import database as db
from ..models.schemas import SearchHit, SourceRef
from . import embedder, personal_service, vector_store
from .constants import KIND_COMPILED, KIND_RAW_CUT
from .retriever import _bm25_score
from .retriever.graph import neighbor_doc_ids
from .retriever.rrf import rrf as _rrf

# P2-3 查询向量 LRU：同一 query 在 10 分钟内复用，避免每轮重复调用 embedding。
# key 含 embedding 模型与维度：换模型/换维度自然换 key；不引入第三方缓存库。
_QVEC_MAX = 256
_QVEC_TTL = 600.0
_qvec_cache: "OrderedDict[tuple[str, int, str], tuple[float, list[float]]]" = OrderedDict()


def _parse_scope(scope: str) -> tuple[str, str | None, str]:
    """解析扩展 scope → (检索层, 过滤类型, 过滤值)。

    `domain:<id>` / `tag:<name>` 是作者层过滤（域/标签只作用于个人层条目），
    因此归一到 `personal` 层再按允许集裁剪。
    """
    if scope.startswith("domain:"):
        return "personal", "domain", scope[len("domain:"):].strip()
    if scope.startswith("tag:"):
        return "personal", "tag", scope[len("tag:"):].strip()
    return scope, None, ""


def _allowed_doc_ids(kind: str, value: str) -> set[str]:
    """域/标签过滤的允许集：域含 primary 成员 + secondary 且置信≥τ；auto 低置信不参与。

    域值同时接受**稳定 id 或域名**（前端切换器持有名称，避免多一次解析往返）。
    """
    if not value:
        return set()
    with db.db() as con:
        if kind == "domain":
            rows = con.execute(
                "SELECT doc_id FROM domain_members WHERE "
                "(domain_id=? OR domain_id IN (SELECT id FROM domains WHERE name=?)) "
                "AND (source='manual' OR confidence>=?)",
                (value, value, settings.discovery_secondary_tau)).fetchall()
        else:  # tag：经 entry_tags 关联（标签按名字命中）
            rows = con.execute(
                "SELECT et.doc_id FROM entry_tags et JOIN tags t ON t.id=et.tag_id "
                "WHERE t.name=?", (value,)).fetchall()
    return {r["doc_id"] for r in rows}


def _fts_query(tokens: list[str]) -> str:
    """把用户 token 安全地拼接为 FTS5 MATCH 表达式：
    每个 token 用双引号包裹并转义内部引号，避免用户输入的操作符（AND/OR/引号/括号）注入语义。"""
    return " ".join('"' + t.replace('"', '""') + '"' for t in tokens if t)


def query_tokens(q: str) -> list[str]:
    """查询分词（单一实现）：中文按单字、英文/数字按下划线串，供检索与列表下推共用。"""
    return [t.lower() for t in re.findall(r"[\u4e00-\u9fa5]|[a-z0-9_]+", (q or "").lower())
            if t.strip()]


def fts_match(q: str) -> str:
    """用户查询 → 安全 FTS5 MATCH 表达式（空查询返回空串）。"""
    return _fts_query(query_tokens(q))


def has_cjk(text: str) -> bool:
    """是否含中日韩字符：unicode61 对整段中文只切一个 token，需必要时回退子串匹配。"""
    return bool(re.search(r"[\u4e00-\u9fa5]", text or ""))


def _query_vector(q: str) -> list[float]:
    """查询向量（P2-3 LRU）：同 query 10 分钟内直接复用，模型/维度变化自动换 key。"""
    key = (str(runtime_settings.get("embedding_model") or ""), int(settings.vector_dim), q)
    now = time.time()
    hit = _qvec_cache.get(key)
    if hit and now - hit[0] < _QVEC_TTL:
        _qvec_cache.move_to_end(key)
        return hit[1]
    vec = embedder.embed(q or "")
    _qvec_cache[key] = (now, vec)
    _qvec_cache.move_to_end(key)
    while len(_qvec_cache) > _QVEC_MAX:
        _qvec_cache.popitem(last=False)
    return vec


def _personal_meta(ids: list[str]) -> dict[str, dict]:
    """批量取个人层元数据（P2-3）：一次 IN 查询替代逐条读盘解析 frontmatter。"""
    uniq = [i for i in dict.fromkeys(ids or []) if i]
    if not uniq:
        return {}
    marks = ",".join("?" * len(uniq))
    with db.db() as con:
        rows = con.execute(
            f"SELECT id,kind,title,tags,category,domain,public,rel_path"
            f" FROM documents WHERE id IN ({marks})", uniq).fetchall()
    out: dict[str, dict] = {}
    for r in rows:
        try:
            tags = json.loads(r["tags"] or "[]")
        except Exception:  # noqa: BLE001 脏 tags 不应让检索失败
            tags = []
        out[r["id"]] = {"id": r["id"], "kind": r["kind"], "title": r["title"] or r["id"],
                        "tags": tags, "category": r["category"] or "",
                        "domain": r["domain"] or "",
                        "public": bool(r["public"]), "rel_path": r["rel_path"] or ""}
    return out


def _bm25_personal(q_tokens: list[str], q: str = "") -> list[tuple[str, float, str]]:
    """对个人层做 FTS5/关键词评分，返回 [(id, score, snippet)]。

    snippet 直接来自 FTS5 `snippet()`（P2-3）：常规命中不再逐条读盘；
    标题/标签精确加权命中的条目没有片段，调用方按需回退 get_doc。
    中文分词限制：unicode61 把整段中文当一个 token，FTS 零命中时按子串回退，
    与改造前的检索结果保持兼容（只在零命中时付出一次 LIKE 扫描）。
    """
    scores: dict[str, float] = {}
    snips: dict[str, str] = {}
    covers: dict[str, str] = {}
    with db.db() as con:
        # FTS5 标题+正文打分（token 已安全包裹）
        match_expr = _fts_query(q_tokens)
        if match_expr:
            rows = con.execute(
                "SELECT doc_id, bm25(fts5_docs) AS s,"
                " snippet(fts5_docs, -1, '', '', '…', 40) AS snip, body"
                " FROM fts5_docs WHERE fts5_docs MATCH ?", (match_expr,),
            ).fetchall()
            for r in rows:
                # bm25 结果越小越好，转成递减分数
                scores[r["doc_id"]] = 1.0 / (1.0 + max(r["s"], 0.0))
                snips[r["doc_id"]] = (r["snip"] or "").strip()
                covers[r["doc_id"]] = r["body"] or ""
        if not scores and q:
            # 中文回退：整段匹配（含正文），避免 unicode61 分词导致「中文搜不到」
            rows = con.execute(
                "SELECT doc_id, body FROM fts5_docs WHERE body LIKE ? OR title LIKE ?",
                (f"%{q}%", f"%{q}%")).fetchall()
            for r in rows:
                body = r["body"] or ""
                s = float(sum(body.lower().count(t) for t in q_tokens)) or 1.0
                scores[r["doc_id"]] = s
                covers[r["doc_id"]] = body
        # 标题/标签精确命中加权
        for token in q_tokens:
            rows = con.execute(
                "SELECT id,title,tags FROM documents WHERE title LIKE ? OR tags LIKE ?",
                (f"%{token}%", f"%{token}%"),
            ).fetchall()
            for r in rows:
                weights = 2.0 if token in r["title"] else 1.0
                scores[r["id"]] = scores.get(r["id"], 0.0) + weights
    out: list[tuple[str, float, str]] = []
    for doc_id, s in sorted(scores.items(), key=lambda kv: kv[1], reverse=True):
        snip = snips.get(doc_id, "")
        if not snip and q and covers.get(doc_id):
            snip = _snippet(covers[doc_id], q, 120)
        out.append((doc_id, s, snip))
    return out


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
                   mode: str | None = None, rewrite: bool | None = None,
                   public_only: bool = False) -> dict:
    """统一检索。

    public_only=True（开放 API 只读调用）：仅返回个人层 public 条目，跳过 LLMwiki 私域；
    过滤发生在排序/截断之前，避免私域高分条目把公开条目挤出 top_k。
    """
    original = (query or "").strip()
    q = original
    # 查询改写（设置中心 query_rewrite）：只影响本次召回，返回体仍回显原 query。
    # rewrite=False 供评测/基线固定口径，避免开关变化让历史对比失真。
    if original:
        from . import query_rewrite
        q = query_rewrite.rewrite(original, enabled=rewrite)
    mode = mode or runtime_settings.get("retrieval_mode")
    k = top_k or runtime_settings.get("top_k")
    min_score = float(runtime_settings.get("min_score") or 0)  # 相似度阈值：0=不过滤
    rerank = bool(runtime_settings.get("rerank_enabled"))
    if mode == "fast":
        k = min(k, 3)
    elif mode == "quality":
        k = max(k, 8)

    scope, filt_kind, filt_val = _parse_scope(scope)
    # 域/标签过滤：仅个人层生效；空域/未知名 → 空允许集（返回 0 命中，语义明确）
    allowed = _allowed_doc_ids(filt_kind, filt_val) if filt_kind else None

    import re
    tokens = query_tokens(q)
    hits: list[SearchHit] = []

    # 个人层：走 FTS5(_bm25_personal) 快路径，命中后按 id 补载正文作来源片段
    if scope in ("unified", "personal"):
        if not tokens:
            for doc in personal_service.list_docs():
                if public_only and not doc.public:
                    continue
                if allowed is not None and doc.id not in allowed:
                    continue
                hits.append(SearchHit(
                    doc_id=doc.id, title=doc.title, kind=doc.kind,
                    snippet=doc.to_list_item()["excerpt"],
                    tags=doc.tags, category=doc.category, domain=doc.domain,
                    hit_via="keyword", public=doc.public,
                    score=0.0, source=SourceRef(**{**doc.source_ref(), "score": 0.0})))
                if len(hits) >= k:
                    break
        else:
            ranked = _bm25_personal(tokens, q)
            metas = _personal_meta([doc_id for doc_id, _, _ in ranked])
            for doc_id, s, snip in ranked:
                if allowed is not None and doc_id not in allowed:
                    continue
                m = metas.get(doc_id)
                if not m:
                    continue
                if public_only and not m["public"]:
                    continue
                snippet = snip
                if not snippet:
                    # 仅标题/标签加权命中没有 FTS 片段时才读盘（P2-3 回退路径）
                    doc = personal_service.get_doc(doc_id, include_body=True)
                    snippet = doc.to_list_item()["excerpt"] if doc else m["title"]
                hits.append(SearchHit(
                    doc_id=doc_id, title=m["title"], kind=m["kind"], snippet=snippet,
                    tags=m["tags"], category=m["category"], domain=m["domain"] or "",
                    hit_via="keyword", public=m["public"], score=s,
                    source=SourceRef(source_type="personal", source_id=doc_id,
                                     source_path=m["rel_path"], source_content=snippet[:220],
                                     source_chunk_id="", kind=m["kind"], score=s)))
                if len(hits) >= k:
                    break

    # LLMwiki（双类召回 + RRF 融合：compiled 优先，raw_cut 兜底；superseded 已被向量层剔除）
    # public_only 时整层跳过：LLMwiki 属于知识库私域，从不对外（开放 API）。
    if scope in ("unified", "llmwiki") and not public_only:
        qvec = _query_vector(q)
        vhits = vector_store.search(qvec, kind=[KIND_COMPILED, KIND_RAW_CUT], top_k=k)
        bm = _bm25_score.bm25_llmwiki(tokens, k) if tokens else []
        merged = _rrf([
            [(cid, s) for _, cid, s in bm],
            [(h.chunk_id, h.score) for h in vhits],
        ])
        seen: set[str] = set()
        cand: list[tuple[str, object, float]] = []  # (chunk_id, chunk, rrf_score)
        ordered = sorted(merged.items(), key=lambda kv: kv[1], reverse=True)
        fetched = _bm25_score.fetch_chunks([cid for cid, _ in ordered])
        for cid, s in ordered:
            if cid in seen:
                continue
            seen.add(cid)
            if min_score and s < min_score:
                continue
            m = fetched.get(cid)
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
                snippet=_snippet(m.content, q, 120), score=s, hit_via="vector", source=src))
        # G5 原文 FTS 兜底：主召回不足 k 时，全文召回原文片段（编译摘要未覆盖的细节）
        llmwiki_n = sum(1 for h in hits if h.kind == "llmwiki")
        if llmwiki_n < k and tokens:
            for doc_id, title, snip, s in _fts_llmwiki_raw(tokens, k - llmwiki_n):
                hits.append(SearchHit(
                    doc_id=doc_id, title=title, kind="llmwiki_raw",
                    snippet=snip or title, score=s, hit_via="keyword",
                    source=SourceRef(source_type="llmwiki", source_id=doc_id,
                                     source_path=_wiki_source_path(doc_id),
                                     source_content=snip or "", kind="llmwiki_raw", score=s)))

    # 图谱扩散（P4 §6.2）：balanced/quality 档对个人层命中做 1-hop 邻居扩展；fast 档跳过保延迟。
    # 仅在命中不足 k 时扩散（已足够时不额外开销），邻居以折扣分并入候选，标注 hit_via=graph。
    if mode != "fast":
        seeds = [h.doc_id for h in hits if h.source.source_type == "personal"]
        seeds = [s for s in dict.fromkeys(seeds) if s]
        existing = {h.doc_id for h in hits if h.source.source_type == "personal"}
        if seeds and len(existing) < k:
            base = min((h.score for h in hits if h.source.source_type == "personal"), default=1.0)
            for nid in neighbor_doc_ids(seeds, limit=max(1, k - len(existing))):
                if nid in existing:
                    continue
                if allowed is not None and nid not in allowed:
                    continue
                doc = personal_service.get_doc(nid, include_body=True)
                if doc is None or (public_only and not doc.public):
                    continue
                body = doc.body or ""
                snippet = _snippet(body, q, 120) if body else doc.to_list_item()["excerpt"]
                hits.append(SearchHit(
                    doc_id=doc.id, title=doc.title, kind=doc.kind, snippet=snippet,
                    tags=doc.tags, category=doc.category, domain=doc.domain,
                    hit_via="graph", public=doc.public,
                    score=round(base * 0.5, 6),
                    source=SourceRef(**{**doc.source_ref(), "score": round(base * 0.5, 6)})))
                existing.add(nid)

    # 去重个人层标题
    if rerank:
        _heuristic_rerank(hits, q, tokens)
    dedup = {}
    for h in hits:
        key = (h.kind, h.doc_id)
        if key in dedup:
            if h.score > dedup[key].score:
                dedup[key] = h
        else:
            dedup[key] = h
    final = sorted(dedup.values(), key=lambda h: h.score, reverse=True)[:k]
    return {"query": original,
            "rewritten_query": q if q != original else "",
            "hits": [h.model_dump(mode="json") for h in final], "mode": mode}


def _heuristic_rerank(hits: list[SearchHit], q: str, tokens: list[str]) -> None:
    """B-4 轻量重排：词覆盖 / 标题命中 / 整串命中 → 乘性加成，不新增模型依赖。

    为什么用乘法而非加法：个人层分数（BM25 归一）与 llmwiki 的 RRF 分数量纲差一个量级，
    加性加成会把两层压到同一尺度，破坏跨层排序；乘性只放大「看起来更相关」的条目。
    """
    ql = (q or "").lower()
    if not hits or not tokens:
        return
    n = len(tokens)
    for h in hits:
        text = f"{h.title} {h.snippet}".lower()
        title = (h.title or "").lower()
        covered = sum(1 for t in tokens if t.lower() in text)
        w = 0.35 * (covered / n)
        if ql and ql in text:
            w += 0.25          # 整串命中（中文短语最可靠）
        if all(t.lower() in title for t in tokens):
            w += 0.2           # 标题覆盖全部关键词
        if w > 0:
            h.score = round(h.score * (1.0 + min(w, 0.7)), 6)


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