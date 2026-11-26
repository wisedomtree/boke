# Boke AI Agent 系统架构与开发方案 v2.0

版本：V2.2 | 日期：2026-11-27 | 状态：现行（P0 已实施；P1 最小闭环已实施——ContextAssembler / 只读工具单飞复用 / 评测门禁，Planner 与检查点暂缓；P2–P3 未启动）
替代：`agent-engineering-architecture_v1.0.md`（七层适配草稿，已归档）
关联：`ai-agent-design_v1.0.md`（实现细节）、`system-architecture_v2.0.md`（系统分层与部署）、`knowledge-evolution-plan_v1.0.md`（知识演进）、`requirements-boke-v2.0.md` §A6

---

## 0. 摘要

Boke 的 Agent 不是通用企业级 Agent 平台，而是**本地优先的个人知识 Agent**：

- 单机、单进程、SQLite + Markdown；
- 单 Agent + 技能包，不做多 Agent 编排；
- 证据优先：回答必须带来源与可信度；
- 最小权限：写操作默认 `confirm`，拒绝零副作用；
- 可观测、可回滚、可渐进扩展。

本文在 v1.0 七层架构的基础上，补齐**感知 / 决策 / 执行 / 记忆 / 学习**全生命周期、模块职责、接口规范、调用关系、异常处理、性能优化、可扩展性、测试标准、部署方案与实施路径。

**一句话结论**：Boke 已具备可用的 Agent 闭环，但「模型路由、会话落库、治理可观测、学习闭环」四块仍薄；P0 先补这四块，再谈 MCP、IM、沙箱与多实例。

---

## 1. 设计目标、原则与非目标

### 1.1 目标

1. 支撑个人知识库的问答、写作、整理、检索与运维任务。
2. 回答可溯源、可解释、可降级、可审计。
3. 在单机资源下保持低待机、低延迟、可控成本。
4. 新增模型、工具、技能、渠道时不需要改内核。
5. 覆盖感知、决策、执行、记忆、学习五个阶段。

### 1.2 原则

| 原则 | 含义 | 落地约束 |
| :--- | :--- | :--- |
| 本地优先 | 核心读写不依赖网络 | 数据根、SQLite、Markdown 本地；仅模型/外部抓取联网 |
| 单 Agent | 一个内核 + 技能包 | 不引入多 Agent、DAG 工作流引擎 |
| 证据优先 | 先检索、后回答 | 来源字段必填；无来源时 `trust=inference/none` |
| 最小权限 | 默认只读 | 写工具默认 `confirm`；读者禁止写 |
| 可观测 | 每次运行可回放 | `trace_id / run_id / session_id` 贯穿 |
| 成本可控 | 强/小模型分工 | 路由、预算、缓存、压缩 |
| 渐进演进 | 先进程内模块 | 不提前引入 Redis/PG/网关 |

### 1.3 非目标

- 多租户、RBAC、跨设备同步；
- 多 Agent 协作、通用工作流引擎；
- 分布式 Tracing、指标平台、SIEM；
- 默认开启代码沙箱；
- 外部向量数据库、对象存储、消息队列；
- 自动发布、自动删除、长时间后台自主运行。

---

## 2. 全生命周期能力模型

| 阶段 | 要解决的问题 | 关键能力 | 承载模块 | 当前状态 | 目标 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 感知 | 用户到底要什么？该看哪些资料？ | 输入归一化、意图/技能识别、Query 改写、权限过滤、上下文组装 | 接入层、ContextAssembler、RetrievalService | 部分（无意图分类/改写） | P0/P1 |
| 决策 | 用哪个模型？要不要规划？调哪些工具？能否执行？ | 模型路由、Planner、工具选择、预算检查、写策略审批 | ModelRouter、AgentRuntime、PermissionGate | 部分（路由已建，无 Planner） | P0/P1 |
| 执行 | 怎么稳定跑完？失败怎么办？ | 工具调度、循环控制、并行、超时、重试、降级、SSE | ToolScheduler、AgentRuntime、Guardrails | 较完整（无并行/检查点） | P1 |
| 记忆 | 记住什么？忘掉什么？如何检索？ | 会话状态、长期记忆、知识库、向量/FTS、冲突与衰减 | MemoryService、SessionStore、RetrievalService | 部分（服务端会话已建） | P0/P1 |
| 学习 | 怎么知道变好了？怎么安全上线？ | 评测集、指标、反馈、灰度、回滚、失败挖掘 | EvalService、Metrics、Canary | 较薄（有检索评测） | P1/P2 |

### 2.1 生命周期闭环

```text
感知 → 决策 → 执行 → 记忆 → 学习
  ↑                              │
  └──────── 反馈 / 评测 / 灰度 ←──┘
```

- 感知产出「意图 + 上下文 + 权限范围」；
- 决策产出「模型档位 + 计划 + 工具集合 + 审批要求」；
- 执行产出「答案 + 来源 + 工具结果 + 降级原因」；
- 记忆沉淀「会话、事实、偏好、知识」；
- 学习用评测与反馈反过来调整 Prompt、模型路由、工具与检索参数。

---

## 3. 总体架构

```text
┌──────────────────────────────────────────────────────────────┐
│ 接入层  Web SPA（REST/SSE）                                   │
│         未来：Open API / IM / 企业微信 / 飞书 / MCP Client      │
│         鉴权 · 会话路由 · 限流 · 灰度                          │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 编排/运行时层                                                 │
│  AgentService → AgentRuntime(LangGraph ReAct)                 │
│  → Planner(可选) → ToolScheduler → ContextAssembler → LoopGuard│
│  → SSE 事件                                                   │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 能力/工具层                                                   │
│  ToolRegistry(8) · SkillRegistry(4) · RAG · 外部抓取           │
│  MCP(预留) · 代码沙箱(预留)                                    │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 模型层                                                        │
│  ModelRouter(强/小) → PromptRegistry → StructuredOutput        │
│  → 参数档位 → 降级链 / 熔断                                    │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 记忆与知识层                                                   │
│  SessionStore · MemoryService · RetrievalService · ACL        │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 存储层                                                        │
│  SQLite(30 实体表 + 2 FTS5) · Markdown 事实源 · 文件存储        │
└──────────────────────────────────────────────────────────────┘

横切：治理与可观测（Trace / 日志 / 指标 / 评测 / 灰度 / 审批 / 审计 / 护栏）
```

### 3.1 依赖方向

```text
routers → agent_service → agent_runtime → tools/skills → knowledge
                                              ↓
                                        database / 文件
```

硬约束：

1. `routers` 不写业务、不直接访问数据库。
2. `knowledge` 不反向依赖 `ai` 与 `routers`。
3. `tools` 只通过 `knowledge` 的 service 访问数据。
4. 治理模块（日志、指标、护栏）被调用，不反向调用业务。
5. 前端只通过 `web/src/api` 访问后端。

---

## 4. 核心模块与职责边界

| 模块 | 职责 | 输入 | 输出 | 依赖 | 现状 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `AgentGateway`（接入） | 鉴权、限流、会话解析、渠道适配 | HTTP/SSE | `Principal + Session` | `auth/ratelimit` | Web 已有；渠道抽象待建 |
| `AgentService` | 门面：能力、真/降级切换、运行记录 | `AgentRequest` | `AgentAnswer` / 事件流 | Runtime、ActivityLog | 已有 |
| `AgentRuntime` | ReAct 循环、工具调度、预算、SSE | 上下文、技能、工具 | 事件流 | Model、Tools、Skills | 已有（LangGraph） |
| `ContextAssembler` | 组装系统提示、摘要、记忆、检索、工具结果 | 会话、检索、预算 | 消息数组 + 来源表 | Memory、Retrieval | 已建（P1：`ai/context_assembler.py`；记忆块+问题，系统提示仍由图持有） |
| `ModelRouter` | 按任务选强/小模型与参数 | 任务类型、预算 | 模型配置 | LLM Adapter | 已建（P0：`ai/model_router.py`，默认行为不变） |
| `PromptRegistry` | Prompt 模板、版本、变量 | skill/version | 渲染后 Prompt | — | 已建（P0：`ai/prompts.py`） |
| `ToolRegistry` | 工具元数据、schema、权限 | 工具名 | 工具对象 | Tools | 已有雏形 |
| `SkillRegistry` | 技能→工具白名单、写权限、默认能力 | skill id | 技能配置 | ToolRegistry | 已有 |
| `PermissionGate` | 角色 × 技能 × 工具 × 写策略复核 | Principal、工具 | allow/deny/confirm | Auth、Skills | 已有 |
| `MemoryService` | 长期记忆 CRUD、审批、衰减 | 文本/条目 | 记忆条目 | DB、Markdown | 已有 v1 |
| `SessionStore` | 会话、消息、运行记录 | session_id | 历史/摘要 | DB | 已建（P0：`ai/session_store.py` + 3 表） |
| `RetrievalService` | FTS + 向量 + RRF + 过滤 | query/scope | 来源列表 | DB、Embedder | 已有 |
| `Guardrails` | 注入隔离、输出校验、脱敏 | 输入/输出 | 安全结果 | — | 已建（P0：`app/guardrails.py`，中立横切层） |
| `EvalService` | 黄金集、检索/回答指标 | 数据集 | 指标 | Retrieval/Agent | 已有检索评测 + P1 门禁（`evaluator/gate.py`） |
| `Trace/Metrics` | trace_id、日志、指标 | 运行事件 | 日志/指标 | — | 待建 |

---

## 5. 技术栈选型

| 层 | 选型 | 理由 | 演进 |
| :--- | :--- | :--- | :--- |
| 接入 | FastAPI + SSE | 与现有后端一致；SSE 足够单机流式 | 开放 API/IM 复用 |
| 编排 | LangGraph `create_agent` | 已有 ReAct、工具调用、流式事件 | 可选 Planner，不引入多 Agent |
| 模型 | OpenAI-compatible Adapter | DeepSeek/兼容网关均可 | ModelRouter + 备用 Provider |
| 结构化 | Pydantic v2 | 已在用；零新增依赖 | JSON Schema + 一次修复 |
| 检索 | SQLite FTS5 + 向量余弦 | 单机零服务；可离线 | `sqlite_vec` |
| 存储 | SQLite WAL + Markdown | 事实源可迁移、可重建索引 | 版本化迁移 |
| 前端 | Vue 3 + Pinia + Vite | 现有栈 | 不因 Agent 改框架 |
| 测试 | pytest + vitest | 现有基线 281 / 84 | 增加评测与契约测试 |
| 观测 | JSON 日志 + 内部指标接口 | 单机无需 OTel | 多实例再上 OTel |

**不新增依赖**：不引入 tiktoken（用 Provider usage）、不引入 Redis、不引入向量数据库、不引入工作流引擎。

---

## 6. 接口规范

### 6.1 HTTP API（现有）

| 方法 | 路径 | 用途 | 权限 |
| :--- | :--- | :--- | :--- |
| POST | `/api/agent/ask` | 同步问答 | 作者 |
| POST | `/api/agent/ask/stream` | SSE 流式问答 | 作者 |
| POST | `/api/agent/ask/approve` | 确认/拒绝写操作 | 作者 |
| GET | `/api/ai/status` | 模型与依赖状态 | 作者 |
| GET | `/api/ai/capabilities` | 技能/工具/写策略 | 作者 |
| GET/PUT | `/api/ai/ops` | Agent 运维配置 | 作者 |
| GET/DELETE | `/api/ai/activity` | 活动日志 | 作者 |
| GET | `/api/agent/sessions` | 服务端会话列表 | 作者 |
| GET/DELETE | `/api/agent/sessions/{id}` | 会话详情（消息 + 运行）/ 删除 | 作者 |
| GET | `/api/workbench/briefings` | 例行简报索引（开关与时间） | 作者 |
| GET/POST | `/api/workbench/briefings/{day}` | 读取 / 手动生成某日简报 | 作者 |
| POST | `/api/ai/jobs/{job_id}/run` | 管理任务 | 作者 |
| GET | `/api/ai/logs` | 调用日志 | 作者 |

### 6.2 请求 / 响应模型

```text
AgentRequest:
  query: str
  scope: unified | personal | llmwiki
  mode: fast | balanced | quality | null
  skill: general_qa | wiki_maintain | summarize | writing | null
  stream: bool
  capabilities: {library, web, tools, workflow} | null
  session_id: str | null          # 新增（P0）

AgentAnswer:
  answer: str
  tool_calls: AgentToolCall[]
  sources: SourceRef[]
  token_usage: {prompt_tokens, completion_tokens, total_tokens}
  mode: str
  trust: high | medium | low
  degraded_reason: str
  run_id: str                     # 新增（P0）
  session_id: str                 # 新增（P0）

SourceRef:
  source_type / source_id / source_path / source_content /
  source_chunk_id / kind / score / trust(library|external|inference|none)
```

### 6.3 SSE 事件契约

现有序列：`plan_start → tool_call* → sources → delta* → done`

| 事件 | 载荷 | 说明 |
| :--- | :--- | :--- |
| `plan_start` | `{query, scope, mode, skill, caps}` | 开始运行 |
| `tool_call` | `{name, params, result_summary, need_approval}` | 工具调用/结果 |
| `sources` | `SourceRef[]` | 来源汇总 |
| `delta` | `string` | 增量文本 |
| `done` | `{answer, sources, token_usage, trust, degraded_reason, run_id, session_id}` | 收尾 |

P0 增加（只增不改）：

| 事件 | 载荷 | 用途 |
| :--- | :--- | :--- |
| `step` | `{stage, label, ms}` | 感知/检索/规划/执行/校验进度 |
| `approval_required` | `{name, params, reason}` | 明确等待用户确认 |
| `error` | `{code, message, retryable}` | 可恢复错误 |
| `heartbeat` | `{ts}` | 长任务保活 |

前端只依赖事件类型，不解析自由文本；后端保证同一事件字段向后兼容。

### 6.4 工具契约

```text
ToolMeta:
  name / desc / params_schema / write / scopes /
  trust / timeout_ms / idempotent / cost

ToolResult:
  {ok, data, sources, error, meta:{tool, ms, trust}}
```

规则：

- 写工具必须声明 `write=true`，并走 `PermissionGate`；
- 只读工具可并行；写工具串行；
- 同一工具同参数重复调用 → 命中缓存或拒绝；
- 工具异常不抛出到用户，转成 `ToolResult.error`。

### 6.5 技能契约

```text
Skill:
  id / name / desc / tools[] / writable /
  prompt_id / prompt_version / model_profile /
  default_capabilities
```

现有 4 个技能：

| 技能 | 工具 | 写 | 典型场景 |
| :--- | :--- | :--- | :--- |
| `general_qa` | `kb_search / kb_read` | 否 | 日常问答 |
| `wiki_maintain` | `ledger_status / kb_list / wiki_search / wiki_read / kb_read / kb_ingest_into_wiki / kb_evict_from_wiki` | 是 | Wiki 维护 |
| `summarize` | `kb_read / wiki_read` | 否 | 摘要 |
| `writing` | `kb_read` | 否 | 写作上下文 |

### 6.6 错误码

| 错误码 | 含义 | 可重试 | 用户可见 |
| :--- | :--- | :--- | :--- |
| `agent_unavailable` | Agent 未就绪 | 是 | 稍后重试 |
| `model_unavailable` | 模型连接失败 | 是 | 已降级/稍后重试 |
| `permission_denied` | 角色/工具/写策略不允许 | 否 | 无权限 |
| `approval_required` | 需要确认 | — | 展示待确认 |
| `budget_exceeded` | 步数/Token 超限 | 否 | 已提前收尾 |
| `tool_timeout` | 工具超时 | 是 | 部分结果 |
| `tool_failed` | 工具失败 | 视工具 | 部分结果 |
| `structured_output_invalid` | 模型输出不合 schema | 是（一次） | 已重试/降级 |
| `context_too_large` | 上下文超预算 | 否 | 已裁剪 |
| `rate_limited` | 限流 | 是 | 稍后重试 |

---

## 7. 关键数据流

### 7.1 同步问答

```text
POST /api/agent/ask
→ 鉴权 / 限流 / 会话解析
→ AgentService.run
→ Runtime: 检索 → 模型 → 工具 → 综合
→ AgentAnswer（含 sources / trust / degraded_reason）
→ 写 ai_call_logs / agent_activity_log
```

### 7.2 流式问答

```text
POST /api/agent/ask/stream
→ SSE: plan_start → tool_call* → sources → delta* → done
→ 前端 normalizeStream → 消息气泡增量更新
```

### 7.3 审批写回

```text
模型请求写工具
→ PermissionGate: blocked / confirm / auto
→ confirm: 入队，不执行，tool_call.need_approval=true
→ 用户 POST /api/agent/ask/approve
   ├─ 拒绝 → 零副作用
   └─ 确认 → 服务端复核 → wiki_ops 执行 → 活动日志
```

### 7.4 记忆写入

```text
用户输入
→ memory_service.extract_from_text
→ 偏好自动生效；事实进入审批队列
→ 审批通过 → memory_item + Markdown 事实源 + memory_history
```

### 7.5 检索 / 索引

```text
写入：Markdown 落盘 → documents/chunks/FTS → embedding（可选）
查询：Query 改写（P1）→ FTS + 向量 → RRF → 权限过滤 → 去重 → TopK
```

### 7.6 学习 / 评测

```text
黄金集 → 运行检索/Agent → 指标（Recall@K / nDCG / MRR / 回答质量）
→ 对比基线 → 灰度 Prompt/模型 → 指标不回退 → 全量
```

---

## 8. 分层设计

### 8.1 接入层

**目标**：多渠道统一入口，鉴权、会话路由、限流、灰度。

**现状**：Web SPA + REST/SSE；PBKDF2 + 会话 Token；作者/读者；登录限流。

**设计**：

- `ChannelAdapter` 接口：`authenticate / resolve_session / rate_limit / canary`。
- Web 先实现；Open API、IM、企业微信/飞书后续复用。
- 开放 API Token：scope（只读/读写）、过期时间；只读只能检索/读取。
- 限流维度：principal + channel + route；登录更严。
- 灰度：按渠道/用户/会话比例路由模型或 Prompt。

**边界**：不做多租户；不做公网开放注册。

### 8.2 编排 / 运行时层

**目标**：任务理解、规划拆解、工具调度、循环执行、状态管理、上下文组装。

**现状**：LangGraph ReAct；`max_steps` / `max_tokens`；SSE；`degraded_reason`；上下文已收敛到 `ContextAssembler`；只读工具单飞复用；仍无 Planner、无检查点。

**设计**：

```text
idle → understand → retrieve → plan(optional) → act → observe
     → (need more? act) → synthesize → verify → done
```

- `understand`：技能识别、权限/预算检查。
- `retrieve`：按需检索，不强制每轮。
- `plan`：复杂任务一次强模型规划；简单任务跳过。
- `act`：只读并行（工具为 `async def`）、同参单飞复用（`tools._memo`）、写串行。
- `observe`：结果校验、去重、截断。
- `synthesize`：强模型综合，强制来源。
- `verify`：来源、预算、敏感信息、空结果。

**检查点**：本期不引入——审批走 confirm 队列（ADR-79），会话/运行已落库可回放；审批后断点恢复列为后续可选。

**边界**：不做多 Agent、不做 DAG 引擎、不做长时后台自主运行。

### 8.3 能力 / 工具层

**目标**：函数调用、RAG、沙箱、外部 API、MCP，按权限与白名单开放。

**现状**：8 工具、4 技能、写门控、RAG、外部抓取；无 MCP、无沙箱。

**设计**：

- ToolRegistry 元数据补全（scopes/trust/timeout/idempotent/cost）。
- 权限矩阵：作者/读者 × 只读/写/外部。
- MCP：先 Client（只读），后 Server（Boke 能力外露）。
- 沙箱：默认关，作者可开，独立进程 + 超时 + 不挂载数据根。
- 外部 API：域名白名单 + SSRF + 超时 + 缓存。
- 统一 `ToolResult` 契约。

**边界**：不做工具市场；不允许模型发明工具名。

### 8.4 模型层

**目标**：统一模型路由、Prompt 模板、参数档位、结构化输出、降级。

**现状**：单一模型 + 全局温度 0.7；无路由、无 Prompt 注册表、无 schema 校验。

**设计**：

| 档位 | 用途 | 参数倾向 |
| :--- | :--- | :--- |
| `chat_strong` | 规划、复杂问答、综合 | 温度 0.3–0.5，预算高 |
| `chat_small` | 分类、改写、摘要、参数修复 | 温度 0–0.3，预算低 |
| `embed` | 向量化 | 固定维度、批量 |
| `rerank`（未来） | 重排 | Top-N |

- PromptRegistry：模板 + 版本 + 变量。
- StructuredOutput：Pydantic/JSON Schema + 一次修复。
- 降级链：primary → secondary → demo；连接类才切换。
- 参数与版本写入调用日志。

**边界**：不引入外部网关；不做模型自动评测选型。

### 8.5 记忆与知识层

**目标**：短期会话、长期记忆、向量库、知识库与权限过滤。

**现状**：前端会话 + memory v1 + FTS/暴力向量；无服务端会话、无字段级 ACL。

**设计**：

- 会话表：`agent_sessions / agent_messages / agent_runs`。
- 长期记忆：memory v1 + 审批 + 冲突/衰减。
- 向量：短期暴力 + embedding 缓存；中期 `sqlite_vec`。
- 权限：检索前过滤 `visibility / owner / domain / source_type`。
- 上下文组装：系统 20% / 记忆 15% / 检索 45% / 工具 20%。

**边界**：不跨用户共享记忆；不存密钥与完整外部网页。

### 8.6 存储层

**目标**：会话、记忆、向量、业务库、对象存储。

**现状**：SQLite 30 实体表 + 2 FTS5；Markdown 事实源；文件存储；无会话表/对象存储。

**设计**：

| 数据 | 位置 | 保留 |
| :--- | :--- | :--- |
| 会话/消息/运行 | `agent_sessions/messages/runs` | 90 天 |
| 调用日志 | `ai_call_logs` | 30 天 |
| 活动日志 | `agent_activity_log` | 200 条滚动 |
| 记忆 | `memory_*` + Markdown | 长期 |
| 向量 | `chunks` → `chunks_vec` | 随文档重建 |
| 业务 | 现有 30 表 | 版本化迁移 |
| 文件 | 数据根 | 备份 |

- SQLite 单写；不提前上 Redis/PG。
- Markdown 不可替代；`boke.db` 可重建。
- 备份：Markdown 打包 + `.backup`，不含 Key。

**边界**：对象存储、多机共享存储按触发条件再上。

### 8.7 治理与可观测层

**目标**：Trace、日志、指标、评测、灰度、审批、审计、护栏。

**现状**：调用日志、活动日志、检索评测、审批、审计；无 trace、无指标、无灰度、无全入口护栏。

**设计**：

- Trace：`trace_id / session_id / run_id` 贯穿。
- 指标：请求量、成功率、P50/P95、Token、工具成功率、降级率、审批率。
- 评测：黄金集 + CI 门禁；回答质量 P2。
- 灰度：模型/Prompt/技能版本；百分比/白名单；一键回滚。
- 审批：blocked/confirm/auto；去重；拒绝零副作用。
- 护栏：`app/guardrails.py`（清洗/包裹/打标）、输出 schema、脱敏、SSRF、限流。

**边界**：不做 SIEM/告警平台；单机先保证可查可回放。

---

## 9. 异常处理机制

### 9.1 异常分类

现有 `AgentRunError.kind`：`input / dependency / permission / budget / internal`。

| 类别 | 示例 | 处理 |
| :--- | :--- | :--- |
| input | 空问题、参数非法 | 直接 400，不重试 |
| dependency | 模型/工具连接失败 | 重试 + 熔断 + 降级 |
| permission | 角色/写策略不允许 | 403，不重试 |
| budget | 步数/Token 超限 | 提前收尾，返回部分结果 |
| internal | 未预期异常 | 泛化错误 + 日志 + trace_id |

### 9.2 重试矩阵

| 操作 | 重试 | 说明 |
| :--- | :--- | :--- |
| 模型连接/超时 | 3 次，指数退避 + 抖动 | 鉴权/参数错误不重试 |
| 只读工具 | 1–2 次 | 幂等才重试 |
| 写工具 | 不重试 | 必须人工确认 |
| Embedding | 3 次 + 熔断 | 批量失败拆分重试 |
| 数据库写 | 不自动重试 | 由事务/用户重试 |

### 9.3 降级矩阵

| 场景 | 降级 |
| :--- | :--- |
| 强模型不可用 | 切小模型/备用 Provider |
| 全部模型不可用 | demo 模板回答 |
| 检索不可用 | 仅模型回答，`trust=inference` |
| 工具失败 | 返回部分结果 + `tool_failed` |
| 预算超限 | 提前收尾 + `degraded_reason` |
| 结构化输出失败 | 一次修复；仍失败则纯文本 |

### 9.4 用户可见性

- 所有降级写 `degraded_reason`，前端展示但不阻塞。
- 部分结果必须标注「未完成/已降级」。
- 错误信息不泄露堆栈、Key、路径。
- 每次失败带 `trace_id` 便于定位。

### 9.5 超时与预算

| 项 | 建议值 |
| :--- | :--- |
| 单次模型调用 | 60s |
| 单次工具调用 | 15s |
| 单次 Agent 总时长 | 120s |
| 最大步数 | 可配置，默认 8 |
| 最大 Token | 可配置，默认按模式 |

---

## 10. 性能优化策略

### 10.1 检索

- 模式化 TopK：`fast` 小、`balanced` 中、`quality` 大。
- FTS + 向量 RRF 合并，按来源去重。
- 片段截断 + 预算裁剪。
- Embedding 按内容 hash 缓存。
- 权限过滤前置，避免无效排序。

### 10.2 模型

- 强/小模型分工，减少强模型调用。
- 上下文压缩：会话摘要 + 片段裁剪。
- 流式输出，降低感知延迟。
- 连接复用；按 provider 熔断。

### 10.3 数据库

- 关键索引：`documents(public, updated_at)`、`documents(category)`。
- 列表 SQL 分页（P2）。
- 批量查询，避免 N+1。
- WAL + `busy_timeout`。

### 10.4 接口与前端

- `/api/**` no-store；静态资源强缓存。
- gzip/br；SSE 关闭缓冲。
- 首屏分包、3D 懒加载。
- 长任务不阻塞请求线程（未来后台任务）。

### 10.5 目标值（待基线验证）

| 指标 | 目标 |
| :--- | :--- |
| `/api/search` P95 | < 300ms（本地） |
| Agent 首 token | < 3s |
| 普通问答总时长 | < 15s |
| 工具成功率 | > 99%（本地） |
| 降级率 | < 1%（正常网络） |

> 这些是设计目标，不是当前实测值；P2 建立基线后回填。

---

## 11. 可扩展性设计

### 11.1 扩展点

| 扩展 | 方式 | 不需要改 |
| :--- | :--- | :--- |
| 新工具 | `tools.py` 注册 + `TOOL_META` + 技能白名单 | 内核 |
| 新技能 | `SKILLS` + Prompt + 工具 + 前端开关 | 内核 |
| 新模型 | Provider Adapter + 模型档位 + 路由规则 | 工具/技能 |
| 新渠道 | `ChannelAdapter` 实现 | Agent 内核 |
| 新存储 | Repository 接口 + 迁移 | 业务层 |
| 新 Prompt | Registry 新版本 + 灰度 | 代码 |

### 11.2 版本化

- Prompt：`prompt_id + version`，写入调用日志。
- 工具：`tool_version`，参数变更需兼容或新增工具名。
- 数据库：版本化迁移，先备份后升级。
- API/SSE：只增字段，不改事件名；废弃字段保留一个版本。

### 11.3 插件边界

- 不做动态加载任意代码；工具/技能通过注册表 + 重启生效。
- 第三方能力优先走 MCP，而不是直接 import。
- 沙箱能力独立进程，不与主进程共享内存/Key。

---

## 12. 安全与护栏

| 风险 | 护栏 |
| :--- | :--- |
| Prompt 注入 | `app/guardrails.py`：外部内容加边界标记；系统提示声明「仅资料」 |
| 越权写 | 角色 + 技能白名单 + 写策略 + 服务端复核 |
| 路径穿越 | `security.resolve_allowed` |
| SSRF | `_ssrf` + 域名白名单 |
| 密钥泄露 | Key 不落库、不回显、日志脱敏 |
| XSS | Markdown 渲染 DOMPurify |
| 限流 | 登录/注册/开放 API 分级 |
| 审计 | 活动日志 + 管理后台审计 |

---

## 13. 开发实施路径

### P0：可观测与会话地基（已实施 2026-11-27）

| 交付 | 内容 | 验收 | 状态 |
| :--- | :--- | :--- | :--- |
| Trace | `trace_id/run_id/session_id` 贯穿 | 任一请求可串起模型/工具/DB | ✅ 单进程内 trace_id=run_id，`plan_start`/`done`/`AgentAnswer` 均下发 |
| 会话 | `agent_sessions/messages/runs` + 读写接口 | 5 轮追问不丢上下文 | ✅ `GET/DELETE /api/agent/sessions*`；前端 `session_id` 透传并持久化 |
| 路由 | `ModelRouter` + 参数档位 | 强/小模型可按任务切换 | ✅ `ai/model_router.py`；默认档位与旧行为一致，小模型需 `BOKE_LLM_MODEL_SMALL` |
| Prompt | Registry + 版本 | 日志可见 prompt_version | ✅ `ai/prompts.py`；技能提示迁入注册表（v1） |
| 结构化 | JSON Schema + 一次修复 | 规划/工具参数 100% 校验 | ✅ `ai/structured.py`（`parse_json` / `complete_json`） |
| 护栏 | `prompt_guard` 全入口 | 注入样例不越权 | ✅ `app/guardrails.py`：清洗/包裹/打标，覆盖工具结果、记忆块、工作台外部资料 |

**实施要点**：

- 护栏放在 `server/app/guardrails.py`（横切层），而非计划中的 `ai/prompt_guard.py`——`knowledge` 不得反向依赖 `ai`，中立层是唯一不破坏依赖方向的位置（ADR-85）。
- 落库采用「尽力而为」：`session_store` 写失败只记 warning，回答链路不受影响；运行行先写 `running`，收尾更新为 `ok/degraded`。
- 新增测试 `server/tests/test_agent_p0.py`（8 项）；基线 pytest 239 → 247，vitest 84、vue-tsc、build 均通过。

**依赖**：无。**风险**：迁移需备份数据库。

### P1：编排与学习闭环

| 交付 | 内容 | 验收 | 状态 |
| :--- | :--- | :--- | :--- |
| ContextAssembler | 预算分配、去重、来源表 | 上下文可解释、可裁剪 | ✅ `ai/context_assembler.py`；记忆块截断，元信息随 `plan_start.context` 下发 |
| Planner | 复杂任务一次规划 | 多步任务成功率提升 | ⏸ 暂缓：与现有 ReAct + confirm 队列重叠，收益待验证 |
| 工具调度 | 只读并行、重复调用防护 | 无死循环 | ✅ 工具均为 `async def`（并行）；`tools._memo` 单飞 + 同参复用，写工具不缓存 |
| 检查点 | 审批后恢复 | 确认后继续不重跑 | ⏸ 暂缓：审批走 confirm 队列（ADR-79），不做图状态断点恢复 |
| 评测 | 黄金集 + CI 门禁 | 指标下降即失败 | ✅ `evaluator/gate.py` + `python -m app.cli.main eval-gate`；无评估集/无基线时 skipped |

> 取舍：P1 采用最小闭环，只做可验证且有明确收益的三项；Planner 与检查点留待触发条件（多步任务失败率可量化、confirm 队列无法满足恢复需求）。

### P2：渠道与外部能力

| 交付 | 内容 |
| :--- | :--- |
| MCP | Client（只读）→ Server |
| 开放 API | Token + scope + 限流 |
| IM | 企业微信/飞书适配 |
| 灰度 | 模型/Prompt/技能版本 |
| 向量 | `sqlite_vec` |
| 沙箱 | 可选、默认关 |

### P3：按触发条件

- 多实例 → Redis / PostgreSQL / 共享存储；
- 多用户 → RBAC / 租户隔离；
- 多机/大文件 → 对象存储；
- 多 Agent → 仅当任务复杂度与收益被验证。

---

## 14. 测试与验证标准

### 14.1 测试分层

| 类型 | 范围 | 工具 | 门禁 |
| :--- | :--- | :--- | :--- |
| 单元 | 工具契约、权限、路由、组装、记忆 | pytest | 全绿 |
| 集成 | ask/stream/approve、检索、降级 | pytest + httpx | 全绿 |
| 前端 | 事件渲染、审批、设置 | vitest | 全绿 |
| E2E | 知识库对话、工作台对话、审批写回 | 浏览器走查 | 主流程通过 |
| 评测 | 检索指标、回答质量 | 黄金集 | 不低于基线 |
| 安全 | 注入、越权、SSRF、路径穿越 | pytest | 无高危 |
| 性能 | P95、Token、内存 | bench（P2）；评测门禁 `eval-gate`（P1） | 达标 / 不低于基线 |

### 14.2 验收矩阵

| 能力 | 验收标准 |
| :--- | :--- |
| 感知 | 技能识别正确；检索范围/权限正确 |
| 决策 | 强/小模型路由符合规则；复杂任务有规划 |
| 执行 | 工具调用成功/失败可见；写操作必须确认 |
| 记忆 | 会话可恢复；记忆审批后可检索 |
| 学习 | 评测可复现；灰度可回滚 |

### 14.3 回归基线

- 后端：pytest 281（当前）；
- 前端：vitest 84（当前）；
- 类型：`vue-tsc` 0 错；
- 构建：`npm run build` 成功；
- 每次结构级改动更新 `docs/process/INDEX.md` 与 `project-memory`。

---

## 15. 部署方案

### 15.1 开发

```bash
cd server
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8765

cd web
npm run dev
```

### 15.2 生产（单机）

```text
nginx（TLS / 静态 / SSE 反代）
  → uvicorn 单 worker（systemd）
  → SQLite + Markdown 数据根（持久卷）
  → 备份脚本（Markdown 打包 + SQLite .backup）
```

- `deploy/nginx.conf`、`deploy/boke.service`、`deploy/backup.sh`、`deploy/README.md`。
- 单 worker：SQLite 写锁 + 进程内缓存；多 worker 需先迁移存储。
- 健康检查：`/api/health`。
- 日志：JSON 行日志；P0 增加 trace_id。
- 指标：P0 增加 `/api/metrics`（仅作者）。

### 15.3 升级与回滚

1. 备份数据根与 `boke.db`。
2. 应用迁移（只增列/表）。
3. 构建前端，切换 `web_dist`。
4. 重启后端，检查 `/api/health`。
5. 回滚：代码回退 + 数据备份恢复；Prompt/模型版本可单独回滚。

### 15.4 Docker（可选）

- 两容器：nginx + api；SQLite 数据卷；单副本。
- 当前不默认提供，按换机/交付需求再上。

---

## 16. 风险与开放问题

| 风险 | 影响 | 缓解 |
| :--- | :--- | :--- |
| 过度设计 | 复杂度上升 | 每层最小闭环；P0 只做地基 |
| SQLite 并发 | 写锁/长任务 | 单 worker；任务拆分；触发后换库 |
| Prompt 注入 | 数据外泄/越权 | guardrails + 权限复核 |
| 模型成本 | 费用不可控 | 路由 + 预算 + 缓存 |
| 记忆污染 | 错误事实长期存在 | 审批 + 来源 + 冲突检测 |
| 文档漂移 | 决策失真 | 结构级改动同步索引与记忆 |
| 评测缺失 | 无法判断变好 | P1 黄金集 + CI |

开放问题：

1. 服务端会话保留期 90 天是否合适？
2. 是否允许读者使用 Agent（当前仅作者）？
3. 回答质量评测用 RAGAS 还是自建规则？
4. `sqlite_vec` 的触发阈值（文档量/延迟）？
5. 是否开放 MCP Server 给外部客户端？

---

## 17. 附录

### 17.1 当前实现映射

| 能力 | 文件 |
| :--- | :--- |
| 入口/门面 | `server/app/ai/agent_service.py` |
| 运行时 | `server/app/ai/langgraph_agent.py` |
| 工具 | `server/app/ai/tools.py` |
| 技能 | `server/app/ai/skills.py` |
| 模型适配 | `server/app/ai/llm_adapter.py` |
| 调用日志 | `server/app/ai/call_logs.py` |
| 活动日志 | `server/app/ai/activity_log.py` |
| 管理任务 | `server/app/ai/maintenance.py` |
| 检索 | `server/app/knowledge/search_service.py` |
| 记忆 | `server/app/knowledge/memory_service.py` |
| 评测 | `server/app/knowledge/evaluator/` |
| 存储 | `server/app/db/database.py` |
| 接入 | `server/app/routers/agent.py`、`routers/ai.py` |
| 前端内核 | `web/src/components/ai/useAiChat.ts`、`AiChatCore.vue` |
| 前端 API | `web/src/api/agent.ts`、`ai.ts` |

### 17.2 当前 API 清单

见 §6.1；未来新增：`GET /api/agent/sessions`、`GET /api/agent/sessions/{id}`、`POST /api/agent/feedback`、`GET /api/metrics`。

### 17.3 当前数据表（30）

`users / sessions / documents / chunks / tags / entry_tags / links / graph_nodes / graph_edges / llmwiki_docs / index_meta / index_manifest / rebuild_logs / domain_* / memory_* / post_* / page_views / music_* / comment_banned_words / ai_call_logs / agent_activity_log / admin_audit_logs`

### 17.4 与旧文档的关系

- 本文：架构总览 + 开发方案（现行）。
- `ai-agent-design_v1.0.md`：实现细节与历史决策（保留）。
- `agent-engineering-architecture_v1.0.md`：七层草稿（已归档，仅追溯）。
- `knowledge-evolution-plan_v1.0.md`：知识系统长期演进（P2–P4）。
- `system-architecture_v2.0.md`：系统分层、部署与技术栈（总纲）。
