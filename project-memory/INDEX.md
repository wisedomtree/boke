﻿﻿﻿﻿﻿﻿﻿# 项目记忆索引

> 依据 `AGENTS.md`「项目记忆协议 v1.1」。常规任务只读本摘要；结构级任务按需读对应文档章节。
> 记忆库位置：`project-memory/`（区别于 `docs/process/` 过程文档、`docs/design/` 设计文档）。
> 体量约束：四份合计 ≤ 150KB（行数仅作参考），本文件 ≤ 150 行；每满 10 轮做一次全局梳理（§7）。

## 文档摘要

| 文档 | 类型 | 摘要 | 何时细读 | 状态 |
| :--- | :--- | :--- | :--- | :--- |
| 01-功能设计.md | 功能 | 本地优先个人知识博客：前台公开博客（Hero 初始页 / 博客首页 / 三栏 widget）+ 后台知识库（记录 / 收集 / LLM Wiki / 设置）。MD 为事实源、SQLite(`boke.db`) 为可重建派生索引；混合检索 + RAG + LangGraph Agent。含六大子系统（可替换 RAG 管线 / widget 组件系统 / Agent 三层 / 评测闭环 / 博客个性化 / 互动与统计）、动态域（ADR-34/35，P0–P5 已落地）、音乐视觉特效（ADR-36–43 已落地）、收集双产物（ADR-60）、评测基线 + 记忆 v1（ADR-61）、知识库 UI 规格（ADR-51–59）、侧栏详情态（ADR-62–66）、工作台与目录级导出（ADR-69/70）、Agent 运维层（ADR-78/79，M1–M5 已实施） | 改功能行为、改交互规格、确认「这个功能到底怎么定义的」 | 现行 |
| 02-代码结构.md | 结构 | 前端 `web/`：api / blog / components（ai·对话内核 / composables·fx / widgets / kb / Ui）/ kb / router / stores / styles / theme / utils / views；后端 `server/`：ai（含 `activity_log` / `maintenance`）/ cli / db / knowledge / models / routers；`deploy/` 生产部署。关键入口：`theme/appearance.ts`（外观令牌唯一计算）、`composables/useMidMorph.ts`、`components/ai/useAiChat.ts`（对话共享内核）、`routers/admin.py` + `db/table_registry.py`（数据后台）、`knowledge/workbench_service.py`、`memory_service.py`、`office_preview.py`、`fs_folders.py`、`evaluator/` | 定位模块、判断新文件归属、改动跨层链路 | 现行 |
| 03-决策记录.md | 决策 | 97 条 ADR 摘要表（编号 / 主题 / 一句话结论 / 轮次 / 状态）+ 现行硬约束 39 条。新增决策加在表格顶部；推翻旧决策只改「状态」列、不删旧行；正文背景与验收数据见 `docs/process/work-log.md`，代码注释为最终事实源 | 动手前查「这件事以前定过吗」、判断是否与历史决策冲突 | 现行 |

## 最近 3 轮

| 轮次 | ADR | 结论 |
| :--- | :--- | :--- |
| 第100轮 | ADR-97 | **只读 MCP Client**：`ai/mcp_client.py` 接入 stdio 外部工具，默认仅 `readOnlyHint`、仅 `general_qa` + tools 开启时授予；60s 发现缓存、1–60s 超时、失败降级、`mcp` external 来源；`/api/ai/ops` 增 `mcp` 配置与校验，设置中心可启停/粘贴 JSON；架构视图随开关 planned/partial |
| 第99轮 | ADR-95/96 | **查询改写 + 服务端会话历史注入**：`knowledge/query_rewrite.py` 消费 `query_rewrite` 开关（开关+LLM 才改写、失败回退原 query、600s LRU、`rewritten_query` 回显，评测/bench 固定关闭）；`_begin_run` 在写入当前问题前读取最近 `keep_turns` 轮原文，`ContextAssembler` 按 `agent_context_max_tokens` 裁剪注入；摘要压缩仍留前端（ADR-79） |
| 第98轮 | ADR-94 | **观测面板 P1/P2 落地**：概览增趋势/技能矩阵/Prompt/记忆·索引·评测/存储；架构页逐层下钻；`agent_run_steps` 步骤时间线；护栏命中与接入计数采集；pytest 283 / vitest 84 / vue-tsc / build 全绿 |
| 第97轮 | ADR-93 | **Agent 观测面板分层设计定稿**：新增 `agent-observability-panel_v1.0.md`，逐层定义内容/呈现/数据来源/空态；P1 仅用已有数据做增强，P2 再补 `agent_run_steps`、护栏命中与入口计数；隐私边界（无 Key、相对路径、查询截断） |
| 第96轮 | ADR-91/92 | **工作台 Agent 观测面板 + 架构视图**：后端 `/api/agent/overview|architecture|runs|runs/{id}|activity` + `agent_feedback`；前端 `AgentPanel.vue` 四页签（概览/架构/运行/日志），架构页展示七层职责与落地状态、8 步流程、安全与兜底；pytest 283 / vitest 84 / vue-tsc / build 全绿 |
| 第95轮 | ADR-90 | **验收差距收口**：Key 掩码（空 key 保持原值）；记录回收站（`kb_trash` + `doc_trash` + 恢复/彻底删除）；统一错误码 `{detail:{code,message}}`；启发式 rerank（默认开）；检索边界文档；`ops-summary` 量化汇总；`scripts/demo.ps1`（并修复 `seed` 两处漂移）；Dockerfile/compose（本机未实测）；`bench` 基线 search 8.6/9.2ms。pytest 281 / vitest 84 / vue-tsc / build 全绿 |
| 第94轮 | ADR-89 | **Agent 架构 P1 最小闭环**：`ai/context_assembler.py`（记忆块截断 + 元信息随 `plan_start.context` 下发）；`tools._memo` 只读工具单飞 + 同参复用；`evaluator/gate.py` + `eval-gate` 评测门禁（无基线 skipped）。Planner 与检查点经用户确认暂缓。pytest 274 / vitest 84 / vue-tsc / build 全绿 |
| 第93轮 | ADR-88 | **入口输入边界 + 文档收口**：`AgentRequest.query` 限 1–4000 字、空/超长入口 422；`classify_error` 增 `input` 类；需求升 V2.2（防注入/运维层/P1 4·5·7/M6 标完成，向量阶段 B 条件触发）；设计文档 `prompt_guard` 统一为 `app/guardrails.py`，基线统一 269。pytest 269 全绿 |
| 第92轮 | ADR-87 | **P2-5/6/7 + M6 面板落地**：LLM 客户端缓存与并发闸、上传路由走线程池、向量缓存阶段 A；例行简报（默认关闭、原子写、单飞）+ `BriefingPanel`；`TrendingPanel`/`WebPanel` 替换占位。pytest 268 / vitest 84 / vue-tsc / build 全绿 |
| 第91轮 | ADR-86 | **P2-1/2/3 落地**：`bench` 基线命令 + 慢请求日志（不记 query string）；`list_docs_page` 过滤/分页下推 SQL（tag `json_each`、q FTS5、空表回退扫盘），blog 列表与 `public_meta`（60s TTL 同源失效）改用；检索用 FTS `snippet()` + `documents` 批量元数据、`fetch_chunks` 批量取块、查询向量 600s LRU；中文零命中回退子串保证不回归。pytest 257 |
| 第90轮 | ADR-85 | **Agent P0 地基落地**：会话三表 + `session_store` + `/api/agent/sessions`；`trace_id/run_id/session_id` 贯穿 SSE 与响应；`model_router`（默认行为不变）、`prompts` 注册表、`structured` 结构化输出；护栏落在 `app/guardrails.py`（清洗/包裹/打标）覆盖工具、记忆、外部资料。pytest 247 / vitest 84 / vue-tsc / build 全绿 |
| 第89轮 | ADR-84 | **Agent 系统架构 v2.0**：在七层基础上补齐感知/决策/执行/记忆/学习全生命周期、模块职责、HTTP/SSE/工具/技能/错误码契约、异常与降级矩阵、性能/扩展/测试/部署；v1.0 草稿归档。P0 先补 trace/会话/路由/Prompt/结构化/prompt_guard（已由 ADR-85 落地） |
| 第87轮 | ADR-82 | **文档状态与代码对齐**：确认未开发清单（P2 主体、sqlite_vec、M6 趋势/网页、DSH、web_search、Electron、Knowledge Evolution P2–P4、服务端多轮会话/技能选择/附件）；把已实现的 AI Agent V1.3、confirm HITL、音乐账号、批次 B、Milkdown 从「待实施」改为已完成；工作台趋势/网页按 UI 判未完成；验收清单重写为当前事实（239/84、README/.env、缓存分级） |

> 完整列表与状态见 `03-决策记录.md`。

## 关键入口速查

- 前端入口：[web/src/main.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/main.ts)、[web/index.html](file:///g:/.A-progect-File/traecode/project/boke0.1/web/index.html)
- 后端入口：[server/app/main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py)
- 全局配置：[server/app/config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py)（`BOKE_DATA_ROOT` 覆盖数据根）
- 需求基线：[requirements-boke-v2.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/requirements-boke-v2.0.md)（V2.4 现行：以实现为准 + §A6.5–A6.10 Agent 运维 + §A13 Agent 观测面板；V1.0 与 req-alignment 已归档）
- 检索边界：[retrieval-boundaries_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/retrieval-boundaries_v1.0.md)（全文 / RAG / 直调模型三条路径 + 降级链 + 阶段 B 触发条件）
- 前端依赖：[web/package.json](file:///g:/.A-progect-File/traecode/project/boke0.1/web/package.json)
- 架构权威：[system-architecture_v2.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/system-architecture_v2.0.md)（V2.0 现行：分层/职责边界/数据流/部署/技术栈实测 + 前端升级计划）
- 历史架构：旧版 v1.0 选型稿、2026-09 现状快照、项目快照已于 2026-11-27 删除（见 Git 历史）；结论以 `03-决策记录.md` 为准
- 跨系统理解框架：[project-comprehension-framework_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/project-comprehension-framework_v1.0.md)（知识库 / AI / 工作台 / 组件 / 个性化 + 设置横切；**§1.1 是目录结构地图，按职责找文件夹 / 新文件归属 / 生成物清单**；先读这份再定位模块）
- Agent 总架构：[agent-system-architecture_v2.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/5-backend/agent-system-architecture_v2.0.md)（V2.2：七层 + 感知/决策/执行/记忆/学习；P0 已实施；P1 最小闭环已实施——上下文组装 / 只读工具单飞 / 评测门禁，Planner 与检查点暂缓）
- 动效与间距规范：[motion-design.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/4-frontend/motion-design.md)（v2.0：两大曲线 + 四档时长 + 全量动画清单 + 三栏进入分工 + `.mid-face` / `.mid-body` 铁律 + 自查清单）
- 设置面板与导航：[SettingsNav.vue](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/components/Ui/SettingsNav.vue) → 子页签唯一来源 [settingsTabs.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/components/Ui/settingsTabs.ts) + 顶栏 [SettingsTopBar.vue](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/components/Ui/SettingsTopBar.vue)
- 数据后台：[admin.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/admin.py) + [table_registry.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/table_registry.py)（新增可管表只改注册表）+ [SettingsAdmin.vue](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/components/Ui/SettingsAdmin.vue)
- 部署与性能：[deployment-and-performance-roadmap_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/deployment-and-performance-roadmap_v1.0.md)、[stage-20261123-p0-launch-plan.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/process/stage-20261123-p0-launch-plan.md)（P0 施工口径）、[stage-20261123-p0-acceptance.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/process/stage-20261123-p0-acceptance.md)（P0 验收）、[stage-20261123-p1-plan.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/process/stage-20261123-p1-plan.md)（P1 计划与实施）、[stage-20261123-p2-plan.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/process/stage-20261123-p2-plan.md)（P2 计划 v1.2：P2-1～P2-7 已实施，P2-7 仅阶段 A）
- 知识库设计：[knowledge-base-design_v1.1.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/4-frontend/knowledge-base-design_v1.1.md)（定位 / 信息架构 / 三条流水线 / Agent 能力矩阵 / P0–P2 路线）
- 验收口径：[acceptance-checklist_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/process/acceptance-checklist_v1.0.md)（v1.8：A–E 五组，E 为 Agent 运维 12 项；当前基线 pytest 283 / vitest 84）

## 未纳入记忆（不编造）

- `BOKE_DATA_ROOT` 真实数据根与生产/沙箱切换细节 —— 见 `docs/process/work-log.md`
- 编辑器：Milkdown 已默认，Vditor 仅回退（见 `02-代码结构.md`）
- 展示页全景快照（2026-09-13）位于 `.boke-data-dev/showcase/html/bcf3d0ea.html`，已随代码演进过期，需刷新后再引用

## 梳理记录

| 轮次 | 日期 | 处理项 | 遗留项 |
| :--- | :--- | :--- | :--- |
| 第73轮 | 2026-11-23 | 协议升 v1.1（体量上限 / 只记当前状态 / 每 10 轮梳理 / 不确定必问）；记忆总体 212KB → 130KB；INDEX 31.5KB → 6.3KB；02 代码结构 65.9KB → 9.2KB（改为当前状态目录映射）；删 11 份过期文档并修 3 处引用 | 01 功能设计的 §5.8 音乐特效（19KB）与 §5.10 知识库导航（8KB）仍为轮次流水，下一轮梳理压缩 |
| 第85轮 | 2026-11-27 | 架构文档去重：新建 `system-architecture_v2.0.md` 单一权威；v1.0 选型稿 / current 快照 / 项目快照 / 部署路线图 / kb-framework 分别加「已归档 / 历史 / 部分实施 / sqlite_vec 未落地」标注；`docs/process/INDEX.md` 与 02/03/INDEX 指针同步；压缩 01 功能设计 §5.8/§5.10 轮次流水（80.8KB → 39.0KB），记忆总量 165.2KB → 123.3KB | 无 |
| 第86轮 | 2026-11-27 | docs 目录整理：删除 12 项过期/重复/生成物；11 份历史过程记录移入 `docs/process/archive/`；3 份已落地设计稿移入 `docs/archive/`；部署路线图、showcase、导览按分层归位；重写 `docs/process/INDEX.md` 并修正现行文档引用 | `work-log.md` 保留旧路径（历史日志，不回改） |
| 第87轮 | 2026-11-27 | 文档状态与代码对齐：确认未开发清单；把 AI Agent V1.3、confirm HITL、音乐账号、批次 B、Milkdown 改为已完成；工作台趋势/网页按 UI 判未完成；验收清单/部署路线图/知识框架/P2 计划状态真实化 | P2 主体仍未启动；Knowledge Evolution P2–P4 未启动 |
| 第88轮 | 2026-11-27 | 新增 Agent 企业级七层架构适配设计稿；明确 P0 先补 trace/会话/模型路由/Prompt 注册表/结构化输出/prompt_guard；MCP、开放 API、IM 后置；不引入网关/多 Agent/外部向量库/Redis/PG/默认沙箱 | 设计稿待评审；实施尚未开始 |
| 第89轮 | 2026-11-27 | 升级为 Agent 系统架构 v2.0：补齐感知/决策/执行/记忆/学习生命周期、模块职责、HTTP/SSE/工具/技能/错误码契约、五条数据流、异常与重试/降级矩阵、性能/扩展/测试/部署/P0–P3；v1.0 归档 | 设计稿待评审；P0 尚未实施 |
| 第90轮 | 2026-11-27 | Agent P0 实施：会话/消息/运行三表 + `session_store` + 会话接口；三 ID 贯穿 SSE/响应；`model_router`/`prompts`/`structured`；护栏落 `app/guardrails.py` 并接入工具、记忆、外部资料；新增 8 项测试（239→247）；架构文档升 V2.1 | P1–P3 与 P2 其余项未启动 |
| 第91轮 | 2026-11-27 | P2-1/2/3 实施：bench + 慢日志、列表 SQL 下推、检索热路径（snippet/批量取块/向量 LRU），中文零命中回退；新增 10 项测试（247→257）；P2 计划升 v1.1 并回填基线 | P2-5/6/7、M6 面板、Knowledge Evolution P2–P4 未启动 |
| 第92轮 | 2026-11-27 | P2-5/6/7 + M6 实施：LLM 并发闸/客户端缓存、上传走线程池、向量缓存；例行简报（默认关闭）+ 简报接口；趋势/网页/简报三面板替换占位；新增 11 项测试（257→268）；工作台计划升 v2.2 | Knowledge Evolution P2–P4 经用户确认暂缓（待试点语料/golden set/MCP 契约）；Electron/DSH/web_search 按 ADR 不做 |
| 第93轮 | 2026-11-27 | 输入边界与文档收口：Agent 查询限长、input 错误类、新增 1 项测试（268→269）；需求升 V2.2，架构/理解框架/验收/INDEX 的过期基线与 `prompt_guard` 路径统一 | 架构 v2.0 的 P1 路线图（ContextAssembler/Planner/工具并行/检查点/评测 CI）待与用户确认是否实施 |
| 第94轮 | 2026-11-27 | Agent 架构 P1 最小闭环：`ai/context_assembler.py`、`tools._memo` 只读单飞复用、`evaluator/gate.py` + `eval-gate`；新增 5 项测试（269→274）；架构文档升 V2.2，需求/验收/02 基线同步 | Planner 与检查点经用户确认暂缓（触发条件写入架构文档 P1 表） |
| 第95轮 | 2026-11-27 | 验收差距收口：新增 `stage-20261127-gap-plan.md`；A-8 边界文档 / B-4 rerank / B-9·D-7 汇总 / C-4 掩码 / C-7 回收站 / C-8 错误码 / C-10 演示脚本 / D-1 Docker 文件 / D-4 实测基线；新增 7 项测试（274→281）；需求 V2.3、验收 v1.7、系统架构 §5.5、02/03/INDEX 同步 | Docker 本机无守护进程未实测；首屏 LCP 未采集；评测未接 CI |
| 第96轮 | 2026-11-30 | 工作台 M8：Agent 观测面板（后端 overview/runs/activity/feedback + 架构快照 + 前端 AgentPanel 四页签）；新增 2 项测试（281→283）；工作台计划升 v2.3、需求升 V2.4、验收升 v1.8 | Agent 架构 P2/P3、查询改写、压缩下沉仍未启动 |
| 第97轮 | 2026-11-30 | Agent 观测面板分层设计定稿：新增 `docs/design/4-frontend/agent-observability-panel_v1.0.md`；登记过程索引；P1/P2 范围与数据契约（含新增 `agent_run_steps`）已明确 | P1 增强与 P2 采集已于第98轮落地 |
| 第98轮 | 2026-11-30 | 观测面板 P1/P2：概览趋势/技能矩阵/Prompt/记忆·索引·评测/存储；架构页逐层下钻；`agent_run_steps` 步骤时间线；`guardrail_hits` 与 `access_counters`；新增测试断言（仍 2 项用例，覆盖新字段）；设计文档状态改「P0–P2 已实施」 | Agent 架构 P2/P3、查询改写、压缩下沉仍未启动 |
