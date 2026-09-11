"""个人层：Markdown 文件为事实来源（含 frontmatter），SQLite 为轻索引（可重建）。

要点（架构 §5）：
- blog = 个人层 public 子集投影，不维护独立文章源；
- body_hash 记录内容指纹，供增量索引。
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import frontmatter as fm

from ..config import settings
from ..db import database as db
from ..models.schemas import DocUpsert, ts

_DOC_FIELDS = ("kind", "title", "content_type", "tags", "category", "public",
               "source", "version", "doc_meta")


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
            "excerpt": _excerpt(self.body, 140), "folder": self.folder,
            "cover": self.cover,
        }

    def to_full(self) -> dict[str, Any]:
        return {**self.to_list_item(), "content": self.body, "version": self.version,
                "doc_meta": self.doc_meta}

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
        "source": doc.source, "version": doc.version, "synced": False,
    }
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
    )
    _write_markdown(doc)
    _index_doc(doc)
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
    doc.doc_meta = {**(payload.doc_meta or {}), "folder": (payload.folder or "").strip()}
    doc.updated_at = ts()
    doc.rel_path = str(_category_dir(doc.category) / old_path.name)
    _write_markdown(doc)
    if doc.abs_path != old_path and old_path.exists() and old_path != doc.abs_path:
        old_path.unlink()
    _index_doc(doc)
    return doc


def delete_doc(doc_id: str) -> bool:
    doc = get_doc(doc_id)
    if doc is None:
        return False
    if doc.abs_path.exists():
        doc.abs_path.unlink()
    with db.db() as con:
        con.execute("DELETE FROM documents WHERE id=?", (doc_id,))
        con.execute("DELETE FROM fts5_docs WHERE doc_id=?", (doc_id,))
    return True


def get_doc(doc_id: str, include_body: bool = True) -> PersonalDoc | None:
    settings.ensure_dirs()
    # 直接据 rel_path 反查：若已入索引
    row = None
    with db.db() as con:
        row = con.execute(
            "SELECT rel_path,title,kind,type AS content_type,tags,category,public,source,"
            "version,created_at,updated_at,doc_meta,id FROM documents WHERE id=?",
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
              public_only: bool = False, include_body: bool = False) -> list[PersonalDoc]:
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
        if q and q.lower() not in (d.title + d.body).lower():
            continue
        out.append(d)
    out.sort(key=lambda d: d.updated_at, reverse=True)
    return out


def _from_row(row, include_body: bool) -> PersonalDoc:
    doc = PersonalDoc(
        id=row["id"], rel_path=row["rel_path"],
        title=row["title"], kind=row["kind"], content_type=row["content_type"],
        tags=json.loads(row["tags"] or "[]"), category=row["category"],
        public=bool(row["public"]), source=row["source"], version=row["version"],
        body="", created_at=row["created_at"], updated_at=row["updated_at"],
        doc_meta=json.loads(row["doc_meta"] or "{}"),
    )
    if include_body:
        p = doc.abs_path
        if p.exists():
            doc.body = _extract_body(p.read_text(encoding="utf-8"))
    return doc


def _load_file(path: Path, include_body: bool = True) -> PersonalDoc:
    post = fm.load(path)
    m: dict[str, Any] = post.metadata or {}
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
        created_at=str(m.get("created_at") or ts()),
        updated_at=str(m.get("updated_at") or ts()),
        doc_meta=dict(m.get("doc_meta") or {}),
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
                                    version,created_at,updated_at,body_hash,doc_meta)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET kind=excluded.kind,title=excluded.title,
                   type=excluded.type,tags=excluded.tags,category=excluded.category,
                   rel_path=excluded.rel_path,public=excluded.public,source=excluded.source,
                   version=excluded.version,updated_at=excluded.updated_at,
                   body_hash=excluded.body_hash,doc_meta=excluded.doc_meta""",
            (doc.id, doc.kind, doc.title, doc.content_type,
             json.dumps(doc.tags, ensure_ascii=False), doc.category, doc.rel_path,
             1 if doc.public else 0, doc.source, doc.version,
             doc.created_at, doc.updated_at, _hash(doc.body),
             json.dumps(doc.doc_meta, ensure_ascii=False)),
        )
        con.execute("DELETE FROM fts5_docs WHERE doc_id=?", (doc.id,))
        con.execute("INSERT INTO fts5_docs(doc_id,title,body) VALUES(?,?,?)",
                    (doc.id, doc.title, doc.body))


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
    return len(docs)