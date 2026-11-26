"""域 / 标签 / 链接的派生索引重建（knowledge-system-blueprint v1.0 / P0）。

事实源 → 派生索引（全部可删库后由事实源 + 内容重算）：
  - `domains`              ← `data/domains/*.md`（domain_service.read_all_files）
  - `domain_members.manual`← 条目 frontmatter 的 `domain`(主) / `domains`(从属)
  - `tags` / `entry_tags`  ← 条目 frontmatter `tags`
  - `links`                ← 条目正文 `[[标题]]`（**按标题解析**，改名不改文；悬空 to_doc=NULL）
  - `domain_edges`         ← 跨域标签共现（轻量近似，P3 起可由语义桥增强）

铁律（§15）：
  - **manual 归属是事实源镜像，重建绝不覆盖/删除 auto 归属**；
  - 域按 **name** 关联（frontmatter 存名字），name 未命中再按 slug 兜底；
  - 本模块只写派生表，不写任何 MD 文件。
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict

from ..db import database as db
from ..models.schemas import ts
from . import domain_service

# 双向链接：[[标题]] 或 [[标题|别名]]；限长防超长输入拖垮解析（S1）
_LINK_RE = re.compile(r"\[\[([^\[\]]{1,200})\]\]")
_MAX_LINKS_PER_DOC = 200          # 单文档最大出度（S3 防膨胀）
_MAX_BACKLINK_DEPTH = 1           # backlinks 只做一层，天然无环（S3）


def _link_target(raw: str) -> str:
    """`标题|别名` → 标题（按标题解析，别名仅作展示）。"""
    return raw.split("|", 1)[0].strip()


def extract_link_titles(body: str) -> list[str]:
    """从正文提取去重、限长的出链标题列表（顺序保留）。"""
    out: list[str] = []
    seen: set[str] = set()
    for m in _LINK_RE.finditer(body or ""):
        t = _link_target(m.group(1))
        if t and t not in seen:
            seen.add(t)
            out.append(t)
        if len(out) >= _MAX_LINKS_PER_DOC:
            break
    return out


def _tag_id(name: str) -> str:
    return hashlib.md5(f"tag:{name}".encode("utf-8")).hexdigest()[:16]


def domain_name_map() -> tuple[dict[str, str], dict[str, str]]:
    """(name→id, slug→id) 映射：事实源文件优先（候选域无文件、不参与名字解析）。"""
    by_name: dict[str, str] = {}
    by_slug: dict[str, str] = {}
    for d in domain_service.read_all_files():
        by_name.setdefault(d.name, d.id)
        if d.slug:
            by_slug.setdefault(d.slug, d.id)
    return by_name, by_slug


def resolve_domain_id(name_or_slug: str, by_name: dict[str, str],
                      by_slug: dict[str, str]) -> str | None:
    """frontmatter 的域引用 → 稳定 id；名字优先，slug 兜底，未命中返回 None（悬空不报错）。"""
    key = (name_or_slug or "").strip()
    if not key:
        return None
    return by_name.get(key) or by_slug.get(key)


# ---------- 单文档同步（条目写入后即时调用，尽力而为） ----------

def sync_doc(doc) -> None:
    """同步单个条目的派生行：manual 归属 / entry_tags / links（不动 auto 归属）。"""
    by_name, by_slug = domain_name_map()
    with db.db() as con:
        _sync_members(con, doc, by_name, by_slug)
        _sync_tags(con, doc)
        _sync_links(con, doc)
        _resolve_incoming(con, doc)


def _resolve_incoming(con, doc) -> None:
    """标题出现即解析：把其他条目指向「本标题」的悬空链补上 to_doc。

    双向链接「按标题解析」的补链时机——新建/改名的条目落库后，此前悬空的引用即被点亮，
    无需全量重建。不做反向删除：改名导致的旧引用保留 to_doc（避免抖动，仅展示文本陈旧）。
    """
    con.execute(
        "UPDATE links SET to_doc=? WHERE to_title=? AND to_doc IS NULL AND from_doc<>?",
        (doc.id, doc.title, doc.id))


def _sync_members(con, doc, by_name: dict[str, str], by_slug: dict[str, str]) -> None:
    """重建该文档的 manual 归属（先删 manual 再插入）；auto 归属保持不动。"""
    con.execute("DELETE FROM domain_members WHERE doc_id=? AND source='manual'", (doc.id,))
    rows: list[tuple] = []
    primary_id = resolve_domain_id(getattr(doc, "domain", ""), by_name, by_slug)
    if primary_id:
        rows.append((doc.id, primary_id, "primary", 1.0, "manual"))
    for name in getattr(doc, "domains", []) or []:
        did = resolve_domain_id(name, by_name, by_slug)
        if did and did != primary_id:
            rows.append((doc.id, did, "secondary", 1.0, "manual"))
    if rows:
        now = ts()
        con.executemany(
            """INSERT INTO domain_members(doc_id,domain_id,role,confidence,source,updated_at)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(doc_id,domain_id) DO UPDATE SET role=excluded.role,
                 confidence=excluded.confidence,source=excluded.source,
                 updated_at=excluded.updated_at""",
            [(d, i, r, c, s, now) for d, i, r, c, s in rows],
        )


def _sync_tags(con, doc) -> None:
    """重建该文档的标签映射，并维护 tags 表的计数（派生自 frontmatter.tags）。"""
    con.execute("DELETE FROM entry_tags WHERE doc_id=?", (doc.id,))
    tags = list(dict.fromkeys(getattr(doc, "tags", []) or []))
    for name in tags:
        tid = _tag_id(name)
        con.execute("INSERT OR IGNORE INTO tags(id,name,count) VALUES(?,?,0)", (tid, name))
        con.execute("INSERT OR IGNORE INTO entry_tags(doc_id,tag_id) VALUES(?,?)", (doc.id, tid))
    if tags:
        ids = [_tag_id(t) for t in tags]
        con.executemany(
            "UPDATE tags SET count=(SELECT COUNT(*) FROM entry_tags WHERE tag_id=tags.id) "
            "WHERE id=?", [(i,) for i in ids])


def _sync_links(con, doc) -> None:
    """重建该文档的出链（按标题解析回填 to_doc；悬空保留占位；自引用直接跳过）。"""
    con.execute("DELETE FROM links WHERE from_doc=?", (doc.id,))
    titles = extract_link_titles(getattr(doc, "body", "") or "")
    if not titles:
        return
    now = ts()
    for title in titles:
        row = con.execute("SELECT id FROM documents WHERE title=? LIMIT 1", (title,)).fetchone()
        to_doc = row["id"] if row else None
        if to_doc == doc.id:
            continue  # 自引用不建边（既非入链模型的自环，也不该伪装成「待创建」）
        con.execute(
            "INSERT INTO links(from_doc,to_title,to_doc,anchor,type,created_at) "
            "VALUES(?,?,?,?,?,?)", (doc.id, title, to_doc, "", "ref", now))


# ---------- 全量重建 ----------

def rebuild_all() -> dict:
    """全量重建全部域派生索引（删库后的兜底路径）：域缓存 + 归属 + 标签 + 链接 + 域间边。

    顺序很重要：先重建 domains 缓存（归属解析依赖它），再逐条目 sync。
    """
    from . import personal_service  # 局部导入避免循环依赖
    settings_domains = domain_service.read_all_files()
    with db.db() as con:
        # 派生表清空（manual 归属会随后从 frontmatter 重建，auto 归属本就该丢）
        con.execute("DELETE FROM domain_members")
        con.execute("DELETE FROM domain_edges")
        con.execute("DELETE FROM entry_tags")
        con.execute("DELETE FROM tags")
        con.execute("DELETE FROM links")
    # 域缓存：仅以事实源为准；候选/拒绝态（无文件）保留
    # （候选由 P3 发现写入、拒绝态是冷却标记，均不参与名字解析，也不该被重建清掉）
    with db.db() as con:
        con.execute("DELETE FROM domains WHERE lifecycle NOT IN ('candidate','rejected')")
    for d in settings_domains:
        domain_service.upsert_cache(d)

    docs = personal_service.list_docs(include_body=True)
    for doc in docs:
        try:
            sync_doc(doc)
        except Exception:  # noqa: BLE001 单条目失败不中断整库重建
            continue
    rebuild_domain_edges()
    return {"domains": len(settings_domains), "docs": len(docs),
            "tags": _tag_count(), "links": _link_count()}


def rebuild_domain_edges() -> None:
    """域间边 = 跨域标签共现强度（派生，可重建）。

    直观：两域共享越多标签，越可能相关；用于「发现强相关域 / 孤岛域」（§4.5）。
    """
    with db.db() as con:
        rows = con.execute(
            """SELECT dm.domain_id AS d, et.tag_id AS t, COUNT(*) AS n
               FROM domain_members dm JOIN entry_tags et ON et.doc_id = dm.doc_id
               GROUP BY dm.domain_id, et.tag_id""").fetchall()
    # 域 → {tag_id: 频次}
    domain_tags: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        domain_tags[r["d"]][r["t"]] += int(r["n"] or 0)
    pairs: dict[tuple[str, str], float] = {}
    ids = list(domain_tags)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            shared = set(domain_tags[a]) & set(domain_tags[b])
            if not shared:
                continue
            # 权重 = 共享标签数 / sqrt(两域标签种数)（近似余弦，避免大域垄断）
            w = len(shared) / ((len(domain_tags[a]) * len(domain_tags[b])) ** 0.5)
            if w > 0:
                pairs[(a, b)] = round(w, 4)
    if not pairs:
        return
    with db.db() as con:
        con.executemany(
            "INSERT OR REPLACE INTO domain_edges(from_domain,to_domain,weight,reason) "
            "VALUES(?,?,?,?)",
            [(a, b, w, "tag_cooccur") for (a, b), w in pairs.items()],
        )


def _tag_count() -> int:
    with db.db() as con:
        return con.execute("SELECT COUNT(*) AS c FROM tags").fetchone()["c"]


def _link_count() -> int:
    with db.db() as con:
        return con.execute("SELECT COUNT(*) AS c FROM links").fetchone()["c"]


# ---------- 查询（供路由 / 面板） ----------

def doc_domains(doc_id: str) -> list[dict]:
    """某条目的全部归属（含 auto 与置信度），primary 在前。"""
    with db.db() as con:
        rows = con.execute(
            """SELECT dm.domain_id, dm.role, dm.confidence, dm.source,
                      d.name, d.color, d.icon
               FROM domain_members dm LEFT JOIN domains d ON d.id = dm.domain_id
               WHERE dm.doc_id=?
               ORDER BY CASE dm.role WHEN 'primary' THEN 0 ELSE 1 END,
                        dm.confidence DESC""", (doc_id,)).fetchall()
    return [{"domain_id": r["domain_id"], "name": r["name"] or "",
             "role": r["role"], "confidence": r["confidence"],
             "source": r["source"], "color": r["color"] or "",
             "icon": r["icon"] or ""} for r in rows]


def backlinks(doc_id: str, limit: int = 50) -> list[dict]:
    """入链（一层）：谁引用了本条目（仅取已解析命中的链接）。"""
    with db.db() as con:
        rows = con.execute(
            """SELECT l.from_doc, l.to_title, d.title AS from_title
               FROM links l LEFT JOIN documents d ON d.id = l.from_doc
               WHERE l.to_doc=? LIMIT ?""", (doc_id, limit)).fetchall()
    return [{"doc_id": r["from_doc"], "title": r["from_title"] or "",
             "anchor": r["to_title"]} for r in rows]


def outlinks(doc_id: str, limit: int = 100) -> list[dict]:
    """出链：本条目引用谁（含悬空未解析的标题占位）。"""
    with db.db() as con:
        rows = con.execute(
            "SELECT to_title, to_doc FROM links WHERE from_doc=? LIMIT ?",
            (doc_id, limit)).fetchall()
    return [{"title": r["to_title"], "doc_id": r["to_doc"]} for r in rows]


def dangling_links(limit: int = 100) -> list[dict]:
    """悬空链清单（to_doc 为空）：供『待创建条目』提示。"""
    with db.db() as con:
        rows = con.execute(
            "SELECT to_title, COUNT(*) AS n FROM links WHERE to_doc IS NULL "
            "GROUP BY to_title ORDER BY n DESC LIMIT ?", (limit,)).fetchall()
    return [{"title": r["to_title"], "count": int(r["n"] or 0)} for r in rows]
