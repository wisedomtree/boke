"""域发现（动态涌现 / knowledge-system-blueprint v1.0 / P3）。

「域是内容的相变，而非容器」——本模块从**内容**推断候选域，回答「这些条目讲的是什么」。
三条铁律：
  - **绝不写事实源**：只写派生表 `domains(lifecycle='candidate')` 与
    `domain_members(source='auto')`；候选域采纳（用户动作）才由 domain_service 落 MD；
  - **零 token 默认路径**：哈希向量（embedder.HashEmbedder）+ 近似密度聚类 + c-TF-IDF 命名，
    不联网、不调用 LLM；`discovery_allow_llm` 打开且配置了 Key 时才追加一次 LLM 命名（可关）；
  - **软依赖降级**：`umap-learn`/`hdbscan` 惰性导入，未装即走纯标准库实现，绝不抛异常。

与启动/重建解耦：本模块**不挂** lifespan/rebuild；仅由 `/api/domains/suggest`（读取既有候选）
与 `/api/domains/discover`（显式触发一次）驱动，并受 `discovery_throttle_sec` 节流。

由本模块产出的全部数据都是 `source=auto`，可整体丢弃、下次重算（A1）。
"""
from __future__ import annotations

import hashlib
import math
import re
import time
import uuid
from collections import Counter
from typing import Any

from ..config import settings
from ..db import database as db
from ..models.schemas import ts
from . import domain_service, embedder, personal_service

# 关键词切分：中文 2–4 字词 + 英文/数字词（与 graph_service 同策略，够用且零依赖）
_TOKEN = re.compile(r"[\u4e00-\u9fa5]{2,4}|[A-Za-z][A-Za-z0-9_]{2,}")
_MAX_CLUSTER_TERMS = 2                 # 候选域命名取前 N 个关键词
_GEN_MATCH_JACCARD = 0.5               # 代际匹配：成员集杰卡德重叠 ≥ 此值即沿袭旧域 id
_MAX_DISCOVERY_DOCS = 1500             # 规模护栏：O(n²) 相似度计算的上限（超出跳过并说明）
_EMBED_CHARS = 1200                    # 单条目参与聚类的正文截断（控内存与耗时）
_STOPWORDS = {
    "我们", "可以", "这个", "那个", "什么", "如果", "因为", "所以", "但是", "以及",
    "进行", "通过", "使用", "问题", "方法", "内容", "数据", "时候", "已经", "没有",
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "you",
}


def has_discovery() -> bool:
    """域发现是否可用：纯标准库实现恒可用，仅受开关控制（软依赖缺失不影响）。"""
    return bool(settings.discovery_enabled)


def has_optional_clusterer() -> bool:
    """可选增强依赖（hdbscan±umap）是否已安装（惰性探测，未装返回 False）。"""
    try:
        import hdbscan  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------- 向量与相似度（零依赖） ----------

def _doc_embed_text(doc) -> str:
    """聚类用文本：标题/标签加权 + 正文截断（标题重复以提权，无需额外权重表）。"""
    title = (doc.title or "").strip()
    tags = " ".join(doc.tags or [])
    body = (doc.body or "")[:_EMBED_CHARS]
    return f"{title} {title} {tags} {body}"


def _dot(a: list[float], b: list[float]) -> float:
    """余弦相似度：向量已 L2 归一化，点积即余弦。"""
    return sum(x * y for x, y in zip(a, b))


def _centroid(vecs: list[list[float]]) -> list[float]:
    """归一化质心：成员向量均值再 L2 归一（空集返回零向量）。"""
    if not vecs:
        return []
    dim = len(vecs[0])
    acc = [0.0] * dim
    for v in vecs:
        for i, x in enumerate(v):
            acc[i] += x
    norm = math.sqrt(sum(x * x for x in acc)) or 1.0
    return [x / norm for x in acc]


def _neighbors(i: int, vecs: list[list[float]], threshold: float) -> list[int]:
    """与第 i 个文档余弦相似度 ≥ 阈值的邻居下标（不含自身）。"""
    vi = vecs[i]
    return [j for j in range(len(vecs)) if j != i and _dot(vi, vecs[j]) >= threshold]


def cluster_vectors(vecs: list[list[float]], threshold: float,
                    min_size: int) -> list[list[int]]:
    """近似密度聚类（零依赖）：按邻居数贪心扩张，得到互斥簇。

    步骤：先算每点邻居数（局部密度）→ 按密度降序取种 → 吸并其未分配邻居成簇 →
    簇不足 `min_size` 则释放成员（避免吃掉孤立点）。近似而非最优，但稳定、可解释、无依赖。
    """
    n = len(vecs)
    nbrs = [_neighbors(i, vecs, threshold) for i in range(n)]
    order = sorted(range(n), key=lambda i: -len(nbrs[i]))
    assigned = [False] * n
    clusters: list[list[int]] = []
    for seed in order:
        if assigned[seed]:
            continue
        members = [seed]
        assigned[seed] = True
        for j in nbrs[seed]:
            if not assigned[j]:
                members.append(j)
                assigned[j] = True
        if len(members) >= min_size:
            clusters.append(sorted(members))
        else:
            for m in members:
                assigned[m] = False       # 释放：留给更大/更合适的簇，或留作未归类
    return clusters


# ---------- 命名（c-TF-IDF，可选 LLM 增强） ----------

def _doc_terms(doc) -> list[str]:
    text = f"{doc.title or ''} {' '.join(doc.tags or [])} {(doc.body or '')[:400]}"
    return [t for t in _TOKEN.findall(text) if t not in _STOPWORDS]


def _name_cluster(members: list[int], docs: list, global_df: Counter,
                  total: int) -> tuple[str, list[str]]:
    """c-TF-IDF 命名：簇内高频 × 全库稀有 → 关键词。返回 (名称, 关键词列表)。"""
    tf: Counter = Counter()
    for i in members:
        tf.update(_doc_terms(docs[i]))
    if not tf:
        return "", []
    scored: list[tuple[float, int, str]] = []
    for term, cnt in tf.items():
        idf = math.log((1 + total) / (1 + global_df.get(term, 0)))
        scored.append((cnt * idf, cnt, term))
    # 分数降序；同分取出现次数多者，再按词长（更长更具辨识度）
    scored.sort(key=lambda x: (-x[0], -x[1], -len(x[2])))
    terms = [t for _s, _c, t in scored[:_MAX_CLUSTER_TERMS]]
    return "·".join(terms), terms


def _llm_name(terms: list[str], titles: list[str]) -> str:
    """可选 LLM 命名：仅在 discovery_allow_llm 且有可用 Key 时调用一次（有成本，失败即降级）。"""
    if not settings.discovery_allow_llm or not terms:
        return ""
    try:
        from ..ai import llm_adapter
        if not llm_adapter.has_llm():
            return ""
        sample = "、".join(t for t in titles[:8] if t)
        msg = [
            {"role": "system", "content": "你是知识库整理助手，只输出一个 2–6 字的中文域名称，不要标点与解释。"},
            {"role": "user", "content": f"关键词：{'、'.join(terms)}\n代表条目：{sample}\n请给出域名称："},
        ]
        name = (llm_adapter.chat(msg) or "").strip().strip("。：: ")[:12]
        return name
    except Exception:  # noqa: BLE001 LLM 命名失败不影响零 token 默认路径
        return ""


# ---------- 代际匹配（沿袭 id，防身份漂移） ----------

def _existing_members() -> dict[str, set[str]]:
    """既有域 → 成员 doc_id 集合（含 manual 与 auto，用于代际匹配）。"""
    with db.db() as con:
        rows = con.execute("SELECT domain_id, doc_id FROM domain_members").fetchall()
    out: dict[str, set[str]] = {}
    for r in rows:
        out.setdefault(r["domain_id"], set()).add(r["doc_id"])
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _match_generation(cluster_ids: set[str],
                      existing: dict[str, set[str]]) -> tuple[str | None, float]:
    """为簇找代际匹配的旧域 id：取杰卡德最高且 ≥ 阈值者，沿袭其 id（身份不变量）。"""
    best_id, best_j = None, 0.0
    for did, members in existing.items():
        j = _jaccard(cluster_ids, members)
        if j > best_j:
            best_id, best_j = did, j
    if best_id is not None and best_j >= _GEN_MATCH_JACCARD:
        return best_id, best_j
    return None, best_j


# ---------- 冷却（拒绝的候选域短期不再重建，防振荡） ----------

def _rejected_names() -> set[str]:
    """冷却期内的被拒候选域名（超期行顺手清理）。"""
    cutoff_epoch = time.time() - settings.discovery_cooldown_days * 86400
    with db.db() as con:
        rows = con.execute(
            "SELECT id, name, updated_at FROM domains WHERE lifecycle='rejected'").fetchall()
        keep: set[str] = set()
        stale: list[str] = []
        for r in rows:
            if _epoch(r["updated_at"]) >= cutoff_epoch:
                keep.add(r["name"])
            else:
                stale.append(r["id"])
        if stale:
            con.executemany("DELETE FROM domains WHERE id=?", [(i,) for i in stale])
    return keep


def _epoch(iso: str | None) -> float:
    """ISO 时间串 → epoch 秒；解析失败返回 0（视为很久以前，可清理）。"""
    if not iso:
        return 0.0
    try:
        return time.mktime(time.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0.0


# ---------- 运行记录（节流 + 可观测） ----------

def _last_run_epoch() -> float:
    with db.db() as con:
        r = con.execute(
            "SELECT started_at FROM domain_discovery_runs ORDER BY id DESC LIMIT 1").fetchone()
    return _epoch(r["started_at"]) if r else 0.0


def _record_run(started: float, status: str, reason: str | None = None,
                docs: int = 0, clusters: int = 0, candidates: int = 0,
                adopted: int = 0) -> None:
    with db.db() as con:
        con.execute(
            "INSERT INTO domain_discovery_runs(started_at,finished_at,status,reason,"
            "docs,clusters,candidates,adopted,duration_ms) VALUES(?,?,?,?,?,?,?,?,?)",
            (time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(started)), ts(), status, reason,
             docs, clusters, candidates, adopted, int((time.time() - started) * 1000)))


# ---------- 主流程：全量发现 ----------

def discover(force: bool = False) -> dict[str, Any]:
    """全量域发现（显式触发）：内容 → 候选域 + auto 归属。

    返回摘要 {status, reason, docs, clusters, candidates, adopted, duration_ms}。
    `status` ∈ ok|skipped|error；任何异常都收敛为 error（不向上抛，A2 可观测）。
    自动路径带三重节流：开关 / 冷却(change_ratio) / 时间(throttle_sec)；`force=True` 跳过后者。
    """
    started = time.time()
    if not settings.discovery_enabled:
        _record_run(started, "skipped", "disabled")
        return {"status": "skipped", "reason": "disabled"}

    docs = personal_service.list_docs(include_body=True)
    total = len(docs)
    if total < settings.discovery_min_docs:
        _record_run(started, "skipped", "below_min_docs", docs=total)
        return {"status": "skipped", "reason": "below_min_docs", "docs": total}
    if total > _MAX_DISCOVERY_DOCS:
        _record_run(started, "skipped", "too_many_docs", docs=total)
        return {"status": "skipped", "reason": "too_many_docs", "docs": total}

    if not force:
        last = _last_run_epoch()
        if last and time.time() - last < settings.discovery_throttle_sec:
            _record_run(started, "skipped", "throttled", docs=total)
            return {"status": "skipped", "reason": "throttled", "docs": total}
        # 变化占比不足（前次运行后新增/改动的条目太少）→ 不重算，避免抖动
        changed = sum(1 for d in docs if _epoch(d.updated_at) > last)
        if last and changed < max(1, int(total * settings.discovery_change_ratio)):
            _record_run(started, "skipped", "low_change", docs=total)
            return {"status": "skipped", "reason": "low_change", "docs": total}

    try:
        result = _run_discovery(docs)
    except Exception as e:  # noqa: BLE001 发现失败绝不影响主流程（软依赖降级）
        _record_run(started, "error", str(e)[:200], docs=total)
        return {"status": "error", "reason": str(e)[:200], "docs": total}
    _record_run(started, "ok", None, docs=total, clusters=result["clusters"],
                candidates=result["candidates"], adopted=result["adopted"])
    result.update({"status": "ok", "docs": total,
                   "duration_ms": int((time.time() - started) * 1000)})
    return result


def _run_discovery(docs: list) -> dict[str, int]:
    """执行聚类 → 命名 → 落派生表；返回统计。只写派生，不碰事实源。"""
    vecs = [embedder.embed(_doc_embed_text(d)) for d in docs]
    clusters = cluster_vectors(vecs, settings.discovery_min_cohesion,
                               settings.discovery_min_cluster)
    # 全局文档频率（c-TF-IDF 用）
    global_df: Counter = Counter()
    for d in docs:
        global_df.update(set(_doc_terms(d)))

    existing = _existing_members()
    rejected = _rejected_names()
    total = len(docs)
    adopted = 0
    used_ids: set[str] = set()
    now = ts()

    matched_rows: list[tuple] = []        # (既有域 id, member indices)：只更 auto 归属，不动域实体
    new_rows: list[tuple] = []            # (新候选 id, member indices, cohesion, name, terms)
    for members in clusters:
        member_ids = {docs[i].id for i in members}
        did, _j = _match_generation(member_ids, existing)
        if did:
            # 代际匹配命中既有域（正式域或上次候选）：沿袭 id，仅刷新 auto 归属。
            # **不得 upsert_cache**——否则会把已采纳的正式域降级为候选 / 覆写其正式 slug。
            adopted += 1
            used_ids.add(did)
            matched_rows.append((did, members))
            continue
        name, terms = _name_cluster(members, docs, global_df, total)
        title_sample = [docs[i].title for i in members[:8]]
        name = _llm_name(terms, title_sample) or name or f"候选域{len(used_ids) + 1}"
        if name in rejected:              # 冷却期内的被拒名称：不重建该候选
            continue
        did = f"dom_{uuid.uuid4().hex[:8]}"
        used_ids.add(did)
        new_rows.append((did, members, _cohesion(members, vecs), name, terms))

    # ---- 落派生表 ----
    with db.db() as con:
        con.execute("DELETE FROM domain_members WHERE source='auto'")   # auto 可整体重算
        # 上次产出、本次未匹配上的候选域 → 移除（派生，可丢）；保留 rejected 冷却行
        if used_ids:
            ph = ",".join("?" * len(used_ids))
            con.execute(
                f"DELETE FROM domains WHERE lifecycle='candidate' AND id NOT IN ({ph})",
                tuple(used_ids))
        else:
            con.execute("DELETE FROM domains WHERE lifecycle='candidate'")

    for did, members in matched_rows:      # 既有域：只更 auto 归属
        _write_members(did, docs, members, vecs)
    for did, members, cohesion, name, terms in new_rows:
        # 候选域仅存派生表：slug 用 'cand-' 前缀占位（无对应文件，满足 UNIQUE 且一眼可辨）；
        # 用户采纳时（adopt）才由 domain_service 生成正式 slug 并落 MD 事实源。
        domain_service.upsert_cache(domain_service.Domain(
            id=did, slug=f"cand-{did[4:]}", name=name, summary=_summary(terms),
            lifecycle="candidate", stability=cohesion or 0.0,
            created_at=ts(), updated_at=now))
        _write_members(did, docs, members, vecs)

    from . import domain_index
    domain_index.rebuild_domain_edges()
    return {"clusters": len(clusters), "candidates": len(new_rows), "adopted": adopted}


def _cohesion(members: list[int], vecs: list[list[float]]) -> float:
    """簇内聚度：质心与成员的平均相似度（0–1，越高越紧密）。"""
    c = _centroid([vecs[i] for i in members])
    if not c:
        return 0.0
    return round(sum(_dot(c, vecs[i]) for i in members) / len(members), 4)


def _summary(terms: list[str]) -> str:
    return f"自动发现候选域（关键词：{'、'.join(terms)}）" if terms else "自动发现候选域"


def _write_members(domain_id: str, docs: list, members: list[int],
                   vecs: list[list[float]]) -> None:
    """写 auto 归属：簇内为主（primary，置信=内聚度），簇外但与本域质心高相似者为从（secondary）。

    **人工归属优先**：已存在 manual 归属的条目一律跳过（其整理意图不容自动机制改写），
    避免对同一篇同时产生 manual 与 auto 两个 primary。
    """
    manual = _manual_docs()
    rows: list[tuple] = []
    now = ts()
    c_self = _cohesion(members, vecs)
    for i in members:
        if docs[i].id in manual:
            continue
        rows.append((docs[i].id, domain_id, "primary", c_self, "auto", now))
    # 从属（弱关联）：本域质心与「簇外」条目的相似度达 secondary_tau → 记从属，形成域间桥
    center = _centroid([vecs[i] for i in members])
    member_set = set(members)
    for k in range(len(docs)):
        if k in member_set or docs[k].id in manual:
            continue
        s = _dot(center, vecs[k])
        if s >= settings.discovery_secondary_tau:
            rows.append((docs[k].id, domain_id, "secondary", round(s, 4), "auto", now))
    _upsert_auto_members(rows)


def _manual_docs() -> set[str]:
    """已存在人工归属（任意角色）的条目 id 集合——自动归属须避让。"""
    with db.db() as con:
        rows = con.execute(
            "SELECT DISTINCT doc_id FROM domain_members WHERE source='manual'").fetchall()
    return {r["doc_id"] for r in rows}


def _upsert_auto_members(rows: list[tuple]) -> None:
    """写入 auto 归属，**绝不覆盖 manual**（铁律 A1′）。

    冲突时用 `WHERE source<>'manual'` 守卫：同 (doc, domain) 已有人工归属则整行跳过，
    保证用户的显式整理不会被自动机制改写。
    """
    if not rows:
        return
    with db.db() as con:
        con.executemany(
            "INSERT INTO domain_members(doc_id,domain_id,role,confidence,source,updated_at)"
            " VALUES(?,?,?,?,?,?)"
            " ON CONFLICT(doc_id,domain_id) DO UPDATE SET"
            " role=excluded.role, confidence=excluded.confidence,"
            " source=excluded.source, updated_at=excluded.updated_at"
            " WHERE domain_members.source<>'manual'", rows)


# ---------- 增量归属（在线，O(条目 × 域数)） ----------

def assign(doc_ids: list[str] | None = None) -> dict[str, int]:
    """把（未手工归类的）条目按相似度归入现存域中心；不足阈值则留待孵化。

    与 discover 的区别：不重算候选、不写候选域，只做「新条目 → 已有域」的在线归属。
    """
    if not settings.discovery_enabled:
        return {"assigned": 0, "skipped": 1}
    targets = [personal_service.get_doc(i) for i in doc_ids] if doc_ids else \
        personal_service.list_docs(include_body=True)
    targets = [d for d in targets if d and not (d.domain or "").strip()]  # 手工归属优先，不回填
    if not targets:
        return {"assigned": 0, "scanned": 0}

    centers = _domain_centers()
    if not centers:
        return {"assigned": 0, "scanned": len(targets)}

    assigned = 0
    for d in targets:
        v = embedder.embed(_doc_embed_text(d))
        sims = sorted(((_dot(v, c[1]), c[0]) for c in centers), reverse=True)
        if not sims or sims[0][0] < settings.discovery_assign_tau:
            continue
        did = sims[0][1]
        rows = [(d.id, did, "primary", round(sims[0][0], 4), "auto", ts())]
        if len(sims) > 1 and sims[1][0] >= settings.discovery_secondary_tau:
            rows.append((d.id, sims[1][1], "secondary", round(sims[1][0], 4), "auto", ts()))
        _upsert_auto_members(rows)
        assigned += 1
    return {"assigned": assigned, "scanned": len(targets)}


def _domain_centers() -> list[tuple[str, list[float]]]:
    """现存域中心：有成员则用成员向量质心，无成员则用「域名词向量」，返回 [(domain_id, vec)]。"""
    with db.db() as con:
        rows = con.execute(
            "SELECT d.id, d.name, d.summary, dm.doc_id FROM domains d "
            "LEFT JOIN domain_members dm ON dm.domain_id=d.id "
            "WHERE d.lifecycle IN ('active','candidate')").fetchall()
    by_domain: dict[str, list[str]] = {}
    meta: dict[str, tuple[str, str]] = {}
    for r in rows:
        meta[r["id"]] = (r["name"] or "", r["summary"] or "")
        if r["doc_id"]:
            by_domain.setdefault(r["id"], []).append(r["doc_id"])
    centers: list[tuple[str, list[float]]] = []
    for did, (name, summary) in meta.items():
        members = by_domain.get(did, [])
        vecs: list[list[float]] = []
        for mid in members:
            doc = personal_service.get_doc(mid, include_body=True)
            if doc:
                vecs.append(embedder.embed(_doc_embed_text(doc)))
        if vecs:
            centers.append((did, _centroid(vecs)))
        else:
            centers.append((did, embedder.embed(f"{name} {name} {summary}")))
    return centers


# ---------- 候选读取（供 /api/domains/suggest） ----------

def candidates(limit: int = 12) -> list[dict[str, Any]]:
    """列出当前候选域（派生表 lifecycle='candidate'），附成员数与代表条目。"""
    with db.db() as con:
        rows = con.execute(
            "SELECT id, name, stability FROM domains WHERE lifecycle='candidate' "
            "ORDER BY stability DESC LIMIT ?", (limit,)).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            docs = con.execute(
                "SELECT dm.doc_id, COALESCE(doc.title, '') AS title "
                "FROM domain_members dm LEFT JOIN documents doc ON doc.id=dm.doc_id "
                "WHERE dm.domain_id=? AND dm.role='primary' LIMIT 20", (r["id"],)).fetchall()
            out.append({
                "id": r["id"], "name": r["name"],
                "size": len(docs), "cohesion": round(float(r["stability"] or 0), 4),
                "docs": [{"id": d["doc_id"], "title": d["title"] or "未命名"} for d in docs],
            })
    return out
