"""管理任务（v2.0 M5）：只读盘点 + 私有记录草稿产物，不自动公开、不自动写 LLMwiki。

三个任务都默认手动触发，产物是一篇 kind=note/public=false 的记录，用户可在记录里继续整理。
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime

from ..knowledge import collect_service, llmwiki_service, personal_service
from ..models.schemas import DocUpsert
from . import ledger


def _stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _date() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def create_note(title: str, content: str, tag: str):
    return personal_service.create_doc(DocUpsert(
        kind="note", title=title, content=content, content_type="article",
        tags=[tag], category="", public=False, source="agent-maintenance",
    ))


def _finish(doc_title: str, done_title: str, lines: list[str], tag: str) -> dict:
    """产物落库；落库失败时仍返回已生成的盘点正文（部分结果 + 可读原因）。"""
    body = "\n".join(lines)
    try:
        doc = create_note(doc_title, body, tag)
    except Exception as e:  # noqa: BLE001 保存失败不能连盘点结果一起丢
        return {"ok": False, "title": f"{tag}完成但产物保存失败：{str(e)[:120]}",
                "detail": "盘点结果已生成，仅记录落库失败", "partial": body[:4000]}
    return {"ok": True, "document_id": doc.id, "title": done_title,
            "detail": f"产物记录 {doc.id[:8]}"}


def collect_digest() -> dict:
    """收集归纳：按文件夹/格式汇总收集箱，列出未入库与待转换项。"""
    items = collect_service.list_collects()
    pending = [i for i in items if not i.get("in_wiki")]
    by_folder = Counter(i.get("folder") or "（未归类）" for i in items)
    by_fmt = Counter(str(i.get("format") or "?") for i in items)
    lines = [
        f"# 收集归纳 · {_date()}", "",
        f"- 收集总数：{len(items)}",
        f"- 未入 LLMwiki：{len(pending)}",
        f"- 待转换：{sum(1 for i in items if i.get('md_status') == 'missing')}",
        "", "## 文件夹分布",
        *[f"- {k}：{v}" for k, v in by_folder.most_common()],
        "", "## 格式分布",
        *[f"- {k}：{v}" for k, v in by_fmt.most_common()],
        "", "## 未入库清单（前 50）",
        *[f"- `{i.get('path')}`" for i in pending[:50]],
    ]
    return _finish(f"收集归纳 · {_date()}",
                   f"收集归纳完成：{len(items)} 份收集，{len(pending)} 份未入库",
                   lines, "收集归纳")


def kb_inventory() -> dict:
    """入库盘点：记录 / 收集 / 词条的入库与编译覆盖，指出缺口。"""
    led = ledger.build_ledger()
    records = led["records"]
    collects = led["collects"]
    docs = llmwiki_service.list_wiki_docs()
    missing_records = [r for r in records if not r["in_wiki"]]
    missing_collects = [c for c in collects if not c["in_wiki"]]
    lines = [
        f"# 知识库盘点 · {_date()}", "",
        f"- 记录：{len(records)}（未入 LLMwiki {len(missing_records)}）",
        f"- 收集：{len(collects)}（未入 LLMwiki {len(missing_collects)}）",
        f"- LLMwiki 词条：{len(docs)}（未编译 {sum(1 for d in docs if not d.get('compiled'))}）",
        "", "## 未入库记录（前 50）",
        *[f"- {r['title']}（{r['id'][:8]}）" for r in missing_records[:50]],
        "", "## 未入库收集（前 50）",
        *[f"- `{c['path']}`" for c in missing_collects[:50]],
    ]
    return _finish(f"知识库盘点 · {_date()}",
                   (f"入库盘点完成：记录 {len(records)} / 收集 {len(collects)} / 词条 {len(docs)}，"
                    f"未入库 {len(missing_records) + len(missing_collects)}"),
                   lines, "入库盘点")


def wiki_curate() -> dict:
    """词条整理：列出重复标题、空分块与孤立词条（只报告，不删除）。"""
    docs = llmwiki_service.list_wiki_docs()
    by_title: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        by_title[str(d.get("wiki_title") or d.get("name") or "").strip().lower()].append(d)
    duplicates = [(t, ds) for t, ds in by_title.items() if t and len(ds) > 1]
    empty = [d for d in docs if not d.get("chunk_count")]
    led = ledger.build_ledger()
    known_names = {r["wiki_name"] for r in led["records"] if r.get("wiki_name")}
    known_names |= {c["wiki_name"] for c in led["collects"] if c.get("wiki_name")}
    # 记录转来的词条命名固定为 kb-<id>.md；其余应能对应到某份收集
    orphans = [d for d in docs if d["name"] not in known_names
               and not (d["name"].startswith("kb-") and d["name"].endswith(".md"))]
    lines = [
        f"# 词条整理 · {_date()}", "",
        f"- 重复标题组：{len(duplicates)}",
        f"- 空分块词条：{len(empty)}",
        f"- 孤立词条：{len(orphans)}",
        "", "## 重复标题",
        *[f"- {t}：{', '.join(x['name'] for x in ds)}" for t, ds in duplicates[:30]],
        "", "## 空分块",
        *[f"- {d['name']}" for d in empty[:50]],
        "", "## 孤立词条",
        *[f"- {d['name']}" for d in orphans[:50]],
    ]
    return _finish(f"词条整理 · {_date()}",
                   (f"词条整理完成：{len(docs)} 个词条，重复 {len(duplicates)} 组 / "
                    f"空分块 {len(empty)} / 孤立 {len(orphans)}"),
                   lines, "词条整理")


JOBS = {
    "collect_digest": collect_digest,
    "kb_inventory": kb_inventory,
    "wiki_curate": wiki_curate,
}
