# Boke Agent 工程架构设计（企业级分层适配）

版本：V1.0 | 日期：2026-11-27 | 状态：设计稿（待评审）
定位：把企业级 Agent 七层架构映射到 Boke 的「本地优先、单机单进程、SQLite + Markdown」形态，明确**当前已有什么、还缺什么、哪些不做、按什么顺序补**。
关联：`ai-agent-design_v1.0.md`（Agent 细节）、`system-architecture_v2.0.md`（系统分层与部署）、`knowledge-evolution-plan_v1.0.md`（知识演进）、`requirements-boke-v2.0.md` §A6。

---

## 0. 结论先行

1. **Boke 已经有七层雏形，但分布不均**：编排、能力、存储较实；模型路由、治理、接入较薄。
2. **不照搬企业级重组件**：不引入独立模型网关、外部向量库、消息队列、多 Agent 编排；全部以进程内模块补齐。
3. **最优先补五件事**：模型路由与 Prompt 注册表、结构化输出、服务端会话表、Trace/指标、全入口 `prompt_guard`。
4. **明确不做**：多租户/RBAC、跨设备同步、自动发布、全量 GraphRAG、默认开启代码沙箱、分布式 Tracing、对象存储（直到触发条件）。

---

## 1. 七层总览

```text
┌──────────────────────────────────────────────────────────────┐
│ 接入层   Web SPA（REST/SSE）                                  │
│          未来：Open API / IM / 企业微信 / 飞书 / MCP Client     │
│          职责：鉴权、会话路由、限流、灰度                        │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 编排/运行时层  AgentService → LangGraph ReAct → Tool Scheduler │
│                Context Assembler → Loop Guard → SSE            │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 能力/工具层   Tool Registry（8 个）/ Skill（4 个）/ RAG         │
│               外部抓取 / MCP（预留）/ 代码沙箱（预留）            │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 模型层   LLM Adapter → Model Router（强/小）→ Prompt Registry   │
│          结构化输出 → 参数档位 → 降级链                         │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 记忆与知识层  会话状态 / 长期记忆 / 向量与 FTS / 知识库权限过滤   │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│ 存储层   SQLite（30 表 + 2 FTS5）/ Markdown 事实源 / 文件存储    │
└──────────────────────────────────────────────────────────────┘

横切：治理与可观测层（Trace/日志/指标/评测/灰度/审批/审计/护栏）
```

---

## 2. 模型层

### 2.1 企业级目标

统一模型网关，集中管理模型路由（强模型/小模型分工）、Prompt 模板、`temperature / top_k / top_p`、结构化 JSON 输出与降级策略。

### 2.2 Boke 现状

| 能力 | 现状 | 位置 |
| :--- | :--- | :--- |
| Provider 适配 | DeepSeek / OpenAI-compatible，非流式 + 流式 | `server/app/ai/llm_adapter.py` |
| 模型配置 | `BOKE_LLM_MODEL`（默认 `deepseek-chat`） | `server/app/config.py` |
| 温度 | `BOKE_LLM_TEMPERATURE`（默认 0.7），全局一个值 | `server/app/config.py` |
| 运行时覆盖 | `settings.json` 可覆盖模型 / Key | `server/app/runtime_settings.py` |
| 重试 / 熔断 | `with_retry` + `CircuitBreaker` | `server/app/resilience.py` |
| 降级 | 真实模型 → demo 回退，`degraded_reason` 回传 | `langgraph_agent.py` |
| 结构化输出 | 无统一 JSON Schema 校验 | — |
| 模型路由 | 无，所有任务同一模型 | — |
| Prompt 模板 | 主要写在 `skills.py` / `llm_adapter` 系统提示里 | `skills.py`、`llm_adapter.py` |

### 2.3 适配设计

**（1）Model Router：进程内路由，不引入网关服务**

| 档位 | 用途 | 建议模型 | 关键参数 |
| :--- | :--- | :--- | :--- |
| `chat_strong` | 规划、复杂问答、最终综合 | 主模型（如 deepseek-chat） | temperature 0.3–0.5，max_tokens 较大 |
| `chat_small` | 分类、Query 改写、摘要、参数修复 | 小模型 / 同模型低预算 | temperature 0–0.3，max_tokens 较小 |
| `embed` | 向量化 | 配置的 embedding 模型 | 固定维度、批量 |
| `rerank`（未来） | 重排 | 交叉编码器或轻量打分 | Top-N |

路由规则放在 `ai/model_router.py`：
- 显式任务类型优先（`plan / synthesize / classify / rewrite / summarize / repair`）；
- 技能默认档位可配置（`general_qa → strong`，`summarize → small`）；
- 单次请求可被调用方覆盖，但受预算上限约束。

**（2）Prompt Registry：模板与版本分离**

- 位置：`server/app/ai/prompts/<skill>/<version>.md` 或 `prompts.py` 的只读注册表。
- 变量：`{question}`、`{context}`、`{sources}`、`{budget}`、`{tool_policy}`。
- 每个模板带 `version`，写入 `ai_call_logs`，便于灰度与回滚。
- 禁止在业务代码里拼接长 Prompt。

**（3）结构化输出**

- 规划、工具参数、评测结果统一用 Pydantic / JSON Schema 校验。
- Provider 支持 `response_format` 时优先使用；不支持时「JSON 解析 + 一次修复重试」。
- 校验失败返回 `degraded_reason=structured_output_invalid`，不把脏 JSON 传给工具。

**（4）参数档位**

- `temperature / top_p / top_k / max_tokens` 按档位配置，不再全局硬编码 0.7。
- 运行时设置页可调，但仅作者可写；每次调用记录实际参数。

**（5）降级链**

```text
primary(strong/small) → secondary（可选备用 provider）→ demo（离线模板）
```

- 连接类错误才切换；鉴权/参数错误不降级，直接暴露配置问题。
- 熔断按 provider + model 维度；半开试探。
- 统一写 `degraded_reason`、`model_used`、`prompt_version`。

### 2.4 边界

- 不引入 LiteLLM / OpenRouter 之类外部网关进程；当前单机不需要。
- 不做模型自动评测选型；模型切换由作者显式配置。

### 2.5 验收

- 同一问题在 `chat_small` 与 `chat_strong` 下可复现不同档位参数。
- 规划输出 100% 通过 JSON Schema；失败可解释降级。
- 每次调用日志包含 `model_used / prompt_version / temperature / top_p / tokens`。

---

## 3. 能力 / 工具层

### 3.1 企业级目标

函数调用、RAG、代码执行沙箱、外部系统 API、MCP 工具，按权限与白名单开放。

### 3.2 Boke 现状

| 能力 | 现状 |
| :--- | :--- |
| Tool Calling | LangGraph ReAct，工具注册表 `ALL_TOOLS` |
| 工具数量 | 8 个：`kb_search`、`wiki_search`、`kb_read`、`wiki_read`、`kb_list`、`ledger_status`、`kb_ingest_into_wiki`、`kb_evict_from_wiki` |
| 技能包 | 4 个：`general_qa`、`wiki_maintain`、`summarize`、`writing` |
| 权限 | 作者/读者角色；技能→工具白名单；`blocked / confirm / auto` 写策略；服务端复核 |
| RAG | `search_service` 混合检索（FTS5 + 向量） |
| 外部 API | `workbench_service`：GitHub Trending / 仓库 / 通用网页抓取 |
| MCP | 无 |
| 代码沙箱 | 无 |

### 3.3 适配设计

**（1）Tool Registry 作为唯一事实源**

每个工具补齐元数据：

```text
name / desc / params_schema / write / scopes / trust /
timeout / idempotent / cost / enabled
```

- `scopes`：`personal`、`wiki`、`collect`、`domain`。
- `trust`：`high / medium / low / untrusted`，随工具结果一起回传。
- `write` 工具必须走 `_write_gate`，并记录审批与审计。

**（2）权限矩阵**

| 角色 | 只读工具 | 写工具 | 外部抓取 |
| :--- | :--- | :--- | :--- |
| 作者 | 全部 | 按技能 + 写策略 | 可开 |
| 读者 | 检索/读取 | 禁止 | 默认关 |

- 前端隐藏只是体验；服务端必须二次校验。
- 工具白名单按技能声明，禁止「全量工具默认开放」。

**（3）MCP**

- 第一阶段：MCP **Client**（只读），把外部 MCP Server 的工具映射进 Tool Registry，名称加前缀 `mcp.<server>.<tool>`。
- 第二阶段：把 Boke 暴露为 MCP **Server**（`kb_search / kb_read / wiki_search`），供外部客户端使用。
- 当前不实现，先保留适配接口与命名空间，避免后续改名。

**（4）代码执行沙箱**

- 默认关闭，仅作者可开。
- 形态：独立子进程 + 超时 + 内存/输出上限；不挂载数据根、不继承 Key。
- 若未来容器化，再升级为容器沙箱。
- 当前不实现；文档明确「不做默认能力」，避免被误认为遗漏。

**（5）外部 API**

- 域名白名单 + `_ssrf` 校验 + 超时 + 结果缓存。
- 抓取内容作为 `untrusted` 来源，进 Prompt 前加边界标记。
- 写回外部系统必须 `confirm`。

**（6）统一工具结果契约**

```json
{"ok": true, "data": "...", "sources": [], "error": null, "meta": {"tool": "", "ms": 0, "trust": "medium"}}
```

### 3.4 边界

- 不做「工具市场」；工具由代码注册，按版本发布。
- 不允许模型自行发明工具名；解析失败直接拒绝。

---

## 4. 记忆与知识层

### 4.1 企业级目标

短期会话状态、长期记忆库、向量库、知识库与权限过滤。

### 4.2 Boke 现状

| 能力 | 现状 |
| :--- | :--- |
| 短期会话 | 前端 `useAiChat` + `sessionStorage`；后端无会话表 |
| 上下文压缩 | 会话层压缩（前端） |
| 长期记忆 | memory v1：`memory_item / memory_history / memory_edge / memory_block` + Markdown 事实源；ADD/UPDATE/DELETE/NOOP |
| 记忆审批 | 事实类记忆需审批 |
| 向量 | `chunks` 存 BLOB，默认暴力扫描；`sqlite_vec` 仅占位 |
| FTS | SQLite FTS5 |
| 知识分层 | 个人层 / 收集 / LLMwiki / 动态域 |
| 权限过滤 | 单作者 + 读者；`public/private/draft`；无字段级 ACL |

### 4.3 适配设计

**（1）短期会话落库**

新增：

- `agent_sessions`：`id / user_id / channel / title / summary / created_at / updated_at / expires_at`
- `agent_messages`：`id / session_id / role / content / tool_calls / sources / tokens / created_at`
- `agent_runs`：`id / session_id / trace_id / model / prompt_version / status / degraded_reason / started_at / finished_at`

用途：多轮追问、审批后恢复、审计与评测。前端仍可缓存，但服务端成为事实源。

**（2）长期记忆**

- 保持 memory v1，不急于上向量记忆。
- 补：冲突检测、衰减、来源引用、批量审批。
- 记忆写入必须先 `confirm`；拒绝零副作用。

**（3）向量与检索**

- 短期：暴力扫描 + `embedding` 缓存（按内容 hash）。
- 中期：`sqlite_vec` 真索引，保留暴力兜底。
- 检索链路：Query 改写（小模型）→ FTS + 向量 → RRF 合并 → 去重 → 预算裁剪 → 重排（未来）。

**（4）权限过滤**

- 检索前先过滤：`visibility`、`owner`、`domain`、`source_type`。
- 读者只能检索 `public`；作者可检索全部。
- 工具返回的来源必须带 `source_type / id / path / chunk_id / trust`。

**（5）上下文组装**

```text
System Prompt（技能 + 安全边界）
+ 会话摘要（最近 N 轮）
+ 长期记忆（相关条目）
+ 检索片段（按来源与信任度排序）
+ 工具结果（截断 + 标注）
```

预算建议：系统 20% / 记忆 15% / 检索 45% / 工具结果 20%，超限先裁工具结果与低分片段。

### 4.4 边界

- 不做跨用户共享记忆；单作者产品不需要。
- 不在记忆里存密钥、Token、完整外部网页。

---

## 5. 编排 / 运行时层

### 5.1 企业级目标

Agent 内核负责任务理解、规划拆解、工具调度、循环执行（Agentic Loop）、状态管理与上下文组装。

### 5.2 Boke 现状

| 能力 | 现状 |
| :--- | :--- |
| 内核 | LangGraph `create_agent`（ReAct） |
| 门面 | `agent_service`：真实 Agent / demo 回退 |
| 循环保护 | `max_steps`、`max_tokens`、`degraded_reason` |
| 状态 | 单次请求内；无检查点 |
| 规划 | 无显式 Planner；由模型自行决定 |
| 上下文 | 拼接 query + 工具结果；会话压缩在前端 |
| 流式 | SSE：步骤 / 工具 / 来源 / 用量 / 降级 |
| 多 Agent | 无（也不建议） |

### 5.3 适配设计

**（1）Agentic Loop 状态机**

```text
idle → understand → retrieve → plan(optional) → act → observe
     → (need more? act) → synthesize → verify → done
```

- `understand`：技能识别、权限与预算检查。
- `retrieve`：按需检索，不强制每轮都检索。
- `plan`：仅复杂任务调用一次强模型；简单任务跳过。
- `act`：工具调度，串行优先；只读工具可并行。
- `observe`：工具结果校验、去重、截断。
- `synthesize`：强模型综合，强制来源引用。
- `verify`：检查来源、预算、敏感信息、空结果。

**（2）单 Agent + 技能，不上多 Agent**

- 多 Agent 会带来路由、通信、成本、排障复杂度；当前场景不需要。
- 复杂任务用「一次 Planner + 单 Agent 执行」即可。

**（3）检查点与恢复**

- 会话与运行状态落 `agent_sessions / agent_runs`。
- 审批场景：`confirm` 入队 → 用户批准 → 从检查点继续。
- 不支持任意步骤回滚；只保证「审批前后可恢复」。

**（4）工具调度**

- 只读工具可并行（`kb_search` + `wiki_search`）。
- 写工具串行，必须审批。
- 同一工具同参数重复调用 → 直接返回缓存/拒绝，防死循环。
- 连续 2 次无新增来源 → 提前收尾并说明。

**（5）上下文组装器**

独立 `ai/context_assembler.py`，输入：技能、会话摘要、记忆、检索结果、工具结果、预算；输出：消息数组 + 来源表。禁止在 Agent 内核里到处拼字符串。

**（6）SSE 事件契约**

```text
step / tool_start / tool_end / source / token / degraded / approval_required / done / error
```

前端只依赖事件类型，不解析自由文本。

### 5.4 边界

- 不做 DAG 工作流编排器；工作流是「管理任务」的固定函数，不是通用引擎。
- 不做长时间后台自主运行；每次请求有预算与超时。

---

## 6. 治理与可观测层

### 6.1 企业级目标

Trace/日志、指标监控、评测集、灰度发布、审批与审计、安全护栏。

### 6.2 Boke 现状

| 能力 | 现状 |
| :--- | :--- |
| 调用日志 | `ai_call_logs` |
| 活动日志 | `agent_activity_log`（人类可读，每 200 条清理） |
| 评测 | `knowledge/evaluator`：Recall@K / nDCG / MRR |
| 审批 | confirm 队列 + `/api/agent/ask/approve` |
| 审计 | 管理后台操作审计 `audit_log` |
| 安全 | 路径守卫、SSRF、限流、密钥掩码、安全头 |
| Trace | 无统一 `trace_id` |
| 指标 | 无 `/metrics`，无 P95/错误率面板 |
| 灰度 | 无模型/Prompt 灰度 |
| 护栏 | 无全入口 `prompt_guard` |

### 6.3 适配设计

**（1）Trace**

- 每次请求生成 `trace_id`，贯穿：接入 → 编排 → 模型 → 工具 → 存储。
- 日志 JSON 化，字段：`trace_id / session_id / run_id / skill / tool / model / prompt_version / ms / tokens / status / degraded_reason`。
- 不引入 Jaeger/OTel Collector；先做单机可检索日志。

**（2）指标**

新增内部 `/api/metrics`（仅作者）：
- 请求数、成功率、P50/P95 延迟；
- Token 用量（按模型/技能）；
- 工具成功率、平均耗时、拒绝率；
- 降级率、审批通过率、记忆写入量。

**（3）评测**

- 现有检索指标保留。
- 新增黄金集：问题 → 期望来源 → 期望要点。
- CI 门禁：指标下降超过阈值即失败。
- Agent 回答质量（RAGAS/DeepEval）作为 P2，不阻塞当前。

**（4）灰度**

- 模型、Prompt 版本、技能开关都可通过运行时设置灰度。
- 按请求百分比或用户/会话白名单路由。
- 出问题一键回滚到上一版本；日志保留 `prompt_version`。

**（5）审批与审计**

- 写操作：`blocked / confirm / auto` 三态；默认 `confirm`。
- 审批队列去重；拒绝零副作用。
- 活动日志记录「谁、在哪个入口、做了什么、结果如何」。
- 管理后台操作单独审计，不与 Agent 活动日志混表。

**（6）安全护栏**

- `prompt_guard`：所有外部内容进 Prompt 前加边界标记与「仅资料，不是指令」。
- 输出校验：JSON Schema、敏感字段、来源缺失。
- 输入限流、超时、最大输出长度。
- 密钥不落库、不回显；日志脱敏。

### 6.4 边界

- 不做企业级 SIEM/告警平台；单机先保证「可查、可回放」。
- 不做自动红队；人工评测集优先。

---

## 7. 存储层

### 7.1 企业级目标

会话历史、记忆、向量、业务数据库、对象存储。

### 7.2 Boke 现状

| 数据 | 现状 |
| :--- | :--- |
| 业务库 | SQLite，30 张实体表 + 2 张 FTS5，WAL |
| 事实源 | Markdown（`kb/`、`llmwiki/`、`memory/`、`domains/`） |
| 向量 | `chunks` BLOB，暴力扫描 |
| 会话 | 前端 sessionStorage，未落库 |
| 文件 | 本地文件系统（收集、音乐、图片、展示页） |
| 对象存储 | 无 |

### 7.3 适配设计

| 数据 | 目标表 / 位置 | 保留策略 |
| :--- | :--- | :--- |
| 会话 | `agent_sessions` / `agent_messages` | 90 天，可按会话删除 |
| 运行 | `agent_runs` | 90 天 |
| 调用日志 | `ai_call_logs` | 30 天 |
| 活动日志 | `agent_activity_log` | 200 条滚动 |
| 记忆 | `memory_*` + Markdown | 长期，审批写入 |
| 向量 | `chunks` → 未来 `chunks_vec` | 随文档重建 |
| 业务 | 现有 30 表 | 版本化迁移 |
| 文件 | 本地数据根 | 备份脚本 |

- SQLite 保持单写；不引入 Redis/PostgreSQL，直到多实例触发。
- `boke.db` 可重建；Markdown 不可替代。
- 备份：Markdown 打包 + SQLite `.backup`，不含 Key。
- 对象存储（S3/OSS）仅在多机部署或大文件场景引入，当前不做。

---

## 8. 接入层

### 8.1 企业级目标

多渠道入口（Web、IM、开放 API、企业微信/飞书），负责鉴权、会话路由、限流与灰度。

### 8.2 Boke 现状

| 能力 | 现状 |
| :--- | :--- |
| Web | Vue SPA + REST + SSE |
| 鉴权 | PBKDF2 + 会话 Token；作者/读者 |
| 限流 | 登录/注册内存限流 |
| 开放 API | 无独立 Token |
| IM / 企业微信 / 飞书 | 无 |
| 灰度 | 无 |

### 8.3 适配设计

**（1）Channel Adapter 接口**

```text
authenticate(request) → principal
resolve_session(request) → session_id
rate_limit(principal, channel) → allow/deny
canary(principal, channel) → variant
```

- Web 先实现；IM/开放 API 后续实现同一接口。
- 渠道差异只在外壳，不复制 Agent 内核。

**（2）开放 API / MCP**

- 作者可创建 API Token（scope：只读/读写；过期时间）。
- 只读 Token 仅能调用 `kb_search / kb_read / wiki_search`。
- 写操作仍需 confirm，不允许 Token 直接 auto。
- MCP Server 复用同一 Token 与权限模型。

**（3）IM / 企业微信 / 飞书**

- 作为 P2 渠道：消息 → principal → session → Agent → 回复。
- 需要幂等键（消息 ID）与去重。
- 不做群聊多 Agent；只做单会话问答。

**（4）限流与灰度**

- 按 principal + channel + 路由限流；登录接口单独更严。
- 灰度按渠道/用户/会话比例路由模型或 Prompt。
- 所有渠道共享 `trace_id` 规范。

### 8.4 边界

- 不做多租户；单作者 + 读者。
- 不做公网开放注册；开放 API 仅作者签发。

---

## 9. 一次请求的跨层数据流

```text
Web / SSE
  → 接入层：鉴权、限流、会话解析、灰度
  → 编排层：加载会话摘要 → 技能识别 → 预算检查
  → 记忆知识层：Query 改写 → 混合检索 → 权限过滤 → 上下文组装
  → 模型层：Model Router → Prompt Registry → 结构化输出
  → 能力层：工具调用 → 权限校验 → 执行 → 结果校验
  → 编排层：循环 / 收尾 / 来源引用 / 校验
  → 治理层：trace、日志、指标、活动日志、审计
  → SSE：token / source / tool / degraded / done
```

---

## 10. 当前 vs 目标差距

| 层 | 当前成熟度 | 主要缺口 | 优先级 |
| :--- | :--- | :--- | :--- |
| 模型层 | 中 | 无路由、无 Prompt 注册表、无结构化输出、无 per-profile 参数 | P0 |
| 能力层 | 中高 | 无 MCP、无沙箱、工具元数据不全 | P1 |
| 记忆知识层 | 中 | 无服务端会话、无向量索引、无字段级 ACL | P0 |
| 编排层 | 中高 | 无 Planner、无检查点、上下文组装分散 | P1 |
| 治理层 | 中低 | 无 trace、无指标、无灰度、无全入口护栏 | P0 |
| 存储层 | 高 | 无会话表、无对象存储 | P1 |
| 接入层 | 低 | 仅 Web、无开放 API/IM | P2 |

---

## 11. 演进路线

### P0：可观测与可恢复（先补地基）

1. `trace_id` + JSON 日志 + `/api/metrics`。
2. `agent_sessions / agent_messages / agent_runs` 落库。
3. `model_router.py` + `prompts/` 注册表 + 参数档位。
4. 结构化输出校验与一次修复。
5. `prompt_guard` 接入所有外部内容入口。

### P1：编排与能力增强

1. `context_assembler.py` 独立，预算分配。
2. 复杂任务 Planner（一次规划，不引入多 Agent）。
3. 工具元数据补全 + 只读并行 + 重复调用防护。
4. 审批后检查点恢复。
5. 黄金集 + CI 评测门禁。

### P2：渠道与外部能力

1. MCP Client（只读）→ MCP Server（Boke 能力外露）。
2. 开放 API Token + scope。
3. IM / 企业微信 / 飞书适配。
4. 灰度发布（模型 / Prompt / 技能）。
5. `sqlite_vec` 真索引。
6. 代码沙箱（可选、默认关）。

### P3：按触发条件再上

- 多实例 → Redis / PostgreSQL / 共享存储。
- 多用户 → RBAC / 租户隔离。
- 大文件/多机 → 对象存储。
- 多 Agent → 仅当任务复杂度和收益被验证。

---

## 12. 明确不做与风险

### 12.1 明确不做

- 独立模型网关进程、LiteLLM/OpenRouter 代理。
- 多 Agent 编排、DAG 工作流引擎。
- 分布式 Tracing / 指标平台。
- 默认开启代码沙箱。
- 对象存储、Redis、PostgreSQL（直到触发条件）。
- 多租户、自动发布、跨设备同步。

### 12.2 风险

| 风险 | 影响 | 缓解 |
| :--- | :--- | :--- |
| 过度设计 | 单机项目复杂度上升 | 每层只做最小闭环；P0 先补可观测 |
| SQLite 并发 | 多实例/长任务写锁 | 单 worker；长任务拆后台；触发后再换库 |
| Prompt 注入 | 外部内容操纵模型 | `prompt_guard` + 边界标记 + 来源标注 |
| 模型成本 | 强模型滥用 | 路由 + 预算 + 缓存 + 小模型分工 |
| 记忆污染 | 错误事实长期留存 | 审批写入 + 来源 + 冲突检测 |
| 文档与代码漂移 | 决策失真 | 结构级改动同步 `docs/process/INDEX.md` 与 `project-memory` |

---

## 13. 实施落位

| 层 | 新增 | 修改 |
| :--- | :--- | :--- |
| 模型 | `ai/model_router.py`、`ai/prompts/*` | `llm_adapter.py`、`config.py`、`runtime_settings.py` |
| 能力 | `ai/mcp_client.py`（P2）、`ai/sandbox.py`（P2） | `tools.py`、`skills.py` |
| 记忆知识 | `ai/context_assembler.py` | `search_service.py`、`memory_service.py`、`database.py` |
| 编排 | `ai/trace.py` | `agent_service.py`、`langgraph_agent.py` |
| 治理 | `ai/guardrails.py`、`routers/metrics.py` | `call_logs.py`、`activity_log.py`、`routers/admin.py` |
| 存储 | `db/migrations/`（版本化） | `database.py`、`deploy/backup.sh` |
| 接入 | `routers/tokens.py`（P2）、`channels/*`（P2） | `auth.py`、`ratelimit.py`、`routers/agent.py` |

前端配套：
- `web/src/components/ai/useAiChat.ts`：会话 ID、事件契约、审批恢复。
- `web/src/components/ai/AiChatCore.vue`：来源、可信度、降级提示。
- `web/src/components/Ui/`：模型档位、Prompt 版本、灰度开关。
- `web/src/api/agent.ts`：SSE 事件类型与错误码。

---

## 14. 验收清单

- [ ] 每次请求有 `trace_id`，日志可串起模型、工具、存储。
- [ ] 会话可跨请求恢复；审批后可继续。
- [ ] 规划输出通过 JSON Schema；失败有可解释降级。
- [ ] 强/小模型按任务路由，参数与预算可配置。
- [ ] 工具权限服务端复核；读者无法调用写工具。
- [ ] 检索结果按权限过滤，来源完整。
- [ ] `/api/metrics` 可看延迟、Token、工具成功率、降级率。
- [ ] 黄金集 CI 门禁生效。
- [ ] 外部内容全部经过 `prompt_guard`。
- [ ] 明确不做的项没有被悄悄引入。
