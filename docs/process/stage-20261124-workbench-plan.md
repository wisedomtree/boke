# 工作台与 Agent 运维开发计划 v2.0

日期：2026-11-24 | 状态：v2.3（M0–M8 全部实施；M6 于 2026-11-27 完成、M8 于 2026-11-30 完成）
设计基线：[workbench-platform_v0.1.md](../design/4-frontend/workbench-platform_v0.1.md) v0.3、[ai-agent-design_v1.0.md](../design/5-backend/ai-agent-design_v1.0.md) §12（v1.3 运维层）
需求基线：[requirements-boke-v2.0.md](../../requirements-boke-v2.0.md) §A6.5–A6.10、§A13
验收基线：[acceptance-checklist_v1.0.md](./acceptance-checklist_v1.0.md) v1.1 E 组
前置：ADR-69 / 70 / 72 / 73 / 74 / 75 / 76 / 77 / 78

## 1. 目标与边界

本轮把工作台推进为可用平台，同时把 Agent 从「一条问答链路」补成「可治理、可解释、可追溯」的运维模型：

- **记录**：一张便签编辑面，写正文即落成知识库私有文档（「未发布」），复用 `/api/kb/docs`。
- **对话**：知识库右栏与工作台面板共用同一内核、同一会话；检索是「查库」开关，不设独立面板。
- **Agent 运维**：权限管理、异常处理、可信度、记忆、上下文压缩五项治理能力；设置里全部可见。
- **活动日志**：人类可读的「按时间做了什么」，一次运行一条，不记工具级流水。
- **管理任务**：收集文档归纳、入库盘点、词条整理建议；产物固定私有，不自动发布。

不做：多用户工作台、RBAC、运行时插件/面板加载、跨设备布局同步、自动发布、自动删除、定时任务（本期只做手动触发）。

## 2. 当前状态（以代码为准）

| 模块 | 状态 | 说明 |
| :--- | :--- | :--- |
| 工作台布局 / 槽位 / 动画 | ✅ 已落地 | 归一化铺满、预置固定最右、应用槽换位、四类切换动画 |
| 记录便签 | ✅ 已落地 | `DraftPanel.vue` 便签自动保存 + 重开 + 本地兜底 |
| 对话共享内核 | ✅ 已落地 | `components/ai/useAiChat` + `AiChatCore`；KB 右栏与工作台两处挂载 |
| Agent 基础能力 | ✅ 已落地 | 4 skill / 8 tool / LangGraph / SSE / 来源 / 写回门控 / 离线 demo |
| 权限矩阵 / 写策略 | ✅ 已落地 | 技能子集 + 逐工具开关 + `blocked/confirm/auto` + 服务端复核 |
| 异常与预算 | ✅ 已落地 | 异常分类 → 重试/降级/中止；`degraded_reason`；步数/token 上限 |
| 可信度 | ✅ 已落地 | `SourceRef.trust` 四级 + 回答三档；外部内容不可写 |
| 记忆 | ✅ 已接入 | `prompt_block()` 受运维开关与长度上限控制 |
| 上下文压缩 | ✅ 已落地 | 会话层 `compact()`：保留最近轮数，旧轮折叠为提示；服务端按 `keep_turns` 注入原文窗口（不摘要、不改历史） |
| 活动日志 | ✅ 已落地 | `agent_activity_log` + 滚动清理 + 异常摘要 |
| 管理任务 | ✅ 已落地 | `collect_digest` / `kb_inventory` / `wiki_curate` + `/api/ai/jobs/{id}/run` |
| 设置「Agent 运维」 | ✅ 已落地 | `AiZone=ops` + 六区块 `AgentOpsZone.vue` |

## 3. 架构与依赖

```
WorkbenchShell ─── 记录便签（M1）
      │
      └─ ChatPanel ─┐
                    ├─ components/ai/useAiChat.ts + AiChatCore.vue（M4）
知识库 AiPanel ─────┘        │
                             ├─ /api/ai/capabilities（能力清单）
                             ├─ /api/ai/ops（治理配置）
                             └─ /api/ai/activity（活动日志）
                                        │
后端 agent_service / langgraph_agent ────┴─ 权限矩阵 · 异常分类 · 可信度 · 记忆 · 预算（M2）
                                        └─ 活动日志落库（M2）
设置 SettingsPanel → aiZone=ops（M3）
```

- **依赖顺序**：M0（完成）→ M1 / M2 可并行 → M3 → M4 → M5 → M6 验收。
- **单向依赖**：前端只读能力清单与治理配置；治理判定一律在后端复核，前端开关仅表达意图。
- **不新增编排器**：运维能力挂在现有 LangGraph 运行环上（请求上下文 + 工具门控 + 结果后处理）。

## 4. 里程碑

### M0 布局收口（已完成，原 W1）

| 任务 | 验收 | 状态 |
| :--- | :--- | :--- |
| 单/多槽归一化铺满 | `flexGrow = pane.flex / Σflex`，任意旧布局不留白 | ✅ |
| 预置 / 应用分层 | 面板库只列应用；预置固定最右、顶栏切换 | ✅ |
| 四类切换动画 | 展示 ↔ 工作台 ↔ 知识库，左区滑动 + 右区矩形补间，无重叠 | ✅ |
| 回归 | vue-tsc 0 错 / vitest 全绿 / build 成功 / 浏览器复验 | ✅ |

### M1 记录便签（已完成，原 W2）

**定位**：面板就是一张便签，不是「输入框 + 最近列表」。写下的内容落成知识库私有文档，出现在「未发布」。

| 任务 | 说明 |
| :--- | :--- |
| 首次落库 | 正文非空且未落库时 `POST /api/kb/docs`；标题取首个非空行（截 300），否则「未命名记录」 |
| 自动保存 | 停止输入 800ms 调 `PUT /api/kb/docs/{id}`；`update_doc` 全量覆盖且 `title` 必填，面板持有完整快照原样回传 |
| 重开恢复 | 面板参数 `{docId?}` 随布局持久化；有 id 继续写，无 id 新便签 |
| 新建 / flush | 新建前先 flush；关闭、切面板、路由离开前 flush |
| 本地兜底 | `boke.workbench.note.v1` 暂存 `{docId,title,body,ts}`；比服务端新时提示恢复 |
| 边界 | 空正文不创建；面板不提供发布/删除/标签/分组/搜索 |

**涉及文件**：`workbench/panels/DraftPanel.vue`、`workbench/types.ts`、`web/src/api/kb.ts`、`workbench/workspace.spec.ts`。

**验收**：写正文 1s 内出现在「未发布」；关闭重开一致；刷新/断线不丢；连续输入只产生一篇；越权 403；无发布入口；`vue-tsc` + `vitest` + `build` 通过。

### M2 Agent 运维内核（后端，已完成）

**目标**：把五项治理能力与活动日志做成可配置、可校验的后端能力，不依赖前端。

| 任务 | 说明 |
| :--- | :--- |
| 活动日志表与服务 | 新表 `agent_activity_log`；`record / list / clear / prune`；与 `ai_call_logs` 用 `run_id` 关联 |
| 日志合成 | 编排层按「意图 + 工具序列 + 结果计数」模板生成一句话，默认不调用 LLM |
| 权限矩阵 | `GET /api/ai/capabilities` 扩展：工具 `write/confirm/enabled`、技能默认值；`GET/PUT /api/ai/ops` |
| 工具收窄 | 运行时按设置禁用工具；只能在技能声明子集内收窄，服务端复核 |
| 写策略 | `blocked/confirm/auto`；`confirm` 时 `tool_call` 标 `need_approval`；拒绝即中止该步 |
| 异常分类 | 五类错误 → 重试 / 降级 / 中止；`done.data.degraded_reason`；调用日志 `status=degraded` |
| 运行预算 | `max_steps`（默认 6）/ `max_tokens`（默认 8k）；超限停止并保留当前结论 |
| 可信度字段 | `SourceRef.trust ∈ library/external/inference/none`；无来源强制声明；三档由后端计算下发 |
| 记忆接入 | 运维开关控制是否注入 `prompt_block`；记录/召回上限可配；外部内容禁止写入 |
| 上下文压缩配置 | 落 `agent_context_*` 键（压缩执行在前端会话层；服务端只按 `keep_turns` 注入原文窗口） |

**涉及文件**：`server/app/db/database.py`（建表）、`server/app/ai/activity_log.py`（新）、`server/app/ai/{agent_service,langgraph_agent,skills,tools}.py`、`server/app/routers/ai.py`、`server/app/routers/agent.py`、`server/app/runtime_settings.py`、`server/app/models/schemas.py`。

**验收**：工具开关关掉后 Agent 不调用（改前端无效）；`confirm` 拒绝无副作用；模型超时可读到降级原因；超预算可解释停止；`agent_activity_log` 一次运行一条；新增 pytest 用例覆盖权限、降级、日志、预算。

### M3 设置「Agent 运维」页签（前端，已完成）

**目标**：把治理能力放到用户能看到、能改的地方，并明确「后端才是事实源」。

| 任务 | 说明 |
| :--- | :--- |
| 页签 | `AiZone` 增加 `ops`；`AI_TABS` 顺序：Boke Agent / **Agent 运维** / DeepSeek 官网 / Harness |
| 能力与权限 | 技能清单、工具矩阵（只可收窄）、写策略、写回总闸 |
| 记忆 | 条目数、待审批、注入开关与上限；提供跳转知识库记忆管理 |
| 上下文 | 压缩开关、轮数阈值、保留轮数、token 阈值 |
| 可信度 | 四级来源与无来源行为，**只读** |
| 异常 | 重试次数、降级链、最近异常摘要（读活动日志 `error`） |
| 活动日志 | 时间线（按天分组）、类型/状态筛选、清空、保留期 |
| 归属 | 治理开关一律走 `/api/ai/ops`（后端 `settings.json`）；本地只存展示偏好 |

**涉及文件**：`web/src/stores/ui.ts`（`AiZone`）、`web/src/components/Ui/settingsTabs.ts`、`SettingsPanel.vue`、新增 `web/src/components/Ui/AgentOpsZone.vue`、`web/src/api/ai.ts`。

**验收**：六区块全部可读；可配项保存后重进不丢；可信度不可关闭；关工具后对话侧立即不出现该能力；`vue-tsc` + `vitest` + `build` 通过。

### M4 对话共享内核 + 两处挂载（已完成，原 W3）

| 任务 | 说明 |
| :--- | :--- |
| 抽 `useAiChat` | 会话状态、三引擎、能力开关、消息/来源/附件、归档、发送/停止/重试；行为与现状一致 |
| 抽展示件 | `AiChatCore.vue` + `AiServicePicker.vue` + `AiCapabilityBar.vue`；不含容器与落点 |
| 知识库回归 | `AiPanel` = 内核 + 右栏外壳，保留 wiki 管理员视图与 Electron 内嵌 |
| 工作台挂载 | `ChatPanel` = 内核 + 槽位外壳；接收其他面板附件；单例 |
| 能力开关 | 查库/联网/工具/工作流；按引擎裁剪；默认值来自 `capabilities` |
| 可信度展示 | 来源按 `trust` 分级渲染；外部标 URL + 抓取时间；推断显式；无来源明说 |
| 上下文压缩 | 会话内实现：超阈值保留最近 `keep_turns` 轮；旧轮折叠为「已压缩 N 轮」提示；服务端只读最近 `keep_turns` 轮原文注入，不做摘要 |
| 保存为记录 | 问答（问题 + 回答 + 来源）一键写成便签（复用 M1 落库） |

**涉及文件**：新增 `web/src/components/ai/{useAiChat.ts,AiChatCore.vue,AiServicePicker.vue,AiCapabilityBar.vue}`；改造 `components/kb/AiPanel.vue`、`workbench/panels/ChatPanel.vue`；`web/src/api/agent.ts`、`web/src/api/ai.ts`。

**验收**：两处同引擎/同开关/同来源渲染；KB 零回归；关「查库」「联网」后服务端也拒绝；刷新后会话按既有口径保留；压缩提示可见；`vue-tsc` + `vitest` + `build` 通过。

### M5 管理任务（已完成）

| 任务 | 说明 |
| :--- | :--- |
| 任务模型 | `job` 定义：输入范围、步骤模板、产物类型、预算；实际入口 `POST /api/ai/jobs/{job_id}/run` |
| `collect_digest` | 收集目录/时间窗 → 分批摘要 → 主题归并 → 汇总；产物为私有记录草稿或建议清单 |
| `kb_inventory` | 盘点未入库/未编译 → 分组 → 建议清单（只读） |
| `wiki_curate` | LLMwiki 重复/近义 → 合并建议（只读） |
| 入口 | 工作台对话「管理任务」下拉；设置里启用任务、默认范围与输出位置 |
| 约束 | 产物写入需确认；失败保留部分结果；落 `maintenance` 活动日志；不自动发布/删除 |

**验收**：`collect_digest` 产出私有草稿且不自动发布；任务失败有部分结果与可读原因；活动日志可查；预算生效。

### M6 趋势 / 网页 / 简报（已完成 2026-11-27）

| 任务 | 交付 | 状态 |
| :--- | :--- | :--- |
| 趋势面板 | `TrendingPanel.vue`：语言筛选 + 今日/本周/本月；列表 → 仓库详情（README 纯文本）；「问 AI」经面板总线带入对话 | ✅ |
| 网页面板 | `WebPanel.vue`：URL 抓取正文（纯文本只读展示，不渲染 HTML）、提问带入对话；支持 `params.url` 自动打开 | ✅ |
| 简报面板 | `BriefingPanel.vue` + `/api/workbench/briefings*`：按日期浏览后端缓存产物，查看不触发抓取/AI；默认关闭 | ✅ |
| 注册与入口 | `PANEL_IDS` 增 `briefing`（应用类）；趋势/网页/简报均可在面板库打开，最多 2 实例仍只对网页生效 | ✅ |
| 验收 | 筛选不闪烁（加载态互斥）、详情返回不丢列表状态、外部页面不执行脚本（纯文本）、`vue-tsc` / `vitest` / `build` 通过 | ✅ |

### M7 验收与回归（已完成）

| 任务 | 说明 | 状态 |
| :--- | :--- | :--- |
| 全量测试 | `pytest` + `vitest` + `vue-tsc` + `build` | ✅ pytest 239 / vitest 84 / vue-tsc 0 / build 成功 |
| 浏览器走查 | 记录落库、两处对话一致、设置六区块、活动日志时间线、管理任务 | ✅ 实机通过：记录自动保存并落库（记录 ccda16e5）；设置六区块可见；收集归纳/入库盘点可执行并写入活动日志；工作台对话「管理任务」下拉可用；知识库侧栏发送「你好」返回离线回答（可信度 低、来源 0），修复了 SSE 裸请求漏带鉴权头的 401 回归 |
| 文档回写 | 设计稿 / 需求 / 验收清单 / 本计划 / `docs/process/INDEX.md` / 项目记忆 | ✅ 本计划与项目记忆已同步 |
| 验收判定 | 按验收清单 E 组逐项更新 ✅/⚠️/❌，并记录证据 | ✅ E 组已复判为 10✅ / 2⚠️ / 0❌（E-4 input 类、E-7 全站防注入） |

### M8 Agent 观测面板（已完成 2026-11-30）

| 任务 | 交付 | 状态 |
| :--- | :--- | :--- |
| 后端聚合 | `GET /api/agent/overview?days=`：能力清单（技能/工具/可信度）+ 装配状态 + 预算 + 近 N 天运行指标（状态分布/降级率/延迟均值与 P95/Token/来源数）+ 反馈统计 + 最常用工具 + 降级原因 | ✅ |
| 运行记录 | `GET /api/agent/runs`（状态/技能筛选、分页）与 `GET /api/agent/runs/{id}`（运行行 + 会话消息回放） | ✅ |
| 活动日志 | `GET /api/agent/activity`：复用 `activity_log.list_logs`，按 `kind/status/days` 分页 | ✅ |
| 人工反馈 | 新表 `agent_feedback` + `POST /api/agent/runs/{id}/feedback`（有用/无用 + 备注），作为调优数据支撑 | ✅ |
| 面板 | `AgentPanel.vue`：概览 / 运行 / 日志三页签；状态卡、技能工具清单、最常用工具、降级原因、运行详情与消息回放、反馈按钮；可见时 30s 刷新，隐藏暂停 | ✅ |
| 注册 | `PANEL_IDS` 增 `agent`（应用类，单实例）；面板库顺序：趋势 → 网页 → 简报 → Agent 观测 | ✅ |
| 架构视图 | `GET /api/agent/architecture` + `ai/architecture.py`：七层职责与逐项落地状态（done/partial/planned，数量与开关实时探测）、8 步处理流程、安全设计、兜底策略；前端第三页签「架构」。内容规格见 [agent-observability-panel_v1.0.md](../design/4-frontend/agent-observability-panel_v1.0.md) | ✅ |
| P1 层详情 | 概览补 `trend`（14 日柱）、`skill_tools`、`prompts`、`memory`、`index`、`eval`、`storage`；架构页就地展示模型路由/Prompt 注册表/技能×工具矩阵/记忆·索引·评测健康/存储表 | ✅ |
| P2 采集与时间线 | 新表 `agent_run_steps`（模型轮次/工具/确认，带耗时与状态）；编排层埋点并落库；运行详情展示执行步骤时间线；新表 `guardrail_hits`（按天/来源/规则聚合）与 `access_counters`（仅 `/api/agent*`，按天/路径模板/状态码），概览展示护栏命中与接入计数 | ✅ |
| 验收 | `pytest` 新增 2 项；`vitest` 84 / `vue-tsc` / `build` 通过；未登录访问 401 | ✅ |

## 5. 接口契约

| 端点 | 方法 | 用途 | 关键约束 |
| :--- | :--- | :--- | :--- |
| `/api/kb/docs` | GET/POST/PUT | 记录便签新建 / 自动保存 / 重开 | 作者守卫；PUT 全量覆盖且 `title` 必填 |
| `/api/ai/capabilities` | GET | 技能 / 工具 / 工作流 + 默认开关 + `trust` + `writePolicy` | 只读下发；前端不硬编码 |
| `/api/ai/ops` | GET/PUT | 治理配置读写 | 作者守卫；写 `settings.json` |
| `/api/ai/activity` | GET/DELETE | 活动日志查询 / 清空 | 分页；`kind/status/since` 筛选；保留期滚动清理 |
| `/api/ai/jobs/{job_id}/run` | POST | 触发管理任务 | 作者守卫；预算与确认；产物固定私有 |
| `/api/agent/ask`、`/ask/stream` | POST | 对话 | 只增字段：`degraded_reason`、`SourceRef.trust` |
| `/api/ai/logs` | GET/DELETE | 技术明细 | 保留；与活动日志通过 `run_id` 关联 |
| `/api/agent/overview` | GET | 观测面板首屏聚合 | 作者守卫；只读；`days` 1–90 |
| `/api/agent/runs`、`/runs/{id}` | GET | 运行列表 / 详情（含消息回放） | 作者守卫；分页；`status/skill/days` 筛选 |
| `/api/agent/activity` | GET | 人类可读活动日志 | 作者守卫；复用 `activity_log.list_logs` |
| `/api/agent/runs/{id}/feedback` | POST | 有用/无用反馈 + 备注 | 作者守卫；运行不存在 404；同运行可多次提交，以最新为准 |

## 6. 数据模型

```sql
CREATE TABLE IF NOT EXISTS agent_activity_log (
  id TEXT PRIMARY KEY,
  ts TEXT NOT NULL,
  kind TEXT NOT NULL,        -- chat / maintenance / write / error / system
  title TEXT NOT NULL,       -- 一句话
  detail TEXT,               -- 最多两句
  status TEXT NOT NULL,      -- ok / degraded / failed
  run_id TEXT,
  refs TEXT,                 -- JSON：来源 / 文档 id
  duration_ms INTEGER
);
CREATE INDEX IF NOT EXISTS idx_agent_activity_ts ON agent_activity_log(ts DESC);

-- M8：运行结果的人工反馈（调优数据支撑）
CREATE TABLE IF NOT EXISTS agent_feedback (
  id TEXT PRIMARY KEY,
  run_id TEXT NOT NULL,
  useful INTEGER NOT NULL,
  note TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agent_feedback_run ON agent_feedback(run_id, created_at DESC);
```

运行时设置新增键：`agent_write_policy`、`agent_memory_enabled`、`agent_memory_profile_limit`、`agent_context_enabled`、`agent_context_max_turns`、`agent_context_keep_turns`、`agent_context_max_tokens`、`agent_max_steps`、`agent_max_tokens`、`agent_retry_attempts`、`agent_activity_retention_days`、`agent_management_jobs`。

## 7. 设置项归属

| 类别 | 存放 | 示例 |
| :--- | :--- | :--- |
| 治理开关 | 后端 `settings.json`（`runtime_settings`） | 写策略、工具开关、记忆注入、压缩阈值、重试、日志保留期 |
| 能力清单 | 后端声明，前端只读 | skill / tool / workflow / trust |
| 展示偏好 | 前端 `localStorage` | 布局、面板宽度、会话、折叠状态 |
| 会话内容 | 前端 `sessionStorage`（本期） | 消息、摘要、当前引擎 |

**铁律**：前端本地存储不承载任何治理开关；服务端必须按自身配置再校验一次。

## 8. 测试计划

| 层级 | 内容 |
| :--- | :--- |
| 后端单测 / 接口 | 建表与日志读写、工具收窄、写策略拒绝、降级原因、预算停止、可信度字段、`/api/ai/ops` 往返 |
| 前端单测 | 布局与迁移（既有）、便签落库状态机、压缩触发与保留轮数、能力开关按引擎裁剪 |
| 类型 / 构建 | `vue-tsc --noEmit`、`npm run build` |
| 浏览器 | 记录落库 → 「未发布」；两处对话同源；设置六区块；活动日志时间线；管理任务产物 |
| 回归 | 每个里程碑结束跑全量 `pytest` + `vitest` + `build` |

## 9. 风险与取舍

| 风险 | 影响 | 应对 |
| :--- | :--- | :--- |
| 运维项过多导致设置臃肿 | 用户找不到重点 | 六区块固定顺序；可信度只读；默认值合理，高级项折叠 |
| 活动日志变成流水账 | 违背「不记细微」 | 一次运行一条；模板合成；不记录工具级事件 |
| 前端开关被误当权限 | 越权写库 | 服务端复核；写策略默认 `confirm`；拒绝即中止 |
| 静默降级继续存在 | 用户误判可信度 | `degraded_reason` 强制回传；活动日志标 `degraded` |
| 压缩丢失关键上下文 | 回答质量下降 | 保留最近 4 轮；摘要含意图/事实/未决问题/来源 id；状态可见 |
| 管理任务误写库 | 污染知识库 | 产物固定私有草稿；写入需确认；不自动发布/删除 |
| 两处对话再次分叉 | 维护成本翻倍 | 先抽 `useAiChat` 内核再挂载；禁止两处各写请求逻辑 |

## 10. 验收命令

```bash
cd web && npx vue-tsc --noEmit
cd web && npx vitest run
cd web && npm run build
cd server && ./.venv/Scripts/python.exe -m pytest tests -q
```

## 11. 待确认

已确认（2026-11-24）：

1. 便签标题取正文首个非空行；无正文不创建。
2. 知识库右栏与工作台面板共享同一条会话。

建议方案（2026-11-24 已全部采纳）：

3. **活动日志存储**：新建 `agent_activity_log`，与 `ai_call_logs` 分层。
4. **上下文压缩位置**：仍在前端会话层；会话已落库后，服务端只注入最近 `keep_turns` 轮原文作为上下文，不做摘要压缩（ADR-79/ADR-96）。
5. **管理任务产物**：默认生成私有记录草稿，仅生成建议清单时需用户选择。
6. **默认能力开关**：首次进入「查库 + 工具」开、联网关、工作流关。
