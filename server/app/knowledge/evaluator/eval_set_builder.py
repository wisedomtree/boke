"""评估集引导生成器（P0 基线）：从真实语料抽取分层候选 query，零 LLM 成本。

为什么需要它：评估集应由「真实问题 + 人工校准」构成，但项目起步阶段没有历史问题日志，
先按文档标题 / 小节标题 / 标识符 / 个人偏好，自动生成一份**可复核的候选集**，
作者在此基础上删改补即可。生成结果只是候选，不冒充人工标注。

分层规则（与 knowledge-evolution-plan §8.1 对齐）：
- identifier：命中版本号、错误码、API/英文标识符；
- personal：来自个人层、且标题/正文含「偏好/习惯/我的/工作流/喜欢/不喜欢」；
- temporal：含「版本/最新/更新/历史/过期/最近」；
- multihop：同一文档的多个标签组合成关系型问题；
- concept：其余来自标题与小节标题的问题。

语料不足时**不虚构**：返回 gap_to_target，等语料增长后再补。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ...db import database as db
from .. import personal_service
from ..constants import KIND_COMPILED, KIND_RAW_CUT
from .metrics import resolve_eval_set

TARGET_DEFAULT = 120

# 小节标题：二到六级；一级标题就是文档标题，不重复出题
_HEADING_RE = re.compile(r"^#{2,6}\s+(.+?)\s*#*\s*$", re.MULTILINE)
# 标识符：v1.2 / API-V2 / snr_x1 / ERR_404 / DeepSeek-V3 等。
# 版本号必须带 v 前缀，避免把正文里的「1.00」这类小数误当标识符。
_IDENT_RE = re.compile(
    r"\b(?:v\d+(?:\.\d+)+|[A-Za-z]+(?:[-_.][A-Za-z0-9]+)+|[A-Z]{2,}[_-]?\d*)\b")
# 文件名后缀：图片/文档/压缩包等不是「可检索的概念」，引导生成时剔除
_FILE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".docx",
             ".pptx", ".xlsx", ".csv", ".zip", ".mp3", ".mp4", ".md", ".html")
_PERSONAL_HINTS = ("偏好", "习惯", "我的", "工作流", "喜欢", "不喜欢", "我常用", "我倾向")
_TEMPORAL_HINTS = ("版本", "最新", "更新", "历史", "过期", "最近", "以前", "曾经", "旧")

# 这些通用词单独成题没有区分度
_STOP_HEADINGS = {"简介", "前言", "总结", "参考", "参考资料", "目录", "背景", "概述"}


def _clean(text: str, limit: int = 60) -> str:
    t = re.sub(r"\s+", " ", (text or "")).strip(" #*-—:：")
    return t[:limit]


def _usable(text: str) -> bool:
    t = _clean(text)
    if len(t) < 4 or len(t) > 60:
        return False
    return t not in _STOP_HEADINGS


def _headings(text: str, limit: int = 12) -> list[str]:
    out: list[str] = []
    for m in _HEADING_RE.finditer(text or ""):
        h = _clean(m.group(1))
        if _usable(h) and h not in out:
            out.append(h)
        if len(out) >= limit:
            break
    return out


def _identifiers(text: str, limit: int = 8) -> list[str]:
    out: list[str] = []
    for m in _IDENT_RE.finditer(text or ""):
        ident = m.group(0).strip()
        low = ident.lower()
        # 过滤纯数字、文件名、过短串；必须至少含一个字母才叫「标识符」
        if len(ident) < 3 or low.endswith(_FILE_EXT):
            continue
        if not any(ch.isalpha() for ch in ident):
            continue
        if low not in {x.lower() for x in out}:
            out.append(ident)
        if len(out) >= limit:
            break
    return out


def _layer_for(text: str, personal: bool) -> str:
    """按关键词判定分层；personal 来源优先，标识符其次，时序再次。"""
    low = text.lower()
    if personal or any(h in text for h in _PERSONAL_HINTS):
        return "personal"
    if _IDENT_RE.search(text) and any(ch.isdigit() for ch in text):
        return "identifier"
    if any(h in text for h in _TEMPORAL_HINTS):
        return "temporal"
    return "concept"


def _chunk_rows() -> list[dict[str, Any]]:
    """LLMwiki 可检索块（compiled/raw_cut），带所属 doc 与标题。"""
    with db.db() as con:
        rows = con.execute(
            "SELECT id, doc_id, content, meta FROM chunks "
            f"WHERE kind IN ('{KIND_COMPILED}','{KIND_RAW_CUT}')").fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            meta = json.loads(r["meta"] or "{}")
        except ValueError:
            meta = {}
        if meta.get("superseded"):
            continue
        out.append({"chunk_id": r["id"], "doc_id": r["doc_id"],
                    "content": r["content"] or "", "meta": meta})
    return out


def build_candidates(target: int = TARGET_DEFAULT) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """从当前语料生成候选（不落盘）。返回 (queries, 统计)。"""
    seen: set[str] = set()
    queries: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    def add(query: str, layer: str, doc_ids: list[str], chunk_ids: list[str] | None = None) -> None:
        q = _clean(query)
        if not _usable(q):
            return
        key = q.lower()
        if key in seen or len(queries) >= target:
            return
        seen.add(key)
        counts[layer] = counts.get(layer, 0) + 1
        queries.append({
            "id": f"q{len(queries) + 1:03d}",
            "query": q,
            "layer": layer,
            "scope": "personal" if layer == "personal" else "unified",
            "relevant_docs": [d for d in doc_ids if d],
            "gold_chunk_ids": [c for c in (chunk_ids or []) if c],
            "must_have_points": [],
            "k": [1, 3, 5, 10],
        })

    docs = personal_service.list_docs(include_body=True)
    for doc in docs:
        body = doc.body or ""
        is_personal = any(h in (doc.title + body) for h in _PERSONAL_HINTS)
        # 标题即最自然的概念题
        add(doc.title, _layer_for(doc.title, is_personal), [doc.id])
        for h in _headings(body):
            add(h, _layer_for(h, is_personal), [doc.id])
        for ident in _identifiers(body):
            add(ident, "identifier", [doc.id])
        tags = [str(t) for t in (doc.tags or []) if str(t).strip()]
        if len(tags) >= 2:
            add(f"{tags[0]} 与 {tags[1]} 的关系", "multihop", [doc.id])

    chunks = _chunk_rows()
    for ch in chunks:
        meta = ch["meta"]
        title = str(meta.get("title") or meta.get("wiki_title") or "").strip()
        if title:
            add(title, _layer_for(title, False), [ch["doc_id"]], [ch["chunk_id"]])
        body = ch["content"]
        for h in _headings(body):
            add(h, _layer_for(h, False), [ch["doc_id"]], [ch["chunk_id"]])
        for ident in _identifiers(body):
            add(ident, "identifier", [ch["doc_id"]], [ch["chunk_id"]])

    return queries, {"documents": len(docs), "chunks": len(chunks)}


def bootstrap(target: int = TARGET_DEFAULT, force: bool = False,
              path: Path | None = None) -> dict[str, Any]:
    """生成并写入评估集。已存在且 force=False 时不覆盖（避免冲掉人工标注）。"""
    p = path or resolve_eval_set()
    if p.exists() and not force:
        return {"written": False, "reason": "评估集已存在；如需覆盖请传 force=true",
                "path": str(p)}
    queries, stats = build_candidates(target=target)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": "自动引导生成的候选集，需人工删改补；must_have_points 待补充",
        "queries": queries,
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    by_layer: dict[str, int] = {}
    for q in queries:
        by_layer[q["layer"]] = by_layer.get(q["layer"], 0) + 1
    return {
        "written": True,
        "path": str(p),
        "queries": len(queries),
        "target": target,
        "gap_to_target": max(0, target - len(queries)),
        "by_layer": by_layer,
        "corpus": stats,
        "note": "候选集需人工校准；语料不足时不虚构题目",
    }


def main() -> None:  # 手动运行：python -m app.knowledge.evaluator.eval_set_builder
    import argparse

    ap = argparse.ArgumentParser(description="生成知识库评估集候选")
    ap.add_argument("--target", type=int, default=TARGET_DEFAULT)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--path", default="")
    args = ap.parse_args()
    p = Path(args.path) if args.path else None
    print(json.dumps(bootstrap(target=args.target, force=args.force, path=p),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
