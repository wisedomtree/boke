"""LLMwiki 增强层：人工精选入库（v0.3 精选模型）。

- 阶段 1（零 token）：用户选择入库 → 类型判定（可覆盖）→ 文字类转 Markdown 直切入库（pending_compile）
  或表格类结构化直切（ready），原文保留文件 + FTS 兜底，不调 LLM。
- 阶段 2（用户确认）：compile_doc → LLM 按词条 Schema 编译（structured output）→ 写入 wiki 词条
  → compiled 块向量化 → 同源 raw_cut 标记 superseded（防重复）。
"""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from ..config import settings
from .. import runtime_settings
from ..ai import llm_adapter
from . import chunker, embedder, fs_folders, table_util
from .personal_service import _hash
from .storage.base import get_vector_storage

# 向量写回统一走 storage Protocol（无状态默认实现，可整体替换；M3 框架收敛背书）。
_vector_storage = get_vector_storage()

KIND_COMPILED = "compiled"      # LLM 编译产物块（主检索对象）
KIND_RAW_CUT = "raw_cut"        # 直切块：待编译 md 直切 / 表格结构化直切 / 编译失败降级
_STATUS_PENDING_COMPILE = "pending_compile"
_STATUS_COMPILED = "compiled"
_STATUS_READY = "ready"
_STATUS_FAILED = "failed"
_STATUS_INDEXING = "indexing"

# 词条 Schema（structured output）：LLM 严格按此 JSON 结构编译词条。
# 调研结论（DeepSeek json_object + Karpathy LLM Wiki frontmatter 实践）：
#   - 不硬套 OpenAI strict JSON Schema，用「精简 Schema 描述 + 强 Prompt 示例 + 代码层宽松校验」更稳；
#   - type（页面类型）/ aliases（别名）/ confidence（质量信号）三个字段来自 LLM Wiki 生态
#     （Karpathy LLM Wiki：type 分 concept/howto/reference 等；aliases 增强多名称检索；
#     confidence 作质量信号，供词条详情展示）。
# 系统字段（source_doc_id/source_file/compiled_at 等）由代码填充，不进 LLM prompt。
WIKI_SCHEMA = {
    "title": "词条标题（字符串，必填，1-100 字符）",
    "summary": "一句话摘要（必填，30-300 字）",
    "type": "页面类型（可选：concept 概念 / howto 教程 / reference 参考 / entity 实体 / summary 总结，默认 summary）",
    "category": "分类（可选，≤50 字符，如 技术/产品/教程）",
    "aliases": ["别名（可选，1-4 个，如英文名/简称，用于多名称检索，每个 ≤50 字符）"],
    "confidence": "质量置信度（可选：high/medium/low，默认 medium；依据原文完整度与自身把握）",
    "sections": [
        {"heading": "小节标题（1-80 字符）",
         "content": "小节内容（20-1000 字符）",
         "source_anchor": "对应原文锚点/行号范围（可选，用于章节级溯源）"}
    ],
    "key_points": ["核心要点（3-6 条，每条 10-200 字符）"],
    "tags": ["标签（2-5 个，每个 1-30 字符，中文或小写英文）"],
    "links": [{"text": "链接文本（必填）", "url": "https://仅收录原文出现过的外链"}],
    "source_note": "来源说明（可选，≤200 字符）",
}


def schema_manifest() -> dict:
    """结构化 Schema 清单（设置中心重设计 G5）：供 /api/llmwiki/schema 查看/高级编辑。

    在既有 WIKI_SCHEMA（提示词描述）之上派生结构化字段定义，编译消费方可从
    runtime_settings['compile_advanced'] 覆盖 constr 约束区间——行为不变。
    """
    from .. import runtime_settings
    ca = runtime_settings.get("compile_advanced")
    if not isinstance(ca, dict):
        ca = {}
    return {
        "fields": [
            {"name": "title", "type": "string", "required": True,
             "constraints": "1-100 字符", "desc": WIKI_SCHEMA["title"]},
            {"name": "summary", "type": "string", "required": True,
             "constraints": f"单语句 {ca.get('summary_len', 160)} 字左右", "desc": WIKI_SCHEMA["summary"]},
            {"name": "type", "type": "enum(concept/howto/reference/entity/summary)",
             "required": False, "constraints": "默认 summary", "desc": WIKI_SCHEMA["type"]},
            {"name": "category", "type": "string", "required": False,
             "constraints": "≤50 字符", "desc": WIKI_SCHEMA["category"]},
            {"name": "aliases", "type": "string[]", "required": False,
             "constraints": f"1-{ca.get('aliases_max', 5)} 个", "desc": WIKI_SCHEMA["aliases"]},
            {"name": "confidence", "type": "enum(high/medium/low)", "required": False,
             "constraints": "默认 medium", "desc": WIKI_SCHEMA["confidence"]},
            {"name": "sections", "type": "{heading,content,source_anchor}[]", "required": False,
             "constraints": f"≤{ca.get('sections_max', 8)} 个小节", "desc": "小节标题 + 内容 + 原文锚点"},
            {"name": "key_points", "type": "string[]", "required": False,
             "constraints": (f"{ca.get('key_points_min', 3)}-{ca.get('key_points_max', 8)} 条"),
             "desc": WIKI_SCHEMA["key_points"]},
            {"name": "tags", "type": "string[]", "required": False,
             "constraints": f"{ca.get('tags_min', 1)}-{ca.get('tags_max', 5)} 个", "desc": WIKI_SCHEMA["tags"]},
            {"name": "links", "type": "{text,url}[]", "required": False,
             "constraints": "仅收录原文外链", "desc": WIKI_SCHEMA["links"]},
            {"name": "source_note", "type": "string", "required": False,
             "constraints": "≤200 字符", "desc": WIKI_SCHEMA["source_note"]},
        ],
        "example": _SCHEMA_EXAMPLE,
        "frontmatter_rules": ("frontmatter 字段：title/type/sources/related/created/updated/"
                              "confidence/summary；summary 需为单语句放入 frontmatter"),
        "compile_advanced": ca,
    }

# DeepSeek json_object 官方建议：prompt 内给出输出样例，降低格式漂移
_SCHEMA_EXAMPLE = """{
  "title": "RAG 混合检索",
  "summary": "RAG 结合向量检索与关键词检索，通过 RRF 融合提升召回准确率，兼顾语义与精确匹配。",
  "type": "concept",
  "category": "技术",
  "aliases": ["混合检索", "Hybrid RAG"],
  "confidence": "high",
  "sections": [
    {"heading": "原理", "content": "向量检索捕捉语义相似，BM25 捕捉精确关键词命中，两者互补。", "source_anchor": "第 2 节"},
    {"heading": "融合策略", "content": "RRF 只依赖两路结果的排名而非原始分数，天然免疫量纲差异。", "source_anchor": "第 3 节"}
  ],
  "key_points": ["向量与关键词互补召回", "RRF 依赖排名不依赖分数"],
  "tags": ["rag", "检索"],
  "links": [{"text": "RRF 论文", "url": "https://example.com/rrf"}],
  "source_note": "编译自《检索增强生成实践》"
}"""


def _extract_text(path: Path) -> tuple[str, str]:
    """返回 (text, format)。PDF 无依赖时降级提示。"""
    ext = path.suffix.lower()
    if ext in (".md", ".markdown", ".txt"):
        return path.read_text(encoding="utf-8", errors="ignore"), "txt"
    if ext == ".pdf":
        try:
            from pypdf import PdfReader  # 可选依赖
            reader = PdfReader(str(path))
            return "\n".join(p.extract_text() or "" for p in reader.pages), "pdf"
        except Exception:  # noqa: BLE001
            return f"[PDF 未提取：需要安装 pypdf] 文件名：{path.name}", "pdf"
    return "", ext


def _safe_copy(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() != dst.resolve():
        dst.write_bytes(src.read_bytes())
    return dst


def _read_meta(doc_id: str) -> dict[str, Any] | None:
    from ..db import database as db
    with db.db() as con:
        row = con.execute("SELECT * FROM llmwiki_docs WHERE id=?", (doc_id,)).fetchone()
        return dict(row) if row else None


def _write_meta(meta: dict[str, Any]) -> None:
    from ..db import database as db
    with db.db() as con:
        con.execute(
            """INSERT INTO llmwiki_docs
                 (id,name,source_path,format,status,compiled,compiled_hash,body_hash,chunk_count,wiki_title,error,created_at,updated_at)
               VALUES(:id,:name,:source_path,:format,:status,:compiled,:compiled_hash,:body_hash,:chunk_count,:wiki_title,:error,:created_at,:updated_at)
               ON CONFLICT(id) DO UPDATE SET
                 name=excluded.name, source_path=excluded.source_path, format=excluded.format,
                 status=excluded.status, compiled=excluded.compiled, compiled_hash=excluded.compiled_hash,
                 body_hash=excluded.body_hash, chunk_count=excluded.chunk_count, wiki_title=excluded.wiki_title,
                 error=excluded.error, updated_at=excluded.updated_at""",
            {**meta, "compiled": meta.get("compiled", 0),
             "compiled_hash": meta.get("compiled_hash"),
             "updated_at": meta.get("updated_at") or ts_utcnow()},
        )


def ts_utcnow() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _index_raw_fts(doc_id: str, title: str, text: str) -> None:
    """原文全文索引（G5 兜底）：原文不进向量库，仅建 FTS 供编译摘要未覆盖的细节召回。"""
    from ..db import database as db
    with db.db() as con:
        con.execute("DELETE FROM fts5_wiki_raw WHERE doc_id=?", (doc_id,))
        con.execute("INSERT INTO fts5_wiki_raw(doc_id,title,body) VALUES(?,?,?)",
                    (doc_id, title[:200], text))


def _delete_raw_fts(doc_id: str) -> None:
    from ..db import database as db
    with db.db() as con:
        con.execute("DELETE FROM fts5_wiki_raw WHERE doc_id=?", (doc_id,))


def ingest_item(raw_path: Path, copy: bool = True, track: str = "auto") -> dict[str, Any]:
    """阶段 1 摄入（零 token）：按类型判定分流，直切入库，不调 LLM。

    - 表格类（xlsx/csv）→ 结构化直切，status=ready；
    - 文字类（md/txt/pdf 文本）→ 转 Markdown 直切入库，status=pending_compile（等待用户确认编译）；
    - track 参数为前端类型覆盖入口：'compile' 强制走编译轨，'raw_cut' 强制直切（G7 可覆盖）。
    - body_hash 相同且状态稳定时增量跳过（复用既有索引，省算力）。
    """
    root = settings.llmwiki_raw_dir.resolve()
    resolved = raw_path.resolve()
    if resolved == root or root in resolved.parents:
        # 文件已在 raw 树内（指定文件夹导入 / 重摄入）→ 原地摄入，
        # 否则会把它拍平到根目录，丢掉真实子目录归属（doc_id 也随之改变）
        dest = resolved
    else:
        # 库源真相在 raw_dir：外部文件一律复制进来
        dest = _safe_copy(raw_path, settings.llmwiki_raw_dir / raw_path.name)

    # 表格类文件 → 直切轨（结构化表格块）
    if table_util.is_table_file(dest):
        return _ingest_table(dest)

    text, fmt = _extract_text(dest)
    if fmt == "pdf" and text.startswith("[PDF 未提取"):
        # pypdf 缺失或解析失败：内容无价值，标记失败（不产生垃圾块）
        return _write_failed("", dest.name, dest, fmt, "PDF 文本提取失败（需安装 pypdf）")

    doc_id = _stable_id(dest)
    title = _kopp_title(dest, text)
    new_hash = _hash(text)
    rel = str(dest.relative_to(settings.llmwiki_raw_dir))

    existing = _read_meta(doc_id)
    if existing and existing["status"] in (_STATUS_READY, _STATUS_COMPILED, _STATUS_PENDING_COMPILE) \
            and existing["body_hash"] == new_hash:
        # 内容未变 → 复用既有索引，返回现有信息（增量跳过）
        return {"id": doc_id, "name": dest.name, "format": fmt,
                "status": existing["status"], "compiled": existing["compiled"],
                "chunk_count": existing["chunk_count"],
                "wiki_title": existing["wiki_title"] or title, "meta": {"skipped": True}}

    # 阶段 1：直切（零 token）→ 全部内容立即可检索
    chunks = chunker.chunk_document(text, int(runtime_settings.get("chunk_size")),
                                    int(runtime_settings.get("chunk_overlap")))
    vecs = embedder.embed_batch([c.content for c in chunks])
    metas = []
    for c in chunks:
        metas.append({"source_type": "llmwiki", "source_id": doc_id,
                      "source_path": rel, "source_content": c.content,
                      "source_chunk_id": c.seq, "title": title,
                      "kind": KIND_RAW_CUT, "compiled": 0, **c.meta})
    _write_meta({"id": doc_id, "name": dest.name, "source_path": rel, "format": fmt,
                 "status": _STATUS_INDEXING, "compiled": 0, "body_hash": new_hash, "chunk_count": 0,
                 "wiki_title": title, "error": None,
                 "created_at": (existing or {}).get("created_at") or ts_utcnow()})
    try:
        _vector_storage.delete(doc_id)
        _vector_storage.add(doc_id, KIND_RAW_CUT,
                                     [(c.content, m, v) for c, m, v in zip(chunks, metas, vecs)])
    except Exception as e:  # noqa: BLE001
        _write_meta({"id": doc_id, "name": dest.name, "source_path": rel, "format": fmt,
                     "status": _STATUS_FAILED, "compiled": 0, "body_hash": new_hash, "chunk_count": 0,
                     "wiki_title": title, "error": str(e),
                     "created_at": (existing or {}).get("created_at") or ts_utcnow()})
        raise

    # 文字类默认进入待编译状态；track='raw_cut' 时用户强制直切（ready）
    status = _STATUS_READY if track == "raw_cut" else _STATUS_PENDING_COMPILE
    _index_raw_fts(doc_id, title, text)
    _write_meta({"id": doc_id, "name": dest.name, "source_path": rel, "format": fmt,
                 "status": status, "compiled": 0, "body_hash": new_hash, "chunk_count": len(chunks),
                 "wiki_title": title, "error": None,
                 "created_at": (existing or {}).get("created_at") or ts_utcnow()})
    return {"id": doc_id, "name": dest.name, "format": fmt,
            "status": status, "compiled": 0, "chunk_count": len(chunks),
            "wiki_title": title, "meta": {"skipped": False}}


def _ingest_table(dest: Path) -> dict[str, Any]:
    """表格直切轨：xlsx/csv → 结构化表格块（表头绑定行级切分）→ raw_cut 向量化。"""
    doc_id = _stable_id(dest)
    rel = str(dest.relative_to(settings.llmwiki_raw_dir))
    new_hash = _hash(dest.read_bytes().hex())
    existing = _read_meta(doc_id)
    if existing and existing["status"] in (_STATUS_READY, _STATUS_COMPILED) \
            and existing["body_hash"] == new_hash:
        return {"id": doc_id, "name": dest.name, "format": "xlsx/csv",
                "status": existing["status"], "compiled": existing["compiled"],
                "chunk_count": existing["chunk_count"],
                "wiki_title": existing["wiki_title"] or dest.stem, "meta": {"skipped": True}}

    cs = int(runtime_settings.get("chunk_size"))
    tables = table_util.extract_tables(dest)
    blocks: list[dict] = []
    for t in tables:
        blocks.extend(table_util.table_chunks(t, chunk_size=cs))
    if not blocks:
        return _write_failed(doc_id, dest.name, dest, "xlsx/csv", "表格解析为空")

    vecs = embedder.embed_batch([b["content"] for b in blocks])
    metas = []
    for b in blocks:
        metas.append({"source_type": "llmwiki", "source_id": doc_id,
                      "source_path": rel, "source_content": b["content"],
                      "source_chunk_id": 0, "title": dest.stem,
                      "kind": KIND_RAW_CUT, "compiled": 0, "is_table": 1, **b["meta"]})
    _write_meta({"id": doc_id, "name": dest.name, "source_path": rel, "format": "xlsx/csv",
                 "status": _STATUS_INDEXING, "compiled": 0, "body_hash": new_hash, "chunk_count": 0,
                 "wiki_title": dest.stem, "error": None,
                 "created_at": (existing or {}).get("created_at") or ts_utcnow()})
    try:
        _vector_storage.delete(doc_id)
        _vector_storage.add(doc_id, KIND_RAW_CUT,
                                     [(b["content"], m, v) for b, m, v in zip(blocks, metas, vecs)])
    except Exception as e:  # noqa: BLE001
        return _write_failed(doc_id, dest.name, dest, "xlsx/csv", str(e))

    _index_raw_fts(doc_id, dest.stem, table_util.tables_to_text(tables))
    _write_meta({"id": doc_id, "name": dest.name, "source_path": rel, "format": "xlsx/csv",
                 "status": _STATUS_READY, "compiled": 0, "body_hash": new_hash, "chunk_count": len(blocks),
                 "wiki_title": dest.stem, "error": None,
                 "created_at": (existing or {}).get("created_at") or ts_utcnow()})
    return {"id": doc_id, "name": dest.name, "format": "xlsx/csv",
            "status": _STATUS_READY, "compiled": 0, "chunk_count": len(blocks),
            "wiki_title": dest.stem, "meta": {"skipped": False}}


def _write_failed(doc_id: str, name: str, path: Path, fmt: str, error: str) -> dict[str, Any]:
    rel = str(path.relative_to(settings.llmwiki_raw_dir)) if path.is_relative_to(settings.llmwiki_raw_dir) else path.name
    _write_meta({"id": doc_id or _stable_id(path), "name": name, "source_path": rel, "format": fmt,
                 "status": _STATUS_FAILED, "compiled": 0, "body_hash": _hash(path.read_bytes().hex()),
                 "chunk_count": 0, "wiki_title": path.stem, "error": error,
                 "created_at": ts_utcnow()})
    return {"id": doc_id or _stable_id(path), "name": name, "format": fmt,
            "status": _STATUS_FAILED, "compiled": 0, "chunk_count": 0,
            "wiki_title": path.stem, "meta": {"error": error}}


def _kopp_title(path: Path, text: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    if m:
        return m.group(1).strip()[:120]
    return path.stem


def _yaml_scalar(s: str) -> str:
    """frontmatter 标量安全化：单行化 + 双引号包裹，防换行/冒号注入破坏 YAML。"""
    return '"' + " ".join(str(s).split()).replace('"', "'")[:200] + '"'


def _yaml_list(items: list[str]) -> str:
    """frontmatter 数组安全化：过滤含 YAML 敏感字符（逗号/方括号/换行）的项。"""
    safe = [i for i in items if i and not any(c in i for c in ",[]\n")]
    return "[" + ", ".join(safe) + "]"


def _safe_filename(s: str) -> str:
    """文件名安全化：剔除 Windows 非法字符与控制符，防 LLM 标题导致写盘崩溃。"""
    s = "".join(c for c in str(s) if c not in '<>:"/\\|?*' and c >= " ")
    s = s.strip(" .")
    return s[:40] or "wiki"


def _write_wiki_entry(doc_id: str, entry: dict[str, Any], raw_name: str) -> Path:
    """按词条 Schema 渲染 wiki/*.md（frontmatter + 结构化正文），返回词条文件。"""
    title = (entry.get("title") or "").strip()[:120] or raw_name
    tags = entry.get("tags") or []
    category = (entry.get("category") or "").strip()
    entry_type = entry.get("type") or "summary"
    aliases = entry.get("aliases") or []
    confidence = entry.get("confidence") or "medium"
    summary = entry.get("summary") or ""
    fm = (
        f"---\nid: {doc_id}\nkind: compiled\ntitle: {_yaml_scalar(title)}\n"
        f"type: {entry_type}\ncategory: {_yaml_scalar(category or '未分类')}\n"
        f"summary: {_yaml_scalar(summary)}\n"
        f"aliases: {_yaml_list(aliases)}\nconfidence: {confidence}\n"
        f"source_doc_id: {doc_id}\ncompiled_at: {ts_utcnow()}\n"
        f"tags: {_yaml_list(tags)}\n---\n"
    )
    body = f"# {title}\n\n> {entry.get('summary', '')}\n"
    for s in entry.get("sections") or []:
        heading = (s.get("heading") or "").strip()
        content = (s.get("content") or "").strip()
        if heading and content:
            body += f"\n## {heading}\n\n{content}\n"
    for p in entry.get("key_points") or []:
        body += f"\n- {p}\n"
    for l in entry.get("links") or []:
        text, url = (l.get("text") or "").strip(), (l.get("url") or "").strip()
        if text and url:
            body += f"\n- [{text}]({url})\n"
    note = (entry.get("source_note") or "").strip()
    if note:
        body += f"\n## 来源\n\n{note}（原文：`{raw_name}`）\n"
    path = settings.llmwiki_wiki_dir / f"{_safe_filename(title)}-{doc_id[:6]}.md"
    path.write_text(fm + body, encoding="utf-8")
    return path


def _entry_to_text(entry: dict[str, Any]) -> str:
    """词条正文（去 frontmatter），作为 compiled 块的分块向量化源。"""
    title = entry.get("title") or ""
    parts = [f"# {title}", entry.get("summary", "")]
    for a in entry.get("aliases") or []:
        parts.append(f"别名：{a}")
    for s in entry.get("sections") or []:
        parts.append(f"## {s.get('heading', '')}\n{s.get('content', '')}")
    for p in entry.get("key_points") or []:
        parts.append(f"- {p}")
    for l in entry.get("links") or []:
        parts.append(f"- {l.get('text', '')}: {l.get('url', '')}")
    if entry.get("source_note"):
        parts.append(f"来源：{entry['source_note']}")
    return "\n\n".join(parts)


def _extract_json(raw: str) -> str:
    """第一层容错：提取 ```json 代码块 / 去 fence / 截取首个 { 到末尾 }。"""
    s = (raw or "").strip()
    if not s:
        return ""
    if s.startswith("```"):
        body = s.strip("`").lstrip()
        i = body.find("\n")
        if i >= 0:
            body = body[i + 1:]
        s = body.strip()
    i, j = s.find("{"), s.rfind("}")
    if 0 <= i < j:
        return s[i:j + 1]
    return s


def _sanitize_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """按 Schema 做宽松校验/归一（类型、长度、数量约束；非法项过滤而非硬失败）。

    调研结论：后端校验用代码层规则，不依赖前端或 LLM 保证字段质量。
    """
    out: dict[str, Any] = {}
    out["title"] = str(entry.get("title") or "").strip()[:100]
    out["summary"] = str(entry.get("summary") or "").strip()[:300]
    # type/aliases/confidence：LLM Wiki frontmatter 实践的落地字段（调研见 WIKI_SCHEMA 注释）
    entry_type = str(entry.get("type") or "").strip().lower()[:20]
    out["type"] = entry_type if entry_type in ("concept", "howto", "reference", "entity", "summary") else "summary"
    out["category"] = str(entry.get("category") or "").strip()[:50]
    aliases: list[str] = []
    seen_alias: set[str] = set()
    for a in entry.get("aliases") or []:
        a = str(a).strip()[:50]
        if a and a not in seen_alias:
            seen_alias.add(a)
            aliases.append(a)
    out["aliases"] = aliases[:4]
    conf = str(entry.get("confidence") or "medium").strip().lower()
    out["confidence"] = conf if conf in ("high", "medium", "low") else "medium"
    sections: list[dict[str, str]] = []
    for s in entry.get("sections") or []:
        if not isinstance(s, dict):
            continue
        h = str(s.get("heading") or "").strip()[:80]
        c = str(s.get("content") or "").strip()[:1000]
        if h and len(c) >= 10:
            sec: dict[str, str] = {"heading": h, "content": c}
            a = str(s.get("source_anchor") or "").strip()[:80]
            if a:
                sec["source_anchor"] = a
            sections.append(sec)
    out["sections"] = sections[:8]
    key_points = [str(p).strip()[:200] for p in (entry.get("key_points") or [])
                  if str(p).strip() and len(str(p).strip()) >= 5]
    out["key_points"] = key_points[:8]
    tags: list[str] = []
    seen: set[str] = set()
    for t in entry.get("tags") or []:
        t = str(t).strip().lower()[:30]
        if t and t not in seen:
            seen.add(t)
            tags.append(t)
    out["tags"] = tags[:8]
    links: list[dict[str, str]] = []
    for l in entry.get("links") or []:
        if not isinstance(l, dict):
            continue
        t = str(l.get("text") or "").strip()[:100]
        u = str(l.get("url") or "").strip()
        if t and u.startswith(("http://", "https://")):
            links.append({"text": t, "url": u})
    out["links"] = links[:10]
    out["source_note"] = str(entry.get("source_note") or "").strip()[:200]
    return out


def _compile_entry(text: str, title: str) -> dict[str, Any] | None:
    """LLM 按词条 Schema 编译（structured output）。

    容错三层（调研结论）：1) 提取 ```json fence / 截断修复；2) 带错误回传重试一次；
    3) 仍失败返回 None（调用方降级为直切内容可用）。
    """
    schema_desc = json.dumps(WIKI_SCHEMA, ensure_ascii=False, indent=1)
    sys_prompt = (
        "你是个人知识库的词条编译员。将用户提供的原文编译为结构化知识词条。"
        "必须严格按给定 JSON Schema 输出一个 JSON 对象，不要输出任何多余文字，不要用 Markdown 代码块包裹。\n"
        f"JSON Schema：\n{schema_desc}\n\n"
        f"JSON 示例：\n{_SCHEMA_EXAMPLE}\n\n"
        "要求：title 必填；summary 必填且 30-300 字；sections 按原文结构整理 2-6 节，"
        "每节 content 20-1000 字符；key_points 3-6 条；tags 2-5 个；"
        "links 仅当原文含相关外链时给出，URL 必须来自原文。"
    )
    user = f"词条标题：{title}\n\n原文（可能被截断）：\n{text[:12000]}\n\n请输出 JSON。"
    for attempt in range(2):
        try:
            raw = llm_adapter.chat(
                [{"role": "system", "content": sys_prompt},
                 {"role": "user", "content": user}],
                json_mode=True, max_tokens=4000,
            )
        except Exception:  # noqa: BLE001（熔断/超时/网络：编译失败，由调用方降级）
            return None
        entry = _parse_entry(raw, text, title)
        if entry is not None:
            return entry
        # 第二层：把失败原因回传，请求修复后重试一次
        user = ("上次输出无法解析：不是合法 JSON，或缺少必填字段（title/summary）。"
                "请严格按 JSON Schema 重新输出一个纯 JSON 对象，不要任何多余文字。\n"
                f"词条标题：{title}\n\n原文：\n{text[:12000]}\n\n请输出 JSON。")
    return None


def _parse_entry(raw: str, text: str, title: str) -> dict[str, Any] | None:
    try:
        entry = json.loads(_extract_json(raw))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(entry, dict):
        return None
    entry = _sanitize_entry(entry)
    if not entry["title"] or not entry["summary"]:
        return None
    entry.setdefault("title", title)
    return entry


def _find_raw(doc_id: str) -> Path | None:
    for f in settings.llmwiki_raw_dir.rglob("*"):
        if f.is_file() and _stable_id(f) == doc_id:
            return f
    return None


def compile_doc(doc_id: str, force: bool = False) -> dict[str, Any]:
    """阶段 2：用户确认编译。LLM 按 Schema 编译 → 写词条 → compiled 块向量化 → superseded 原直切。

    - 未配置 LLM：保持 pending_compile 并返回原因（不抛异常，摄入可用性不受损）；
    - LLM 失败/输出无法解析：status=failed，raw_cut 直切块继续可用（G6 降级）；
    - force=True 时对已编译词条重编译（更新词条与 compiled 块）。
    """
    meta = _read_meta(doc_id)
    if not meta:
        raise KeyError(doc_id)
    if meta["status"] == _STATUS_COMPILED and not force:
        return {"id": doc_id, "status": _STATUS_COMPILED, "compiled": 1, "skipped": True,
                "wiki_title": meta.get("wiki_title") or ""}
    if meta["status"] == _STATUS_FAILED and not force:
        return {"id": doc_id, "status": _STATUS_FAILED, "compiled": 0, "skipped": True,
                "error": meta.get("error") or "摄入失败，无法编译"}
    if not llm_adapter.has_llm():
        return {"id": doc_id, "status": _STATUS_PENDING_COMPILE, "compiled": 0,
                "error": "未配置 LLM API Key，无法编译（内容仍可直切检索）"}

    raw = _find_raw(doc_id)
    if raw is None:
        return {"id": doc_id, "status": _STATUS_FAILED, "compiled": 0,
                "error": "原文文件缺失，无法编译"}
    text, fmt = _extract_text(raw)
    title = meta.get("wiki_title") or _kopp_title(raw, text)

    entry = _compile_entry(text, title)
    if entry is None:
        _write_meta({"id": doc_id, "name": meta["name"], "source_path": meta["source_path"],
                     "format": meta["format"], "status": _STATUS_FAILED, "compiled": 0,
                     "body_hash": meta["body_hash"], "chunk_count": meta["chunk_count"],
                     "wiki_title": title, "error": "LLM 编译失败或输出无法解析（直切内容仍可用）",
                     "created_at": meta["created_at"]})
        return {"id": doc_id, "status": _STATUS_FAILED, "compiled": 0,
                "error": "LLM 编译失败或输出无法解析（直切内容仍可用）"}

    # 渲染词条 + compiled 块向量化
    _write_wiki_entry(doc_id, entry, raw.name)
    body = _entry_to_text(entry)
    chunks = chunker.chunk_document(body, int(runtime_settings.get("chunk_size")),
                                    int(runtime_settings.get("chunk_overlap")))
    rel = meta.get("source_path") or raw.name
    metas = []
    for c in chunks:
        metas.append({"source_type": "llmwiki", "source_id": doc_id,
                      "source_path": rel, "source_content": c.content,
                      "source_chunk_id": c.seq, "title": entry.get("title") or title,
                      "kind": KIND_COMPILED, "compiled": 1,
                      "source_doc_id": doc_id, "source_file": raw.name})
    try:
        vecs = embedder.embed_batch([c.content for c in chunks])
        _vector_storage.delete_kind(doc_id, KIND_COMPILED)  # force 重编译先清旧块
        _vector_storage.add(doc_id, KIND_COMPILED,
                                     [(c.content, m, v) for c, m, v in zip(chunks, metas, vecs)])
        _vector_storage.mark_superseded(doc_id, KIND_RAW_CUT)  # 同源直切块让位，防重复
    except Exception as e:  # noqa: BLE001（向量化失败：词条已落盘，状态失败，直切仍可用）
        _write_meta({"id": doc_id, "name": meta["name"], "source_path": meta["source_path"],
                     "format": meta["format"], "status": _STATUS_FAILED, "compiled": 0,
                     "body_hash": meta["body_hash"], "chunk_count": meta["chunk_count"],
                     "wiki_title": title, "error": f"向量化失败：{e}",
                     "created_at": meta["created_at"]})
        return {"id": doc_id, "status": _STATUS_FAILED, "compiled": 0, "error": f"向量化失败：{e}"}

    compiled_hash = _hash(json.dumps(entry, ensure_ascii=False))
    _write_meta({"id": doc_id, "name": meta["name"], "source_path": meta["source_path"],
                 "format": meta["format"], "status": _STATUS_COMPILED, "compiled": 1,
                 "compiled_hash": compiled_hash, "body_hash": meta["body_hash"],
                 "chunk_count": len(chunks), "wiki_title": title, "error": None,
                 "created_at": meta["created_at"]})
    return {"id": doc_id, "status": _STATUS_COMPILED, "compiled": 1, "chunk_count": len(chunks),
            "wiki_title": title, "meta": {"compiled_hash": compiled_hash}}


def compile_docs(doc_ids: list[str], force: bool = False) -> dict[str, Any]:
    """批量确认编译（逐个独立，互不阻塞）。"""
    items = []
    for did in doc_ids:
        try:
            items.append(compile_doc(did, force=force))
        except KeyError:
            items.append({"id": did, "status": "missing", "compiled": 0, "error": "词条不存在"})
        except Exception as e:  # noqa: BLE001
            items.append({"id": did, "status": _STATUS_FAILED, "compiled": 0, "error": str(e)})
    ok = sum(1 for i in items if i.get("status") == _STATUS_COMPILED)
    return {"compiled": ok, "failed": len(items) - ok, "items": items}


def ingest_files(paths: list[Path], copy: bool = True) -> dict[str, Any]:
    accepted, skipped = 0, 0
    items = []
    for p in paths:
        if not p.is_file():
            skipped += 1
            continue
        try:
            r = ingest_item(p, copy=copy)
            accepted += 1
            items.append(r)
        except Exception as e:  # noqa: BLE001
            skipped += 1
            items.append({"id": "", "name": p.name, "format": p.suffix.lstrip("."),
                          "status": "failed", "chunk_count": 0, "wiki_title": "",
                          "meta": {"error": str(e)}})
    return {"accepted": accepted, "skipped": skipped, "items": items}


def ingest_folder(folder: Path) -> dict[str, Any]:
    files = [p for p in folder.rglob("*") if p.is_file()
             and p.suffix.lower() in (".md", ".markdown", ".txt", ".pdf")]
    return ingest_files(files, copy=False)


def list_wiki_docs() -> list[dict[str, Any]]:
    from ..db import database as db
    out = []
    rows: dict[str, dict] = {}
    with db.db() as con:
        for r in con.execute("SELECT * FROM llmwiki_docs").fetchall():
            rows[r["id"]] = dict(r)
    for f in settings.llmwiki_raw_dir.rglob("*"):
        if not f.is_file():
            continue
        doc_id = _stable_id(f)
        meta = rows.get(doc_id)
        if meta and meta.get("status") != "pending":
            status = meta["status"]
            chunk_count = meta["chunk_count"] or 0
            compiled = bool(meta.get("compiled"))
            title = meta["wiki_title"] or _title_of(f, doc_id)
            # 时间戳随 meta 一并下发：驱动前端「时间线」视图（P5），无需额外接口
            extra = {"created_at": meta.get("created_at", ""),
                     "updated_at": meta.get("updated_at", "")}
            if meta.get("error"):
                extra["error"] = meta["error"]
        else:
            status = "pending"          # 原始文件在、但从未成功摄入 → 待索引
            chunk_count = 0
            compiled = False
            title = _title_of(f, doc_id)
            extra = {}
        out.append({"id": doc_id, "name": f.name, "format": f.suffix.lstrip("."),
                    "status": status, "compiled": compiled, "chunk_count": chunk_count,
                    "wiki_title": title, "kind": _status_kind(status, compiled),
                    # 所属文件夹（`llmwiki/raw` 下的真实子目录；根目录空 = 未归类）
                    "folder": fs_folders.folder_of(
                        str(f.relative_to(settings.llmwiki_raw_dir)).replace("\\", "/")),
                    "meta": extra})
    return out


# ---- 文件夹（真实子目录）：左栏只展示文件夹，文件在中栏浏览器里查看/排序 ----
def list_wiki_folders() -> list[dict]:
    return fs_folders.sub_dirs(settings.llmwiki_raw_dir)


def create_wiki_folder(name: str, parent: str = "") -> dict:
    settings.ensure_dirs()
    return fs_folders.make_dir(settings.llmwiki_raw_dir, name, parent)


def delete_wiki_folder(rel: str) -> None:
    fs_folders.remove_dir(settings.llmwiki_raw_dir, rel)


def rename_wiki_folder(rel: str, name: str) -> dict:
    """重命名词条文件夹（真实目录），并迁移其下所有词条的派生 doc_id。

    与 move_wiki_doc 同一个坑：doc_id 由绝对路径派生，目录一改名，子树里
    每个文件的 id 都会变。这里先落盘改名，再逐个迁移派生数据，
    保住编译状态与向量，避免「改名即重建索引」白烧 embedding。
    """
    base = settings.llmwiki_raw_dir
    # 改名前的旧 id 快照（必须在 rename 之前算，之后路径就不存在了）
    old: list[tuple[str, str]] = []
    src_dir = fs_folders.resolve_dir(base, rel)
    if src_dir.is_dir():
        for f in src_dir.rglob("*"):
            if f.is_file():
                r = str(f.relative_to(base)).replace("\\", "/")
                old.append((r, _stable_id(f)))
    res = fs_folders.rename_dir(base, rel, name)
    new_prefix = res["path"]
    for old_rel, old_id in old:
        rest = old_rel[len(fs_folders.norm_folder(rel)):].lstrip("/")
        new_rel = f"{new_prefix}/{rest}" if rest else new_prefix
        new_id = stable_id_for_rel(new_rel)
        if new_id != old_id:
            _migrate_doc_id(old_id, new_id, new_rel)
    return res


def stable_id_for_rel(rel: str) -> str:
    """由相对路径推导 doc_id（与 _stable_id 同口径：绝对路径）。"""
    return _stable_id(settings.llmwiki_raw_dir / rel)


def move_wiki_doc(doc_id: str, folder: str) -> dict:
    """把词条原文移入目标文件夹（真实落盘），并迁移派生索引里的 doc_id。

    为什么不能只搬文件：`_stable_id` 由**绝对路径**派生，移动后 id 必然变化；
    若不迁移，向量块 / FTS / 元数据全部落空（词条会退化成「从未摄入」）。
    所以这里同步改写派生行（chunks / llmwiki_docs / fts / manifest），
    保住编译状态与既有向量，无需重新调用 embedding。
    """
    src = None
    for f in settings.llmwiki_raw_dir.rglob("*"):
        if f.is_file() and _stable_id(f) == doc_id:
            src = f
            break
    if src is None:
        raise KeyError(doc_id)
    dest = fs_folders.move_file(
        settings.llmwiki_raw_dir,
        str(src.relative_to(settings.llmwiki_raw_dir)).replace("\\", "/"),
        folder,
    )
    new_id = _stable_id(dest)
    rel = str(dest.relative_to(settings.llmwiki_raw_dir)).replace("\\", "/")
    if new_id != doc_id:
        _migrate_doc_id(doc_id, new_id, rel)
    return {"id": new_id, "name": dest.name, "folder": fs_folders.folder_of(rel)}


def _migrate_doc_id(old_id: str, new_id: str, rel: str) -> None:
    """把某词条的全部派生数据从旧 id 挂到新 id（只改键，不重算向量）。"""
    from ..db import database as db
    with db.db() as con:
        row = con.execute("SELECT * FROM llmwiki_docs WHERE id=?", (old_id,)).fetchone()
        if row:
            m = dict(row)
            con.execute("DELETE FROM llmwiki_docs WHERE id=?", (old_id,))
            con.execute(
                """INSERT INTO llmwiki_docs
                     (id,name,source_path,format,status,compiled,compiled_hash,body_hash,chunk_count,wiki_title,error,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (new_id, m["name"], rel, m["format"], m["status"], m["compiled"],
                 m["compiled_hash"], m["body_hash"], m["chunk_count"], m["wiki_title"],
                 m["error"], m["created_at"], ts_utcnow()))
        con.execute("UPDATE chunks SET doc_id=? WHERE doc_id=?", (new_id, old_id))
        # 分块 meta 内也缓存了 source_id / source_path，必须一并改写，否则详情里的来源会指向旧路径
        for r in con.execute("SELECT id,meta FROM chunks WHERE doc_id=?", (new_id,)).fetchall():
            meta = json.loads(r["meta"] or "{}")
            if meta.get("source_id") == old_id:
                meta["source_id"] = new_id
            if meta.get("source_path"):
                meta["source_path"] = rel
            con.execute("UPDATE chunks SET meta=? WHERE id=?",
                        (json.dumps(meta, ensure_ascii=False), r["id"]))
        con.execute("UPDATE fts5_wiki_raw SET doc_id=? WHERE doc_id=?", (new_id, old_id))
        # manifest 记录的是「相对数据根的路径」，移动后要跟着改，增量重建才不会重复索引
        con.execute("UPDATE index_manifest SET doc_id=?, path=? WHERE doc_id=?",
                    (new_id, "llmwiki/raw/" + rel, old_id))
    _migrate_wiki_entry(old_id, new_id)


def _migrate_wiki_entry(old_id: str, new_id: str) -> None:
    """已编译词条（`llmwiki/wiki/*.md`）frontmatter 里的 id 同步改写。"""
    for w in settings.llmwiki_wiki_dir.rglob("*.md"):
        try:
            text = w.read_text(encoding="utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        if not re.search(rf"^id:\s*{re.escape(old_id)}$", text, re.MULTILINE):
            continue
        text = text.replace(f"id: {old_id}", f"id: {new_id}")
        text = text.replace(f"source_doc_id: {old_id}", f"source_doc_id: {new_id}")
        w.write_text(text, encoding="utf-8")
        break


def _status_kind(status: str, compiled: bool) -> str:
    """前端徽标语义：compiled=已编译 / pending_compile=待编译 / ready=直切 / failed=失败。"""
    if compiled or status == _STATUS_COMPILED:
        return "compiled"
    if status == _STATUS_PENDING_COMPILE:
        return "pending_compile"
    if status == _STATUS_READY:
        return "raw_cut"
    return status  # pending / indexing / failed


def delete_wiki_doc(doc_id: str) -> bool:
    """删除词条：原始文件 + 向量 + 整理后词条 + 元数据。"""
    found = False
    for f in settings.llmwiki_raw_dir.rglob("*"):
        if f.is_file() and _stable_id(f) == doc_id:
            f.unlink(missing_ok=True)
            found = True
            break
    if found:
        _vector_storage.delete(doc_id)
        _delete_raw_fts(doc_id)
    for w in settings.llmwiki_wiki_dir.rglob("*.md"):
        try:
            text = w.read_text(encoding="utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        m = re.search(r"^id:\s*(\w+)$", text, re.MULTILINE)
        if m and m.group(1) == doc_id:
            w.unlink(missing_ok=True)
            found = True
            break
    from ..db import database as db
    with db.db() as con:
        con.execute("DELETE FROM llmwiki_docs WHERE id=?", (doc_id,))
    return found


def _stable_id(path: Path) -> str:
    return uuid.uuid5(uuid.NAMESPACE_URL, str(path)).hex


def _title_of(path: Path, doc_id: str) -> str:
    try:
        text, _ = _extract_text(path)
        return _kopp_title(path, text)
    except Exception:  # noqa: BLE001
        return path.stem


def read_wiki_entries() -> list[dict[str, Any]]:
    """wiki 词条层浏览（Raw→Wiki 的整理后词条）。"""
    entries = []
    for f in settings.llmwiki_wiki_dir.rglob("*.md"):
        text = f.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"^title:\s*(.+)$", text, re.MULTILINE)
        entries.append({"title": m.group(1).strip() if m else f.stem,
                        "content": _strip_frontmatter(text)})
    return entries


def wiki_detail(doc_id: str) -> dict[str, Any]:
    """词条详情：原始依据(chunks 溯源) + 关联知识(向量近邻) + 置信度占位。"""
    from ..db import database as db
    meta = _read_meta(doc_id)
    if not meta:
        raise KeyError(doc_id)

    # 原始依据：该词条的分块（来源路径 + 内容片段；compiled 优先展示，raw_cut 仅剩未被取代的）
    chunks: list[dict[str, Any]] = []
    with db.db() as con:
        rows = con.execute(
            "SELECT id,content,meta FROM chunks WHERE doc_id=? AND kind IN ('compiled','raw_cut') ORDER BY seq",
            (doc_id,),
        ).fetchall()
    for r in rows:
        m = json.loads(r["meta"] or "{}")
        if m.get("superseded"):
            continue
        chunks.append({"chunk_id": r["id"],
                       "source_path": m.get("source_path", ""),
                       "content": (r["content"] or "")[:200]})

    # 关联知识：以词条标题向量检索近邻（排除自身）
    related: list[dict[str, Any]] = []
    try:
        qvec = embedder.embed(meta.get("wiki_title") or meta.get("name") or "")
        for h in _vector_storage.search(qvec, kind=[KIND_COMPILED, KIND_RAW_CUT], top_k=6):
            if h.doc_id == doc_id:
                continue
            related.append({"doc_id": h.doc_id,
                            "title": h.meta.get("title", h.doc_id),
                            "score": round(h.score, 3)})
    except Exception:  # noqa: BLE001
        pass

    # 置信度：已编译词条用 LLM 声明的 confidence（frontmatter 质量信号）；
    # 直切轨用「就绪 + 分块数」启发式占位
    confidence: int | None = None
    if meta.get("status") == "compiled":
        confidence = _compiled_confidence(doc_id)
    elif meta.get("status") == "ready":
        confidence = min(92, 60 + len(chunks) * 4) if chunks else 60

    return {
        "id": doc_id,
        "name": meta.get("name", ""),
        "wiki_title": meta.get("wiki_title", ""),
        "status": meta.get("status", "pending"),
        "compiled": bool(meta.get("compiled")),
        "chunk_count": meta.get("chunk_count", 0),
        "compiled_at": meta.get("updated_at") or meta.get("created_at") or "",
        "chunks": chunks,
        "related": related,
        "confidence": confidence,
    }


def _origin_of(name: str) -> tuple[str, str]:
    """来源归类（P5 血缘）：`kb-<id>.md` → 记录；collect 目录同名文件 → 收集；否则本地上传。

    仅做**只读推断**，不写任何状态——血缘完全由既有命名约定 + 文件存在性派生。
    第57轮：收集目录改为真实子目录后，同名文件可能落在任意子文件夹里，
    因此用递归查找（原先只查根目录，会让已归档到文件夹的收集误判成 upload）。
    """
    if name.startswith("kb-") and name.endswith(".md"):
        return "record", name[3:-3]
    # 收集摄入后 raw 统一叫 <stem>.md（可能是 docx/pdf 转来的），
    # 因此按 stem 回找原始文件，把真实相对路径作为血缘引用。
    stem = Path(name).stem
    try:
        if stem:
            for p in settings.collect_dir.rglob("*"):
                if p.is_file() and p.stem == stem:
                    rel = str(p.relative_to(settings.collect_dir.resolve())).replace("\\", "/")
                    return "collect", rel
    except Exception:  # noqa: BLE001
        pass
    return "upload", name


def wiki_lineage(doc_id: str) -> dict[str, Any]:
    """词条血缘（P5）：来源类型 + Raw→Wiki 阶段轨迹，由既有 `superseded` 标记**派生**。

    回答「这个词条从哪来、经过哪几个阶段」：来源（记录/收集/上传）→ Raw 直切（raw_cut）
    → 编译（compiled）；编译成功后同源直切块被标 `superseded`（让位、防重复召回）。
    前端据此画轨迹，不另建血缘表（A1 事实源唯一；派生可重建）。
    """
    from ..db import database as db
    meta = _read_meta(doc_id)
    if not meta:
        raise KeyError(doc_id)
    name = meta.get("name") or ""
    origin, origin_ref = _origin_of(name)
    with db.db() as con:
        rows = con.execute(
            "SELECT kind, meta FROM chunks WHERE doc_id=? AND kind IN (?,?)",
            (doc_id, KIND_COMPILED, KIND_RAW_CUT)).fetchall()
    raw_total = raw_superseded = compiled_n = 0
    for r in rows:
        m = json.loads(r["meta"] or "{}")
        if r["kind"] == KIND_RAW_CUT:
            raw_total += 1
            if m.get("superseded"):
                raw_superseded += 1
        else:
            compiled_n += 1
    return {
        "id": doc_id,
        "name": name,
        "wiki_title": meta.get("wiki_title", ""),
        "status": meta.get("status", "pending"),
        "origin": origin,
        "origin_ref": origin_ref,
        "source_path": meta.get("source_path", ""),
        "stages": {"raw": raw_total, "raw_superseded": raw_superseded, "compiled": compiled_n},
        "created_at": meta.get("created_at", ""),
        "compiled_at": meta.get("updated_at", ""),
    }


def _compiled_confidence(doc_id: str) -> int | None:
    """读取已编译词条 frontmatter 的 confidence 质量信号 → 展示分。"""
    mapping = {"high": 92, "medium": 72, "low": 52}
    for w in settings.llmwiki_wiki_dir.rglob("*.md"):
        try:
            text = w.read_text(encoding="utf-8", errors="ignore")
        except Exception:  # noqa: BLE001
            continue
        m = re.search(r"^id:\s*(\w+)$", text, re.MULTILINE)
        if not m or m.group(1) != doc_id:
            continue
        c = re.search(r"^confidence:\s*(high|medium|low)$", text, re.MULTILINE)
        return mapping.get(c.group(1) if c else "medium")
    return None


def _strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2].strip()
    return text