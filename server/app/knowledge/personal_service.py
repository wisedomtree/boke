"""个人层：Markdown 文件为事实来源（含 frontmatter），SQLite 为轻索引（可重建）。

要点（架构 §5）：
- blog = 个人层 public 子集投影，不维护独立文章源；
- body_hash 记录内容指纹，供增量索引。
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import frontmatter as fm

from ..config import settings
from ..db import database as db
from ..models.schemas import DocUpsert, ts
from . import markdown_util

logger = logging.getLogger("boke.kb.personal")

_DOC_FIELDS = ("kind", "title", "content_type", "tags", "category", "public",
               "source", "version", "doc_meta",
               # 动态域（blueprint §5.3 事实源 B）：domain=主域、domains=从属域、related=双向链接
               "domain", "domains", "related")

# 公开文章统计的进程内缓存：一次遍历全部 Markdown 才能拿到真实字数，
# 但首页每次加载都会请求，故 60s 内复用；写路径主动失效，避免「刚发布看不到」。
_PUB_STATS_TTL = 60.0
_pub_stats_cache: tuple[float, dict[str, Any]] | None = None
# 博客侧栏聚合（分类/标签/最新）同源缓存：与 public_stats 一起失效，避免两个接口口径不一
_PUB_META_TTL = 60.0
_pub_meta_cache: tuple[float, dict[str, Any]] | None = None


@dataclass
class PersonalDoc:
    id: str
    rel_path: str
    title: str
    kind: str
    content_type: str
    tags: list[str]
    category: str
    public: bool
    source: str
    version: int
    body: str
    created_at: str
    updated_at: str
    doc_meta: dict[str, Any]
    # 域归属与链接（用户意图：落 frontmatter，重建不覆盖）
    domain: str = ""
    domains: list[str] = field(default_factory=list)
    related: list[str] = field(default_factory=list)

    @property
    def abs_path(self) -> Path:
        return settings.kb_dir / self.rel_path

    @property
    def folder(self) -> str:
        return str((self.doc_meta or {}).get("folder", ""))

    @property
    def cover(self) -> str:
        return str((self.doc_meta or {}).get("cover", ""))

    def to_list_item(self) -> dict[str, Any]:
        return {
            "id": self.id, "kind": self.kind, "title": self.title,
            "content_type": self.content_type, "tags": self.tags,
            "category": self.category, "public": self.public, "source": self.source,
            "created_at": self.created_at, "updated_at": self.updated_at,
            "excerpt": _excerpt(self.body, 140),
            "words": markdown_util.word_count(self.body) if self.body else 0,
            "folder": self.folder,
            "cover": self.cover,
            "domain": self.domain, "domains": self.domains,
        }

    def to_full(self) -> dict[str, Any]:
        return {**self.to_list_item(), "content": self.body, "version": self.version,
                "related": self.related, "doc_meta": self.doc_meta}

    def source_ref(self) -> dict[str, Any]:
        return {
            "source_type": "personal",
            "source_id": self.id,
            "source_path": str(self.rel_path),
            "source_content": _excerpt(self.body, 220),
            "source_chunk_id": "",
            "kind": self.kind,
            "score": 0.0,
        }


def _excerpt(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[:n] + "…"


def _safe_slug(title: str) -> str:
    slug = re.sub(r"[^\w\u4e00-\u9fa5\-]", "-", title).strip("-")[:60]
    return slug or uuid.uuid4().hex[:8]


def _write_markdown(doc: PersonalDoc) -> None:
    body = doc.body or ""
    meta = {
        "id": doc.id, "title": doc.title, "type": doc.kind,
        "content_type": doc.content_type,
        "tags": doc.tags or [], "category": doc.category or "",
        "date": doc.created_at.split("T")[0], "public": bool(doc.public),
        # created_at / updated_at 必须落盘：否则每次重建索引都会把「读取时刻」当成创建时间，
        # 建站天数、按月字数等时间口径会全部漂移到今天。
        "created_at": doc.created_at, "updated_at": doc.updated_at,
        "source": doc.source, "version": doc.version, "synced": False,
    }
    # 域归属与链接（用户意图，随条目落盘）：空值不写入，保持 frontmatter 精简
    if doc.domain:
        meta["domain"] = doc.domain
    if doc.domains:
        meta["domains"] = list(doc.domains)
    if doc.related:
        meta["related"] = list(doc.related)
    if doc.doc_meta:
        meta["doc_meta"] = doc.doc_meta
    total = body.strip()
    if not total:
        body = ""
    text = fm.dumps(fm.Post(body, **meta), sort_keys=False)
    doc.abs_path.parent.mkdir(parents=True, exist_ok=True)
    doc.abs_path.write_text(text, encoding="utf-8")


def _category_dir(category: str) -> Path:
    cat = re.sub(r"[^\w\u4e00-\u9fa5\-]", "-", category or "").strip("-")
    return Path(cat) if cat else Path("uncategorized")


def find_doc_by_title(title: str, kind: str | None = None) -> PersonalDoc | None:
    """按标题（可选 kind）查文档，供 seed 等场景做幂等判断。"""
    with db.db() as con:
        row = con.execute(
            "SELECT id FROM documents WHERE title=? AND (? IS NULL OR kind=?) LIMIT 1",
            (title, kind, kind),
        ).fetchone()
    return get_doc(row["id"]) if row is not None else None


def invalidate_public_stats() -> None:
    """写路径主动失效统计缓存（public_stats 与 public_meta 同源，必须一起清）。"""
    global _pub_stats_cache, _pub_meta_cache
    _pub_stats_cache = None
    _pub_meta_cache = None


def create_doc(payload: DocUpsert) -> PersonalDoc:
    settings.ensure_dirs()
    now = ts()
    doc_id = uuid.uuid4().hex
    doc = PersonalDoc(
        id=doc_id,
        rel_path=str(_category_dir(payload.category) / f"{_safe_slug(payload.title)}-{doc_id[:6]}.md"),
        title=payload.title.strip(),
        kind=payload.kind,
        content_type=payload.content_type,
        tags=list(dict.fromkeys(payload.tags or [])),
        category=(payload.category or "").strip(),
        public=bool(payload.public),
        source=payload.source or "human",
        version=payload.version or 1,
        body=payload.content,
        created_at=now,
        updated_at=now,
        doc_meta={**(payload.doc_meta or {}), "folder": (payload.folder or "").strip()},
        domain=(payload.domain or "").strip(),
        domains=list(dict.fromkeys(payload.domains or [])),
        related=list(dict.fromkeys(payload.related or [])),
    )
    _write_markdown(doc)
    _index_doc(doc)
    invalidate_public_stats()
    return doc


def update_doc(doc_id: str, payload: DocUpsert) -> PersonalDoc | None:
    doc = get_doc(doc_id)
    if doc is None:
        return None
    # 若分类变更，迁移文件目录
    old_path = doc.abs_path
    doc.title = payload.title.strip()
    doc.kind = payload.kind
    doc.content_type = payload.content_type
    doc.tags = list(dict.fromkeys(payload.tags or []))
    doc.category = (payload.category or "").strip()
    doc.public = bool(payload.public)
    doc.source = payload.source or doc.source
    doc.version = (doc.version or 1) + 1
    doc.body = payload.content
    doc.domain = (payload.domain or "").strip()
    doc.domains = list(dict.fromkeys(payload.domains or []))
    doc.related = list(dict.fromkeys(payload.related or []))
    doc.doc_meta = {**(payload.doc_meta or {}), "folder": (payload.folder or "").strip()}
    doc.updated_at = ts()
    doc.rel_path = str(_category_dir(doc.category) / old_path.name)
    _write_markdown(doc)
    if doc.abs_path != old_path and old_path.exists() and old_path != doc.abs_path:
        old_path.unlink()
    _index_doc(doc)
    invalidate_public_stats()
    return doc


def delete_doc(doc_id: str) -> bool:
    """C-7 最小软删除：事实源移入回收站并登记；派生索引照常清理（查询无需过滤 deleted）。"""
    doc = get_doc(doc_id)
    if doc is None:
        return False
    deleted_at = ts()
    trash_rel = doc.rel_path
    dst = settings.kb_trash_dir / trash_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():  # 同名冲突：加随机后缀，避免覆盖更早的回收文件
        dst = dst.with_name(f"{dst.stem}-{uuid.uuid4().hex[:6]}{dst.suffix}")
        trash_rel = str(dst.relative_to(settings.kb_trash_dir))
    if doc.abs_path.exists():
        shutil.move(str(doc.abs_path), str(dst))
    with db.db() as con:
        con.execute(
            "INSERT OR REPLACE INTO doc_trash"
            "(id,title,kind,category,public,rel_path,trash_path,deleted_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (doc_id, doc.title, doc.kind, doc.category, 1 if doc.public else 0,
             doc.rel_path, trash_rel, deleted_at))
        con.execute("DELETE FROM documents WHERE id=?", (doc_id,))
        con.execute("DELETE FROM fts5_docs WHERE doc_id=?", (doc_id,))
        # 派生行收尾：域归属（manual+auto）/标签映射/链接（文档删除后均为悬空，须清）
        con.execute("DELETE FROM domain_members WHERE doc_id=?", (doc_id,))
        con.execute("DELETE FROM entry_tags WHERE doc_id=?", (doc_id,))
        con.execute("DELETE FROM links WHERE from_doc=?", (doc_id,))
        con.execute("UPDATE links SET to_doc=NULL WHERE to_doc=?", (doc_id,))
    # 软引用的生命周期收尾：文章删除时清理其评论与点赞（局部导入避免循环依赖）
    try:
        from .interaction_service import purge_post
        purge_post(doc_id)
    except Exception:  # noqa: BLE001 清理失败不影响删除主流程
        pass
    invalidate_public_stats()
    return True


def list_trash() -> list[dict[str, Any]]:
    with db.db() as con:
        rows = con.execute(
            "SELECT id,title,kind,category,public,rel_path,deleted_at"
            " FROM doc_trash ORDER BY deleted_at DESC").fetchall()
    return [{"id": r["id"], "title": r["title"] or r["id"], "kind": r["kind"] or "",
             "category": r["category"] or "", "public": bool(r["public"]),
             "rel_path": r["rel_path"] or "", "deleted_at": r["deleted_at"] or ""}
            for r in rows]


def restore_doc(doc_id: str) -> str:
    """从回收站恢复：返回 ok / missing / file_missing / conflict（路由层映射状态码）。"""
    with db.db() as con:
        row = con.execute("SELECT * FROM doc_trash WHERE id=?", (doc_id,)).fetchone()
    if row is None:
        return "missing"
    src = settings.kb_trash_dir / (row["trash_path"] or row["rel_path"] or "")
    if not row["rel_path"] or not src.is_file():
        return "file_missing"
    dst = settings.kb_dir / row["rel_path"]
    if dst.exists():
        return "conflict"
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    with db.db() as con:
        con.execute("DELETE FROM doc_trash WHERE id=?", (doc_id,))
    doc = _load_file(dst)
    if doc is not None:
        _index_doc(doc)
    invalidate_public_stats()
    return "ok"


def purge_trash(doc_id: str | None = None) -> int:
    """彻底清除（单个或全部）：删回收站文件与登记行。返回清理条数。"""
    clause, args = (" WHERE id=?", (doc_id,)) if doc_id else ("", ())
    with db.db() as con:
        rows = con.execute(f"SELECT id,rel_path,trash_path FROM doc_trash{clause}", args).fetchall()
        for r in rows:
            p = settings.kb_trash_dir / (r["trash_path"] or r["rel_path"] or "")
            try:
                p.unlink(missing_ok=True)
            except OSError:  # noqa: BLE001 文件占用/权限失败不阻塞登记清理
                logger.warning("trash_unlink_failed", extra={"extra": {"path": str(p)}})
        con.execute(f"DELETE FROM doc_trash{clause}", args)
    return len(rows)


def get_doc(doc_id: str, include_body: bool = True) -> PersonalDoc | None:
    settings.ensure_dirs()
    # 直接据 rel_path 反查：若已入索引
    row = None
    with db.db() as con:
        row = con.execute(
            "SELECT rel_path,title,kind,type AS content_type,tags,category,public,source,"
            "version,created_at,updated_at,doc_meta,id,domain,domains,related "
            "FROM documents WHERE id=?",
            (doc_id,),
        ).fetchone()
    if row is not None:
        return _from_row(row, include_body=include_body)
    # 兜底扫描（索引缺失/滞后时）：按 frontmatter 的 id 匹配——
    # 文件名命名规则仅含 id 前 6 位（{slug}-{doc_id[:6]}.md），无法用完整 id 匹配文件名
    for f in settings.kb_dir.rglob("*.md"):
        try:
            d = _load_file(f, include_body=include_body)
        except Exception:
            continue
        if d.id == doc_id:
            return d
    return None


def list_docs(kind: str | None = None, category: str | None = None,
              tag: str | None = None, q: str | None = None,
              public_only: bool = False, include_body: bool = False,
              domain: str | None = None) -> list[PersonalDoc]:
    """列出条目。`domain` 语义：None=不过滤；""=仅未归类；其他=仅主域等于该名称。"""
    settings.ensure_dirs()
    out: list[PersonalDoc] = []
    for f in settings.kb_dir.rglob("*.md"):
        try:
            d = _load_file(f, include_body=include_body)
        except Exception:
            continue
        if public_only and not d.public:
            continue
        if kind and d.kind != kind:
            continue
        if category and d.category != category:
            continue
        if tag and tag not in d.tags:
            continue
        if domain is not None and (d.domain or "") != domain:
            continue
        if q and q.lower() not in (d.title + d.body).lower():
            continue
        out.append(d)
    out.sort(key=lambda d: d.updated_at, reverse=True)
    return out


def list_docs_page(*, public_only: bool = False, kind: str | None = None,
                   content_type: str | None = None, category: str | None = None,
                   tag: str | None = None, q: str | None = None,
                   domain: str | None = None, page: int = 1,
                   page_size: int = 6) -> tuple[list[dict[str, Any]], int]:
    """列表分页（P2-2）：过滤与分页全部下推 SQL，仅对当页读盘补 excerpt / words。

    - `tag` 用 `json_each` 精确匹配，避免 LIKE 子串误伤；
    - `q` 复用检索分词走 FTS5，语义与 `/api/search` 同源；
    - 重建窗口（`documents` 被清空但磁盘仍有 Markdown）回退旧扫盘路径，
      避免 `rebuild_index` 先删后写期间博客短暂 0 篇。
    """
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 100))
    where: list[str] = []
    args: list[Any] = []
    if public_only:
        where.append("public = 1")
    if kind:
        where.append("kind = ?")
        args.append(kind)
    if content_type:
        where.append("type = ?")
        args.append(content_type)
    if category:
        where.append("category = ?")
        args.append(category)
    if domain is not None:
        where.append("COALESCE(domain, '') = ?")
        args.append(domain)
    if tag:
        where.append("EXISTS (SELECT 1 FROM json_each(documents.tags)"
                     " WHERE json_each.value = ?)")
        args.append(tag)
    expr = ""
    if q:
        from .search_service import fts_match, has_cjk  # 局部导入：避免循环依赖
        expr = fts_match(q)
        if expr:
            where.append("id IN (SELECT doc_id FROM fts5_docs WHERE fts5_docs MATCH ?)")
            args.append(expr)
    clause = (" WHERE " + " AND ".join(where)) if where else ""

    with db.db() as con:
        total = int(con.execute(
            f"SELECT count(*) n FROM documents{clause}", args).fetchone()["n"])
        if total == 0 and expr and q and has_cjk(q):
            # 中文分词限制：unicode61 把整段中文当一个 token → MATCH 零命中。
            # 仅在零命中时回退子串匹配，保持与改造前「中文关键词可搜」的兼容。
            like_clause = ("id IN (SELECT doc_id FROM fts5_docs"
                           " WHERE body LIKE ? OR title LIKE ?)")
            where[-1] = like_clause
            args[-1:] = [f"%{q}%", f"%{q}%"]
            clause = " WHERE " + " AND ".join(where)
            total = int(con.execute(
                f"SELECT count(*) n FROM documents{clause}", args).fetchone()["n"])
        db_empty = False
        if total == 0 and not expr:
            # 只在「无关键词且整表为空」时判为重建窗口，避免正常空结果每次都扫盘
            db_empty = con.execute("SELECT 1 FROM documents LIMIT 1").fetchone() is None
        rows = [] if db_empty else con.execute(
            f"SELECT rel_path FROM documents{clause}"
            " ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
            [*args, page_size, (page - 1) * page_size]).fetchall()

    if db_empty and next(settings.kb_dir.rglob("*.md"), None) is not None:
        return _list_page_fallback(public_only=public_only, kind=kind,
                                   content_type=content_type, category=category,
                                   tag=tag, domain=domain, page=page, page_size=page_size)

    items: list[dict[str, Any]] = []
    for row in rows:
        rel = str(row["rel_path"] or "")
        if not rel:
            continue
        try:
            doc = _load_file(settings.kb_dir / rel, include_body=True)
        except FileNotFoundError:
            logger.warning("列表行缺少文件，已跳过：%s", rel)
            continue
        except Exception:  # noqa: BLE001 单行脏数据不应让整页 500
            logger.warning("列表行解析失败，已跳过：%s", rel)
            continue
        items.append(doc.to_list_item())
    return items, total


def _list_page_fallback(**kw: Any) -> tuple[list[dict[str, Any]], int]:
    """索引不可用时的旧扫盘路径（仅重建窗口触发），保证列表不返回空。"""
    page = int(kw.pop("page", 1))
    page_size = int(kw.pop("page_size", 6))
    content_type = kw.pop("content_type", None)
    docs = list_docs(include_body=True, **kw)
    if content_type:
        docs = [d for d in docs if d.content_type == content_type]
    start = (page - 1) * page_size
    return [d.to_list_item() for d in docs[start:start + page_size]], len(docs)


def _bump(bucket: dict[str, dict[str, int]], key: str, words: int) -> None:
    row = bucket.setdefault(key, {"posts": 0, "words": 0})
    row["posts"] += 1
    row["words"] += words


def _rows(bucket: dict[str, dict[str, int]]) -> list[dict[str, Any]]:
    """按文章数降序输出 {k, posts, words}；同数按字数降序，保证结果稳定。"""
    return [{"k": k, **v} for k, v in
            sorted(bucket.items(), key=lambda kv: (-kv[1]["posts"], -kv[1]["words"], kv[0]))]


def public_stats() -> dict[str, Any]:
    """公开文章统计（博客侧栏 Stats / 访客建站天数的唯一数据源）。

    为什么放在这里：文章数与字数的唯一事实源是 Markdown 的 public 子集，
    必须和 /api/blog/meta 走同一趟 list_docs，否则两个接口会给出不同总数。
    字数只认 markdown_util.word_count，禁止前端用摘要长度估算。
    """
    global _pub_stats_cache
    now = time.time()
    if _pub_stats_cache and now - _pub_stats_cache[0] < _PUB_STATS_TTL:
        return _pub_stats_cache[1]

    docs = list_docs(public_only=True, include_body=True)
    cats: dict[str, dict[str, int]] = {}
    tags: dict[str, dict[str, int]] = {}
    types: dict[str, dict[str, int]] = {}
    monthly: dict[str, dict[str, int]] = {}
    total_words = 0
    first_at = ""
    last_at = ""
    for d in docs:
        words = markdown_util.word_count(d.body)
        total_words += words
        _bump(cats, d.category or "未分类", words)
        _bump(types, d.content_type or "article", words)
        for t in d.tags:
            _bump(tags, t, words)
        if len(d.created_at) >= 7:          # 只按创建月统计「哪个月写了多少」
            _bump(monthly, d.created_at[:7], words)
        if d.created_at and (not first_at or d.created_at < first_at):
            first_at = d.created_at
        if d.updated_at and d.updated_at > last_at:
            last_at = d.updated_at

    # 近 12 个月补零：前端不再自己拼月份，也避免「没有文章的月份」被悄悄跳过
    today = date.today()
    months = []
    for i in range(11, -1, -1):
        y = today.year + (today.month - i - 1) // 12
        m = (today.month - i - 1) % 12 + 1
        months.append(f"{y:04d}-{m:02d}")
    monthly_rows = [{"month": mo, "posts": monthly.get(mo, {}).get("posts", 0),
                     "words": monthly.get(mo, {}).get("words", 0)} for mo in months]

    site_days = 0
    if first_at:
        try:
            site_days = max(0, (today - date.fromisoformat(first_at[:10])).days)
        except ValueError:                   # 脏数据不阻塞统计，按 0 天处理
            site_days = 0

    total_posts = len(docs)
    data = {
        "total_posts": total_posts,
        "total_words": total_words,
        "avg_words": round(total_words / total_posts) if total_posts else 0,
        "read_minutes": round(total_words / 300) if total_words else 0,
        "categories": _rows(cats),
        "tags": _rows(tags),
        "types": _rows(types),
        "monthly": monthly_rows,
        "first_published_at": first_at,
        "last_updated_at": last_at,
        "site_days": site_days,
    }
    _pub_stats_cache = (now, data)
    return data


def public_meta() -> dict[str, Any]:
    """博客侧栏聚合（分类 / 标签 / 最新 / 总数）：60s 进程内缓存，写路径统一失效。

    与 `public_stats` 同源（同一趟 `list_docs(public_only=True, include_body=True)`），
    保证 `/api/blog/meta` 与 `/api/blog/stats` 的总数、分类口径一致。
    """
    global _pub_meta_cache
    now = time.time()
    if _pub_meta_cache and now - _pub_meta_cache[0] < _PUB_META_TTL:
        return _pub_meta_cache[1]

    docs = list_docs(public_only=True, include_body=True)
    cats: dict[str, int] = {}
    tags: dict[str, int] = {}
    types: dict[str, int] = {}
    for d in docs:
        cats[d.category or "未分类"] = cats.get(d.category or "未分类", 0) + 1
        for t in d.tags:
            tags[t] = tags.get(t, 0) + 1
        types[d.content_type] = types.get(d.content_type, 0) + 1
    recent = sorted(docs, key=lambda d: d.updated_at, reverse=True)[:6]
    data = {
        "total": len(docs),
        "categories": [dict(k=k, v=v) for k, v in sorted(cats.items(), key=lambda x: -x[1])],
        "tags": [dict(k=k, v=v) for k, v in sorted(tags.items(), key=lambda x: -x[1])[:24]],
        "content_types": types,
        "recent": [d.to_list_item() for d in recent],
    }
    _pub_meta_cache = (now, data)
    return data


def set_doc_domains(doc_id: str, domain: str, domains: list[str]) -> PersonalDoc | None:
    """仅更新条目的域归属并写回 frontmatter（用户动作 → manual 归属，优先于 auto）。

    与 update_doc 分离：归属调整不应触发「版本 +1 / 分类迁移」等正文编辑语义。
    """
    doc = get_doc(doc_id)
    if doc is None:
        return None
    doc.domain = (domain or "").strip()
    doc.domains = list(dict.fromkeys(domains or []))
    doc.updated_at = ts()
    _write_markdown(doc)
    _index_doc(doc)
    invalidate_public_stats()
    return doc


def _from_row(row, include_body: bool) -> PersonalDoc:
    doc = PersonalDoc(
        id=row["id"], rel_path=row["rel_path"],
        title=row["title"], kind=row["kind"], content_type=row["content_type"],
        tags=json.loads(row["tags"] or "[]"), category=row["category"],
        public=bool(row["public"]), source=row["source"], version=row["version"],
        body="", created_at=row["created_at"], updated_at=row["updated_at"],
        doc_meta=json.loads(row["doc_meta"] or "{}"),
        domain=row["domain"] or "",
        domains=json.loads(row["domains"] or "[]"),
        related=json.loads(row["related"] or "[]"),
    )
    if include_body:
        p = doc.abs_path
        if p.exists():
            doc.body = _extract_body(p.read_text(encoding="utf-8"))
    return doc


def _iso(v: Any) -> str:
    """frontmatter 的日期会被 YAML 解析成 date/datetime 对象，统一回 ISO 字符串。"""
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return str(v).strip()


def _load_file(path: Path, include_body: bool = True) -> PersonalDoc:
    post = fm.load(path)
    m: dict[str, Any] = post.metadata or {}
    # 旧文件只写了 date（日粒度）：created_at/updated_at 退化为该日，而不是「读取时刻」。
    # 新写入的文件带完整时间戳（见 _write_markdown），下次保存即升级精度。
    created_at = _iso(m.get("created_at") or m.get("date") or ts())
    updated_at = _iso(m.get("updated_at") or m.get("date") or created_at)
    doc = PersonalDoc(
        id=str(m.get("id") or uuid.uuid5(uuid.NAMESPACE_URL, str(path))),
        rel_path=str(path.relative_to(settings.kb_dir)),
        title=str(m.get("title") or path.stem),
        kind=str(m.get("type") or m.get("kind") or "note"),
        content_type=str(m.get("content_type") or "article"),
        tags=list(m.get("tags") or []),
        category=str(m.get("category") or ""),
        public=bool(m.get("public", False)),
        source=str(m.get("source") or "human"),
        version=int(m.get("version") or 1),
        body=post.content or "",
        created_at=created_at,
        updated_at=updated_at,
        doc_meta=dict(m.get("doc_meta") or {}),
        domain=str(m.get("domain") or ""),
        domains=[str(x) for x in (m.get("domains") or []) if str(x).strip()],
        related=[str(x) for x in (m.get("related") or []) if str(x).strip()],
    )
    if not include_body:
        doc.body = ""
    return doc


def _extract_body(md_text: str) -> str:
    post = fm.loads(md_text)
    return post.content or ""


def _index_doc(doc: PersonalDoc) -> None:
    """SQLite 轻索引（元数据 + FTS5）+ 图谱节点/边。索引可从 Markdown 重建。"""
    with db.db() as con:
        con.execute(
            """INSERT INTO documents(id,kind,title,type,tags,category,rel_path,public,source,
                                    version,created_at,updated_at,body_hash,doc_meta,
                                    domain,domains,related)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET kind=excluded.kind,title=excluded.title,
                   type=excluded.type,tags=excluded.tags,category=excluded.category,
                   rel_path=excluded.rel_path,public=excluded.public,source=excluded.source,
                   version=excluded.version,created_at=excluded.created_at,
                   updated_at=excluded.updated_at,
                   body_hash=excluded.body_hash,doc_meta=excluded.doc_meta,
                   domain=excluded.domain,domains=excluded.domains,related=excluded.related""",
            (doc.id, doc.kind, doc.title, doc.content_type,
             json.dumps(doc.tags, ensure_ascii=False), doc.category, doc.rel_path,
             1 if doc.public else 0, doc.source, doc.version,
             doc.created_at, doc.updated_at, _hash(doc.body),
             json.dumps(doc.doc_meta, ensure_ascii=False),
             doc.domain, json.dumps(doc.domains, ensure_ascii=False),
             json.dumps(doc.related, ensure_ascii=False)),
        )
        con.execute("DELETE FROM fts5_docs WHERE doc_id=?", (doc.id,))
        con.execute("INSERT INTO fts5_docs(doc_id,title,body) VALUES(?,?,?)",
                    (doc.id, doc.title, doc.body))
    # 域归属 / 标签 / 链接的派生同步（失败不影响主索引写入）
    _sync_derived(doc)


def _sync_derived(doc: PersonalDoc) -> None:
    """条目落盘后同步派生行（manual 归属镜像 / entry_tags / links）。

    放在独立模块并 try 包裹：派生同步是「尽力而为」，任一失败不得回滚事实源写入。
    """
    try:
        from . import domain_index
        domain_index.sync_doc(doc)
    except Exception:  # noqa: BLE001 派生同步失败不影响主流程（下次重建可修复）
        import logging
        logging.getLogger("boke.personal").exception("sync_derived_failed")


def _hash(s: str) -> str:
    import hashlib
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def rebuild_index() -> int:
    """从 Markdown 全量重建索引（本地优先：可迁移/恢复）。"""
    with db.db() as con:
        con.execute("DELETE FROM documents")
        con.execute("DELETE FROM fts5_docs")
    # 必须带着正文重建，否则 FTS(documents.body/fts5_docs.body) 会被写成空串，
    # 导致 rebuild 后全文搜索正文全部失效。
    docs = list_docs(include_body=True)
    for d in docs:
        _index_doc(d)
    invalidate_public_stats()
    return len(docs)