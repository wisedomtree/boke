"""Agent 工具层（functions）：把既有能力变成 LLM 可调用的原子函数。

规约（对应 `docs/design/5-backend/ai-agent-design_v1.0.md` §3）：
- **单一事实来源**：一律复用 `knowledge/*` 与 `ai/ledger`、`ai/wiki_ops`，不复制业务逻辑；
- **返回可读文本**：每个工具返回 LLM 可直接阅读的字符串；
- **来源溯源**：命中的来源经 `emit_sources()` 写入当前请求上下文缓冲区，供
  `langgraph_agent` 在 `tool_end` 收集，统一拼进 `sources` 事件；不依赖工具返回值携带结构，
  避免 LangChain 对结构化返回的字符串化行为不可控。
- **写回门控**：`kb_ingest_into_wiki` / `kb_evict_from_wiki` 受 `settings.agent_allow_write`
  门控，未授权时只返回提示、不做任何副作用（防智能体越权写库）。

说明：工具定义为 `async def`，使它们在同一个事件循环任务里运行，`ContextVar` 属性可稳定
传递到图执行上下文，跨请求隔离。
"""
from __future__ import annotations

import asyncio
import inspect
import json
from contextvars import ContextVar
from typing import Any, Awaitable, Callable, Literal

from langchain_core.tools import tool

from .. import guardrails, runtime_settings
from ..models.schemas import SearchHit
from ..knowledge import llmwiki_service, personal_service, search_service
from . import skills, wiki_ops

_Scope = Literal["unified", "personal", "llmwiki"]
_WriteSrc = Literal["record", "collect"]

# 当前请求的来源缓冲区（一次性消费，跨请求用 ContextVar 隔离）
_sources: ContextVar[list[dict[str, Any]]] = ContextVar("boke_agent_sources", default=[])

# confirm 策略下待用户确认的写操作：只排队、不执行，用户拒绝即丢弃（无副作用）
_pending_writes: ContextVar[list[dict[str, Any]]] = ContextVar("boke_agent_pending_writes",
                                                               default=[])

# 同一请求内只读工具的结果缓存与在途表：相同工具 + 相同参数只执行一次
_tool_cache: ContextVar[dict[tuple[str, str], str]] = ContextVar("boke_agent_tool_cache",
                                                                 default={})
_inflight: ContextVar[dict[tuple[str, str], Any]] = ContextVar("boke_agent_inflight",
                                                               default={})


def _collect_sources() -> list[dict[str, Any]]:
    buf = _sources.get()
    _sources.set([])
    return buf


def reset_sources() -> None:
    """每个请求开始时调用，把当前上下文绑定到一个新的空缓冲区，避免跨请求共享默认列表。"""
    _sources.set([])
    _pending_writes.set([])
    _tool_cache.set({})
    _inflight.set({})


async def _memo(name: str, params: dict[str, Any],
                run: Callable[[], str | Awaitable[str]]) -> str:
    """只读工具的单飞 + 结果复用（重复调用防护）。

    为什么：模型多步推理常重复发同一检索或重复读同一篇文档，重复执行既拖慢回答，
    也会重复登记来源。同一请求内按「工具 + 规范化参数」只执行一次；并发同参调用
    共享同一个 Future，避免并行触发时仍重复执行。写工具永远不经过这里。
    """
    key = (name, json.dumps(params, ensure_ascii=False, sort_keys=True, default=str))
    cache = _tool_cache.get()
    if key in cache:
        return cache[key]
    inflight = _inflight.get()
    fut = inflight.get(key)
    if fut is not None:
        return await fut
    fut = asyncio.get_running_loop().create_future()
    inflight[key] = fut
    try:
        value = run()
        if inspect.isawaitable(value):
            value = await value
    except BaseException as e:  # 失败不缓存，等待者收到同一异常
        inflight.pop(key, None)
        fut.set_exception(e)
        fut.exception()  # 标记已取，避免无等待者时的告警
        raise
    cache[key] = value
    inflight.pop(key, None)
    fut.set_result(value)
    return value


def collect_pending_writes() -> list[dict[str, Any]]:
    buf = _pending_writes.get()
    _pending_writes.set([])
    return buf


def _trust_of(src: dict[str, Any]) -> str:
    """来源可信度：外部内容单独标记，避免和库内原文混为一谈。"""
    st = str(src.get("source_type") or "").lower()
    kind = str(src.get("kind") or "").lower()
    if st in ("external", "web", "github", "url") or kind in ("external", "web"):
        return "external"
    if st == "inference" or kind == "inference":
        return "inference"
    return "library"


def emit_sources(rows: list[dict[str, Any]]) -> None:
    for row in rows:
        row.setdefault("trust", _trust_of(row))
    _sources.get().extend(rows)


def _snippet_many(query: str, top_k: int, scope: _Scope) -> str:
    """统一检索并登记来源，返回可读命中摘要。"""
    res = search_service.unified_search(query, scope=scope, top_k=top_k,
                                        mode=runtime_settings.get("retrieval_mode"))
    hits = [SearchHit(**h) for h in res["hits"]]
    emit_sources([h.source.model_dump(mode="json") for h in hits])
    if not hits:
        return guardrails.wrap_data(f"在「{scope}」中未找到与「{query}」相关的条目。",
                                    source="library")
    lines = [f"在「{scope}」命中 {len(hits)} 条（按相关度）："]
    for i, h in enumerate(hits, 1):
        src = h.source
        loc = src.source_type + ("/" + src.source_path if src.source_path else "")
        lines.append(f"{i}. [{h.kind}] {h.title}（{loc}）")
        lines.append(f"   {h.snippet}")
    # 统一包成数据块：检索片段可能含注入句式，进上下文前隔离并打标（不阻断回答）
    return guardrails.wrap_data("\n".join(lines), source="library")


@tool
async def kb_search(query: str, top_k: int = 5, scope: _Scope = "unified") -> str:
    """在全库/个人层/LLMwiki 中做语义+关键词混合检索，返回带来源的命中。

    用于回答前先查证知识库；默认检索全库(unified)。
    """
    top = max(1, min(top_k, 10))
    return await _memo("kb_search", {"query": query, "top_k": top, "scope": scope},
                       lambda: _snippet_many(query, top_k=top, scope=scope))


@tool
async def wiki_search(query: str, top_k: int = 5) -> str:
    """仅检索 LLMwiki 增强层（外来文档 RAG 库），返回可引用片段。"""
    top = max(1, min(top_k, 10))
    return await _memo("wiki_search", {"query": query, "top_k": top},
                       lambda: _snippet_many(query, top_k=top, scope="llmwiki"))


@tool
async def kb_read(doc_id: str) -> str:
    """读取一篇个人层笔记/文章（记录）的完整 Markdown 正文，用于深读。"""
    def _run() -> str:
        doc = personal_service.get_doc(doc_id, include_body=True)
        if doc is None:
            return f"未找到记录：{doc_id}"
        emit_sources([doc.source_ref()])
        return guardrails.wrap_data(f"# {doc.title}\n\n{doc.body or '（空正文）'}",
                                    source="library")
    return await _memo("kb_read", {"doc_id": doc_id}, _run)


@tool
async def wiki_read(doc_id: str) -> str:
    """读取 LLMwiki 一篇已整理词条的正文（含 frontmatter），用于深读整理结果。"""
    def _run() -> str:
        text = llmwiki_service.read_wiki_doc(doc_id)
        if text is None:
            return f"未找到 LLMwiki 词条：{doc_id}"
        emit_sources([{"source_type": "llmwiki", "source_id": doc_id,
                       "source_path": doc_id, "source_content": text[:220],
                       "source_chunk_id": "", "kind": "llmwiki", "score": 0.0}])
        return guardrails.wrap_data(text, source="library")
    return await _memo("wiki_read", {"doc_id": doc_id}, _run)


@tool
async def kb_list(kind: _Scope = "personal") -> str:
    """列出个人层记录或 LLMwiki 词条的概要清单，用于挑选/盘点知识。"""
    def _run() -> str:
        if kind == "llmwiki":
            docs = llmwiki_service.list_wiki_docs()
            return guardrails.wrap_data("\n".join(
                f"- [{d['status']}] {d['wiki_title'] or d['name']}（格式 {d['format']}，"
                f"{d['chunk_count']} chunk）" for d in docs) or "（LLMwiki 为空）",
                source="library")
        docs = personal_service.list_docs()
        return guardrails.wrap_data(
            "\n".join(f"- [{d.kind}] {d.title}（{d.rel_path}）" for d in docs) or "（个人层为空）",
            source="library")
    return await _memo("kb_list", {"kind": kind}, _run)


@tool
async def ledger_status() -> str:
    """整理日志：盘点个人层(记录)与收集(文件)中，哪些已进入 LLMwiki、哪些还没有。

    配合 kb_ingest_into_wiki / kb_evict_from_wiki 使用。
    """
    def _run() -> str:
        from .ledger import build_ledger
        data = build_ledger()
        lines = ["## 整理日志（记录 ↔ 已进入 LLMwiki：索引/编译 双轨）"]
        in_rec = [r for r in data["records"] if r["in_wiki"]]
        out_rec = [r for r in data["records"] if not r["in_wiki"]]
        comp_rec = [r for r in data["records"] if r["compiled"]]
        lines.append(f"- 记录：共 {len(data['records'])} 篇，已索引 {len(in_rec)}（其中已编译 {len(comp_rec)}），"
                     f"未进入 {len(out_rec)}")
        for r in out_rec[:10]:
            lines.append(f"  · {r['title']}（id={r['id']}）未进入")
        in_col = [c for c in data["collects"] if c["in_wiki"]]
        out_col = [c for c in data["collects"] if not c["in_wiki"]]
        comp_col = [c for c in data["collects"] if c["compiled"]]
        lines.append(f"- 收集：共 {len(data['collects'])} 个，已索引 {len(in_col)}（其中已编译 {len(comp_col)}），"
                     f"未进入 {len(out_col)}")
        for c in out_col[:10]:
            lines.append(f"  · {c['name']}（path={c['path']}）未进入")
        return guardrails.wrap_data("\n".join(lines), source="library")
    return await _memo("ledger_status", {}, _run)


def _write_gate(name: str, params: dict[str, Any]) -> str | None:
    """写工具统一门控：总闸 → 策略 → confirm 排队。返回 None 表示可以执行。"""
    if not runtime_settings.get("agent_allow_write"):
        return "未授权：Agent 写回开关未开启，已跳过，未做任何修改。请在设置中显式开启后重试。"
    if skills.write_policy() == "blocked":
        return "已阻止：写策略为 blocked，未做任何修改。"
    if skills.needs_approval(name):
        queue = _pending_writes.get()
        # 同一写操作重复调用只排一次：模型重试/多轮推理可能发出完全相同的参数
        if not any(w["name"] == name and w["params"] == params for w in queue):
            queue.append({"name": name, "params": params})
        return "【待确认】已排入确认队列，尚未执行；用户确认后才会写入。"
    return None


@tool
async def kb_ingest_into_wiki(source_type: _WriteSrc, id: str = "", path: str = "") -> str:
    """把一篇记录(id)或收集(path)按增量挑选进入 LLMwiki（写回，需授权）。"""
    name = "kb_ingest_into_wiki"
    lines = [f"【写回操作】{name}"]
    gate = _write_gate(name, {"source_type": source_type, "id": id, "path": path})
    if gate:
        lines.append(gate)
        return "\n".join(lines)
    r = wiki_ops.ingest_into_wiki(source_type, id=id, path=path)
    lines.append(f"- {r['message']}" if r.get("message") else f"- ok={r['ok']}")
    if r.get("wiki_name"):
        lines.append(f"- 词条：{r['wiki_name']}")
    if r.get("chunk_count") is not None:
        lines.append(f"- 分块：{r['chunk_count']}")
    return "\n".join(lines)


@tool
async def kb_evict_from_wiki(source_type: _WriteSrc, id: str = "", path: str = "") -> str:
    """把一篇记录(id)或收集(path)引入的词条从 LLMwiki 移除（写回，需授权）。"""
    name = "kb_evict_from_wiki"
    lines = [f"【写回操作】{name}"]
    gate = _write_gate(name, {"source_type": source_type, "id": id, "path": path})
    if gate:
        lines.append(gate)
        return "\n".join(lines)
    r = wiki_ops.evict_from_wiki(source_type, id=id, path=path)
    lines.append(f"- {r['message']}" if r.get("message") else f"- ok={r['ok']}")
    return "\n".join(lines)


# Agent 可见的工具全集（供 skills 按能力包选择子集）
ALL_TOOLS = [kb_search, wiki_search, kb_read, wiki_read, kb_list, ledger_status,
             kb_ingest_into_wiki, kb_evict_from_wiki]