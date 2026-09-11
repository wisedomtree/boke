"""整理日志（Ledger）单源：记录/收集 ↔ 是否已进入 LLMwiki 的状态推导。

既有 `routers/ai.py` 与 Agent 工具 `ledger_status` 共用本模块，避免两处重复逻辑漂移。
规则只把「就绪(ready)」词条计入"已进入"，索引中/失败的不算，避免误报。
"""
from __future__ import annotations

from ..config import settings
from ..knowledge import collect_service, llmwiki_service, personal_service


def _wiki_name_for(doc_id: str) -> str:
    return f"kb-{doc_id}.md"


def _sets() -> tuple[set[str], set[str], set[str], set[str]]:
    """已进入知识库(索引轨)与已编译(编译轨)的 record id 集 与 collect 文件名集。"""
    record_indexed: set[str] = set()
    record_compiled: set[str] = set()
    collect_indexed: set[str] = set()
    collect_compiled: set[str] = set()

    def _record_id(name: str) -> str | None:
        if name.startswith("kb-") and name.endswith(".md"):
            return name[3:-3]
        return None

    for w in llmwiki_service.list_wiki_docs():
        if w.get("status") and w.get("status") != "ready":
            continue
        name = w["name"]
        rid = _record_id(name)
        if rid is not None:
            record_indexed.add(rid)
            if w.get("compiled"):
                record_compiled.add(rid)
        else:
            collect_indexed.add(name)
            if w.get("compiled"):
                collect_compiled.add(name)
    return record_indexed, record_compiled, collect_indexed, collect_compiled


def build_ledger() -> dict:
    """返回 { records: [...], collects: [...] }，各带 in_wiki / compiled / wiki_name。"""
    record_indexed, record_compiled, collect_indexed, collect_compiled = _sets()
    records = []
    for d in personal_service.list_docs():
        doc_id = d.id
        records.append({
            "id": doc_id,
            "title": d.title,
            "folder": d.folder,
            "public": d.public,
            "in_wiki": doc_id in record_indexed,
            "compiled": doc_id in record_compiled,
            "wiki_name": _wiki_name_for(doc_id) if doc_id in record_indexed else "",
        })
    collects = []
    for c in collect_service.list_collects():
        collects.append({
            "path": c["path"],
            "name": c["name"],
            "format": c["format"],
            "in_wiki": c["name"] in collect_indexed,
            "compiled": c["name"] in collect_compiled,
            "wiki_name": c["name"] if c["name"] in collect_indexed else "",
        })
    return {"records": records, "collects": collects}