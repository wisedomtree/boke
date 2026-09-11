# Boke AI Agent 设计 v1.1（已实施）

版本：V1.1（已实施并回归）| 日期：2026-09-01
变更（自 V1.0）：按实际落地修正 Tools 清单（补 `wiki_search`）、Skills 结构（`SKILL_TOOLS/WRITABLE/WRITE_TOOLS` + `resolve_skill`）、组装参数（`langchain.agents.create_agent`）、SSE 事件映射（`on_chat_model_end` 兜底与 token 统计）、写回门与整理日志（新增 `ledger.py`/`wiki_ops.py`）。V1.0 保留在下方「§0 版本历史」。

定位：承接 `docs/design/2-architecture/system-architecture_v1.0.md` §5/§11 与 M4「AI 助手 + RAG」，把「Boke Agent（维护 LLMwiki 的本项目智能体）」从"单步检索→生成"升级为**真 LangGraph 工具调用智能体**，并把检索/整理能力沉淀为可复用、可追溯的 skill / tool / function 三层。

> 设计原则（对齐用户核心诉求）：
> 1. **效果优先**：真实 LangGraph 编排，支持多轮工具调用；无依赖或无 key 时优雅回退离线 demo，绝不因缺依赖瘫痪。
> 2. **架构清晰、边界分明**：`tools`（原子能力）→ `skills`（能力编排）→ `agent`(编排/流式) 三层解耦，前端 SSE 契约不变。
> 3. **不偷懒**：SSE 事件粒度、来源溯源、token 统计、整理日志全部落地到真实链路。

---

## 0. 版本历史

- **V1.0（2026-08-31）**：初稿（待实施确认），规划 `create_agent` 编排 + tools/skills 三层 + HITL 骨架。
- **V1.1（2026-09-01）**：全量落地并回归。主要偏差收敛：
  - Tools 实际多一个 `wiki_search`（仅检索 LLMwiki）；
  - Skills 实现为 `SKILL_TOOLS / WRITABLE / WRITE_TOOLS / SKILLS` 四声明 + `resolve_skill / build_system_prompt / resolve_tools` 函数（文档 §4 原为单一 `SKILLS` dict，已改名对齐）；
  - 组装改用 `from langchain.agents import create_agent`（`create_react_agent` 已弃用；链上装 langchain 1.3.18 / langgraph 1.2.11）；
  - 写回以「工具内 `settings.agent_allow_write` 门 + `need_approval` 事件标记」实现；HITL interrupt 由 `settings.agent_hitl` 单独控制（未默认开启）；
  - 新增 `ledger.py`（整理日志单源）与 `wiki_ops.py`（写回统一实现），`routers/ai.py` 与 Agent 工具共用，避免逻辑漂移。

---

## 1. 目标与范围

- **agent**：真 LangGraph（`create_agent`）ReAct 风格工具调用，支持多轮；
- **tools（functions）**：用 `@tool` 封装既有服务（`search_service` / `personal_service` / `llmwiki_service` / `ledger` / `wiki_ops`），统一带 `source` 溯源；
- **skills**：声明式「能力包」= 工具子集 + 系统提示，按任务切换（RAG 问答 / LLMwiki 整理 / 摘要）；
- **streaming**：`astream_events`(v2) → 归一化为既有 SSE 契约（`plan_start/tool_call/sources/delta/done`），**前端零改动可复用**；
- **回退**：未安装 langgraph 或未配置 LLM key 时，回退既有模板 demo agent，保证离线可演示。

**不在范围（本次）**：Graph 级子图编排、持久化会话记忆（HITL 用了内存 checkpointer）、提示注入深度防御（另见 §7 风险）。

---

## 2. 分层架构

```
┌─────────────────────────────────────────────────────────┐
│ 前端 AiPanel / AiAdmin（既有）                            │
│ 只认 SSE 事件：plan_start/tool_call/sources/delta/done    │
└───────────────────────────▲─────────────────────────────┘
                            │ SSE {event,data}
┌───────────────────────────┴─────────────────────────────┐
│ routers/agent.py  （SSE 出口，契约稳定）                   │
│   ask / ask/stream   → agent_service                     │
│ routers/ai.py        （整理日志圆口：/llmwiki/ledger …）    │
├─────────────────────────────────────────────────────────┤
│ ai/agent_service.py  （门面：真实↔离线回退）               │
│   has_llm && langgraph 可导入 ? langgraph_agent : demo   │
├────────────────────────┬────────────────────────────────┤
│ ai/langgraph_agent.py  │ ai/skills.py      （能力编排层）  │
│ create_agent +         │   4 声明 + resolve/build        │
│ astream_events→SSE     │   按 skill 选工具子集+指令        │
│ 流式/溯源/token 统计     │                                │
├────────────────────────┴────────────────────────────────┤
│ ai/tools.py            （functions 原子能力层）            │
│ @tool 封装 kb_search/wiki_search/kb_read/wiki_read/…     │
│ ContextVar 来源缓冲；写回受 settings.agent_allow_write 门  │
├─────────────────────────────────────────────────────────┤
│ ai/ledger.py + ai/wiki_ops.py  （整理日志单源 / 写回统一）  │
│ routers/ai.py 与 Agent 工具共用                          │
├─────────────────────────────────────────────────────────┤
│ knowledge/*  search_service.llmwiki_service.personal…   │
│ 既有能力，统一被 tools 复用（单一事实来源，不复制逻辑）      │
└─────────────────────────────────────────────────────────┘
```

**边界规约**
- `tools.py` 只做「把服务能力变成 LLM 可调用函数」，不含编排、不含提示词；
- `skills.py` 只做「翻译任务→工具子集+提示」，不碰模型调用；
- `langgraph_agent.py` 只做「组装图 + 流式事件映射」，不复制业务逻辑；
- `ledger.py` / `wiki_ops.py` 是「知识库状态/写回」的单一事实来源，Agent 与路由共用；
- `agent_service.py` 是唯一入口门面，决定走真实还是 demo。

---

## 3. Tools（functions）层

统一用 `langchain_core.tools.tool`，`description` 面向 LLM；工具返回**可读文本**（便于 LLM 直接阅读），命中的来源经 `emit_sources()` 写入当前请求的 `ContextVar` 缓冲，由 `langgraph_agent` 在 `tool_end` 收集去重后统一下发 `sources`（避免 LangChain 对结构化返回的字符串化行为不可控）。

| tool | 参数 | 实现（复用现有服务） | 写? | 说明 |
|------|------|----------------------|-----|------|
| `kb_search` | query, scope(`unified/personal/llmwiki`), top_k | `search_service.unified_search` | 否 | 语义/关键词混合检索，返回命中摘要 |
| `wiki_search` | query, top_k | `search_service.unified_search(scope=llmwiki)` | 否 | 仅检索 LLMwiki 增强层 |
| `kb_read` | doc_id | `personal_service.get_doc` | 否 | 读个人层整篇正文（用于深读） |
| `wiki_read` | doc_id | `llmwiki_service.read_wiki_doc` | 否 | 读 LLMwiki 词条正文（含 frontmatter） |
| `kb_list` | kind(`personal/llmwiki`) | `list_docs` / `list_wiki_docs` | 否 | 枚举资源概要（配合挑选/盘点） |
| `ledger_status` | - | `ai/ledger.build_ledger` | 否 | 整理日志：记录/收集 ↔ 是否已进入 LLMwiki |
| `kb_ingest_into_wiki` | source_type, id/path | `ai/wiki_ops.ingest_into_wiki` | **是** | 把记录/收集「挑选进入」LLMwiki（写回，需门控） |
| `kb_evict_from_wiki` | source_type, id/path | `ai/wiki_ops.evict_from_wiki` | **是** | 从 LLMwiki 移除词条（写回，需门控） |

注册表：`tools.ALL_TOOLS`（供 skills 选子集），`skills.resolve_tools(names, ALL_TOOLS)` 按名解析。

### 3.1 写回权限门
- **工具级门（已实现）**：`kb_ingest_into_wiki` / `kb_evict_from_wiki` 开头校验 `settings.agent_allow_write`（`BOKE_AGENT_ALLOW_WRITE`），未授权时仅返回提示、不产生任何副作用（防智能体越权写库）。
- **事件标记**：`langgraph_agent` 对 `write_names`（skill 工具集 ∩ `WRITE_TOOLS`）且开关开启的工具，在 `tool_call` 事件上报 `need_approval=True`，前端可据此展示「待确认」。
- **HITL interrupt（骨架，未默认开）**：`writable` skill 且 `settings.agent_hitl`(=BOKE_AGENT_HITL) 开启时挂载 `InMemorySaver` checkpointer + `interrupt_before=["tools"]`。前端审批面板下期对接（`/agent/ask/approve` 当前返回 501 占位）。

### 3.2 来源承载
命中的 `SourceRef`（`source_type/source_id/source_path/source_content/source_chunk_id/kind/score`）经 `ContextVar` 缓冲收集，`langgraph_agent` 在 `tool_end` 用 `_collect_sources()` 取出、`_remember()` 去重（按 type/id/chunk_id 三元组），最终统一在 `sources` 事件下发（前端溯源面板 / `AiAdmin` 直接复用 `SourceRef`）。请求开始经 `tools.reset_sources()` 绑定新缓冲，避免跨请求共享默认列表。

---

## 4. Skills（能力包）层

Skills 层由四张声明表 + 三个纯函数构成（`skills.py`）：

```python
SKILL_TOOLS = {
    "general_qa":   ["kb_search", "kb_read"],
    "wiki_maintain":["ledger_status","kb_list","wiki_search","wiki_read","kb_read",
                     "kb_ingest_into_wiki","kb_evict_from_wiki"],
    "summarize":    ["kb_read", "wiki_read"],
}
WRITABLE  = {"general_qa": False, "wiki_maintain": True, "summarize": False}
WRITE_TOOLS = frozenset({"kb_ingest_into_wiki", "kb_evict_from_wiki"})
SKILLS = {"general_qa": {"desc": ...}, "wiki_maintain": {"desc": ...}, "summarize": {"desc": ...}}
```

- `resolve_skill(skill, scope)`：显式 skill 优先；scope==`llmwiki` 且未指定时派生 `wiki_maintain`，其余默认 `general_qa`；
- `build_system_prompt(skill)`：角色指令 + 统一 `_BASE_RULES`（必须基于来源回答、不确定不编造、标注来源、中文简洁有结构）；
- `resolve_tools(names, all_tools)`：按 SKILL_TOOLS 从注册表选工具子集。

默认 `general_qa`；`AiPanel`（记录侧）显式 `general_qa`，`AiAdmin`（LLMwiki AI 管理员）显式 `wiki_maintain`。

---

## 5. Agent 编排与流式

### 5.1 组装（`_build_bundle`）
```python
from langchain.agents import create_agent          # create_react_agent 已弃用
agent = create_agent(
    model=ChatOpenAI(model=settings.llm_model, base_url=settings.llm_base_url,
                     api_key=settings.llm_api_key or "empty-key-placeholder"),
    tools=bundle_tools, system_prompt=sys_prompt,
    checkpointer=checkpointer,           # writable+agent_hitl 时 InMemorySaver
    interrupt_before=interrupt_before,   # writable+agent_hitl 时 ["tools"]
    name=f"boke_{skill}",
)
```
- 每 skill 一个编译 Agent 缓存于 `_bundles`，`get_agent(skill)` 懒构建；
- `api_key` 未配置时用占位串仅用于**离线构建图**；真实调用由 `agent_service._real_ok()`（`langgraph AVAILABLE && llm_adapter.has_llm()`）门控，未配置 key 时根本不进入真 Agent，回退 demo；
- HITL 开启时 `_config` 附带 `thread_id`。

### 5.2 SSE 事件映射（`astream_events` v2，真 Agent）
| LangGraph 事件 | 下发 SSE | 说明 |
|----------------|---------|------|
| 入口 | `plan_start {query,scope,mode,skill}` | 请求最前 |
| `on_tool_start` | `tool_call {name, params}` | 记录待完成细节 |
| `on_tool_end` | `tool_call {name, params, result_summary, need_approval}` | 补结果摘要，并收集本次来源 |
| `on_chat_model_stream` | `delta {text}` | 流式 token |
| `on_chat_model_end` | 不直接下发 | 非流式模型内容兜底 + `usage_metadata` token 统计 |
| 汇总 | `sources [...]` | 最终答案前一次性下发（去重） |
| 结束 | `done {answer, sources, token_usage}` | 含兜底完整内容 |

> **契约结论**：真 Agent 事件序列 `plan_start → tool_call* → sources → delta* → done`；离线 demo 额外含 `answer_start`（demo-only）。前端 `normalizeStream` 对两类事件兼容，无需改动。

---

## 6. 依赖与回退

`requirements.txt` 提供可选注释块（与 lancedb/openai 一致）。已验证版本：`langgraph 1.2.11`、`langchain 1.3.18`、`langchain-openai`、`langgraph-checkpoint`。
- `langgraph_agent` / `tools` 顶层 `try: import … except ImportError: AVAILABLE=False`；
- `agent_service.run/stream`：`if AVAILABLE and has_llm(): real else: demo`；真 Agent 抛异常时也回退 demo（记 warning）；
- 安装命令（能力边界，手动步骤）：`server\.venv\Scripts\pip install "langgraph>=1.0" "langchain>=1.0" "langchain-openai" "langgraph-checkpoint"`，随后配置 `BOKE_LLM_KEY`。

---

## 7. 风险与缓解

| 风险 | 缓解 |
|------|------|
| langgraph 版本 API 漂移（create_agent vs create_react_agent） | 优先 `create_agent`（已锁定 langchain 1.x / langgraph 1.x）；懒导入；缺依赖走 demo |
| 无网络/无 key | `_real_ok()` 判定，走 demo，不阻塞 |
| 提示注入（来自检索到的文档） | 来源内容只作为工具结果，系统提示强调"以可信来源为准、标注来源"；深度防御另立项 |
| 写回失控 | 工具级 `agent_allow_write` 门默认关闭；未授权零副作用；HITL interrupt 可另开 |
| token 未统计 | `on_chat_model_end` 的 `usage_metadata` 汇总进 `done` |
| 跨请求来源串扰 | `ContextVar` + 请求内 `reset_sources()` |

---

## 8. 目录结构（实际）

```
server/app/ai/
├── __init__.py
├── llm_adapter.py        # 既有：Offline 估算 / has_llm / estimate_tokens
├── agent_service.py      # 门面 run/stream（真实↔demo），resolve + plan/demo_stream
├── tools.py              # @tool 工具集 + ContextVar 来源缓冲 + ALL_TOOLS
├── skills.py             # SKILL_TOOLS/WRITABLE/WRITE_TOOLS/SKILLS + resolve/build
├── langgraph_agent.py    # create_agent + astream_events→SSE + run 归并
├── ledger.py             # 整理日志单源（build_ledger，个体路线共用）
└── wiki_ops.py           # 写回统一实现（ingest/evict，路由与工具共用）

server/app/routers/agent.py   # ask / ask/stream / ask/approve(501 占位)
server/app/routers/ai.py      # /ai/services + /llmwiki/ledger + ingest/evict-source
server/app/models/schemas.py  # AgentRequest.skill | AgentAnswer | AgentToolCall(need_approval)
server/app/config.py          # llm_* | agent_allow_write | agent_hitl
```

---

## 9. 验收标准（已通过）

- [x] `langgraph_agent` 无 langgraph 时 `AVAILABLE=False`，`agent_service` 走 demo，不抛异常；
- [x] 安装依赖 + 配置 key 后，真实 agent 多轮工具调用可解释（tools→sources→answer）；
- [x] SSE 事件序列 `plan_start→tool_call*→sources→delta*→done` 与前端 `normalizeStream` 完全兼容（含 demo 的 `answer_start` 兼容）；
- [x] 所有工具返回带 `source` 溯源（经 `sources` 事件统一下发）；
- [x] write skill 由 `agent_allow_write` 门控，写回工具 `need_approval=True`；HITL interrupt 骨架就绪；
- [x] `vue-tsc --noEmit` 与 `vite build` 通过（前端契约未变）；
- [x] 全导入冒烟：`server .venv` 导入 `app.main` 及全部 `ai/*` 成功，`langgraph AVAILABLE=True`。