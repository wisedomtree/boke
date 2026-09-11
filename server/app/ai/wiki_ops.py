"""知识库"进入/移除"写回管线（record/collect → LLMwiki），Router 与 Agent 工具共用单一实现。

- `routers/ai.py` 的 ingest-source / evict-source 端点；
- Agent 写回工具 yush `kb_ingest_into_wiki` / `kb_evict_from_wiki`。

返回统一 `{ok, message, ...}`，端点据此映射 HTTP 状态，工具据此回填 LLM 消息。
"""
from __future__ import annotations

from ..config import settings
from ..knowledge import collect_service, llmwiki_service, personal_service


def _wiki_name_for(doc_id: str) -> str:
    return f"kb-{doc_id}.md"


def ingest_into_wiki(source_type: str, id: str = "", path: str = "") -> dict:
    """把记录/收集的一篇按增量挑选进入 LLMwiki。"""
    if source_type == "record":
        if not id:
            return {"ok": False, "message": "缺少记录 id"}
        doc = personal_service.get_doc(id)
        if doc is None:
            return {"ok": False, "message": "记录不存在"}
        dest = settings.llmwiki_raw_dir / _wiki_name_for(doc.id)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            dest.write_text(doc.body or "", encoding="utf-8")
            r = llmwiki_service.ingest_item(dest, copy=False)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "message": f"进入知识库失败：{e}"}
        return {"ok": True, "source_type": "record", "wiki_id": r["id"],
                "wiki_name": dest.name, "chunk_count": r.get("chunk_count", 0),
                "message": f"已进入知识库：{dest.name}"}
    # collect
    if not path:
        return {"ok": False, "message": "缺少收集路径"}
    try:
        r = collect_service.import_to_wiki(path)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "message": f"进入知识库失败：{e}"}
    return {"ok": True, "source_type": "collect",
            "wiki_id": r.get("id", ""), "wiki_name": r.get("name", ""),
            "chunk_count": r.get("chunk_count", 0),
            "message": f"已进入知识库：{r.get('name', '')}"}


def evict_from_wiki(source_type: str, id: str = "", path: str = "") -> dict:
    """从知识库移除某篇（记录/收集引入的词条），可再按需重新进入。"""
    target_name = _wiki_name_for(id) if source_type == "record" else (
        path.rsplit("/", 1)[-1] or path)
    for w in llmwiki_service.list_wiki_docs():
        if w["name"] == target_name:
            try:
                ok = llmwiki_service.delete_wiki_doc(w["id"])
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "message": f"移除失败：{e}"}
            return {"ok": ok, "wiki_name": target_name,
                    "message": f"已从知识库移除：{target_name}" if ok else f"移除失败：{target_name}"}
    return {"ok": False, "message": "该文档尚未进入知识库"}