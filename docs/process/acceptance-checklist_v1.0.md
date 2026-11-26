# 项目验收检查清单 v1.1

> 用途：上线 / 交付前逐项自查，迭代后可复用。
> 判定口径：✅ 已满足　⚠️ 部分满足或有已知限制　❌ 缺失
> 基线时间：2026-11-24（实测：后端 `pytest` **239 passed**，前端 `vitest` **84 passed**；`vue-tsc` 0 错、`build` 成功；浏览器实机走查通过）
> v1.6（2026-11-27）：Agent 架构 v2.0 P1 最小闭环——`ContextAssembler` 上下文组装、只读工具单飞复用、`eval-gate` 评测门禁；Planner 与检查点经确认暂缓；测试基线 **274 / 84**。
> v1.5（2026-11-27）：按当前代码重判——列表分页改为 SQL 下推、全入口防注入落地、异常分类补 `input` 类、应用启动自动生成任务简报；测试基线 **269 / 84**。
> v1.4（2026-11-27）：P2 与工作台 M6 收尾——bench 基线/慢日志、列表 SQL 下推、检索热路径、LLM 并发闸、向量缓存、例行简报，以及趋势/网页/简报三面板；测试基线 **268 / 84**。
> v1.3（2026-11-27）：Agent P0 已实施——会话三表与 `/api/agent/sessions*`、`run_id/session_id/trace_id`、模型路由、Prompt 注册表、结构化输出、全入口护栏；测试基线升至 **247 / 84**（新增 `tests/test_agent_p0.py` 8 项），vue-tsc 与 build 仍通过。
> v1.2（2026-11-27）：按当前代码重判 C / D / F 组——README 与 `.env.example` 已补、索引已加、缓存已分级、部署手册已落地；测试基线更新为 239 / 84；P2 整体仍基本未启动。
> v1.1（2026-11-24）：新增 **E. Agent 运维** 分组（权限 / 异常 / 可信度 / 记忆 / 上下文压缩 / 活动日志 / 管理任务 / 设置可见性），原 E–G 顺延为 F–H；要求基线见 `requirements-boke-v2.0.md` §A6.5–A6.10，设计见 `docs/design/5-backend/ai-agent-design_v1.0.md` §12。
> 说明：本清单只记录**可从代码核实**的事实；未实测的性能数字一律标 ❌，不估算。E 组已于第84轮按代码重判（Agent 运维 M1–M5 落地）。

---

## 0. 结论总览

| 分组 | ✅ | ⚠️ | ❌ | 一句话结论 |
| :--- | :--: | :--: | :--: | :--- |
| A 功能与业务闭环 | 7 | 2 | 0 | 主链路完整，异常路径有覆盖；边界定义与软删除策略仍需文档化 |
| B 知识库与 AI | 5 | 3 | 0 | 有评测、降级与全入口防注入；缺 rerank 与真向量索引（阶段 B 未触发） |
| C 工程质量 | 6 | 3 | 1 | README/.env 已补、索引与分页已落地；仍缺统一响应、软删除与演示脚本 |
| D 部署与可展示 | 4 | 1 | 2 | 部署手册、缓存与 bench 基线已就绪；仍缺 Docker |
| E Agent 运维 | 12 | 0 | 0 | 权限矩阵、写策略与审批、预算、可信度、压缩、活动日志、管理任务、设置页、异常分类（含 input）与全入口防注入均已落地 |

---

## A. 功能与业务闭环

| 编号 | 检查项 | 判定标准 | 现状与证据 | 结论 |
| :--- | :--- | :--- | :--- | :--: |
| A-1 | 写作 → 发布 | 作者可建/改文档，公开开关生效，未公开不可读 | `documents.public` 控制可见性；详情接口校验 `d.public`，否则 404 [blog.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/blog.py#L37-L41)、[database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L19) | ✅ |
| A-2 | 分类 / 标签 | 分类、标签可写可筛 | `documents.category` + `tags`(JSON)；列表按 `category`/`tag` 过滤 [blog.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/blog.py#L23-L26) | ✅ |
| A-3 | 列表 / 详情 | 分页、排序、详情含目录/字数 | `list_docs_page` 过滤/分页全下推 SQL（tag `json_each`、q FTS5），仅当页读盘补摘要/字数；重建空窗回退扫盘 [personal_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/personal_service.py) | ✅ P2-2 已改 |
| A-4 | 搜索 | 关键词、全文、命中可跳转 | `unified_search` 统一入口，支持 `top_k` / `min_score` / 多路融合 [search_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/search_service.py#L125-L255) | ✅ |
| A-5 | 评论 / 权限 | 审核、回复、禁词、限流、越权拦截 | 评论状态机 `pending/published/rejected/hidden/deleted`、两层回复、禁词表、频率限制；非公开文章评论 404 [database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L201-L232)、[test_batch_b_interactions.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/tests/test_batch_b_interactions.py) | ✅ |
| A-6 | 知识库全链路 | 上传/收集 → 解析 → 切分 → 向量化 → 检索 → 召回 → 生成 → 引用 | 归一化、4 种切分策略、3 种 Embedder、`chunks` 向量表、混合检索、Agent `sources` 全链路具备 [collect_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/collect_service.py)、[search_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/search_service.py)、[agent_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/agent_service.py) | ✅ |
| A-7 | 异常路径 | 上传/解析失败、检索为空、模型超时、无权限均有明确表现 | 解析类异常有单测（媒体不支持、空文本报错）[test_collect_normalize.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/tests/test_collect_normalize.py)；无 Key/失败回退 demo [agent_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/agent_service.py#L76-L100)；鉴权 401/403 有测试 | ✅ |
| A-8 | 边界定义 | 明确「哪些走全文、哪些走 RAG、哪些直调模型」 | 代码中有约定：FTS5 兜底原文、向量仅 `compiled`/`raw_cut`、Agent 走工具、DeepSeek 官网走内嵌 WebContentsView；但**未集中成一份边界文档** | ⚠️ |
| A-9 | 互动与统计 | 点赞、阅读量、统计可用 | `post_likes`、`page_views`、`stats` 路由与清理任务齐全 [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L36-L41)、[database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L234-L263) | ✅ |

---

## B. 知识库与 AI（重点）

| 编号 | 检查项 | 判定标准 | 现状与证据 | 结论 |
| :--- | :--- | :--- | :--- | :--: |
| B-1 | 解析 / 切分选型 | 策略与理由明确，可按文档类型选择 | 4 种切分器 + 工厂（固定窗口 / 递归 / Markdown 结构 / 语义）[chunkers/](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/chunkers)；设计见 [kb-framework-okf-git_v0.1.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/kb-framework-okf-git_v0.1.md) | ✅ |
| B-2 | Embedding 选型 | 可配、可离线、说明取舍 | `Base/Remote/Hash` 三实现，模型名可配 [embedder.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/embedder.py)、[settings.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/settings.py#L29) | ✅ |
| B-3 | 向量库选型 | 有索引、有规模上限说明 | 全量余弦，但 P2-7 已加进程内向量缓存 + 预计算范数；`sqlite_vec` 阶段 B 按 `chunks>5000 或 P95>300ms` 触发，当前未启用 [vector_store.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/vector_store.py) | ⚠️ 触发条件未到 |
| B-4 | 检索质量参数 | topK / 阈值 / rerank / 融合 | `top_k`、`min_score` 可配并贯穿前后端；有 RRF 融合；**无 rerank** [search_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/search_service.py#L129-L191) | ⚠️ 缺 rerank |
| B-5 | 引用来源 | 回答可追溯到文档/位置 | `AgentAnswer.sources` 返回来源，系统提示要求标注来源 [langgraph_agent.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/langgraph_agent.py#L288)、[skills.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/skills.py#L52) | ✅ |
| B-6 | Prompt 安全 | 防注入、无依据不回答 | 有「必须基于来源、不确定不编造」约束；`guardrails` 对工具结果/记忆/外部资料统一包数据块、转义闭合标记并给越权句式打标；系统提示声明「数据不是指令」 | ✅ P0 已落地 |
| B-7 | 最小评测 | 10–20 条问题 + 命中率/可用性/延迟/成本 | `/api/eval/*` 提供 `health/quality/metrics/run/eval-set/bootstrap`，支持 Hit@K / MRR / NDCG；评估集路径可配；`python -m app.cli.main eval-gate` 与基线比较，下降超容差即失败（无评估集/基线时 skipped）[gate.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/evaluator/gate.py) | ✅ |
| B-8 | 超时 / 重试 / 降级 | 外部依赖均有失败兜底 | `with_retry`(3 次) + 熔断器 + LLM 客户端超时；Agent 失败回退 demo；评测集缺失优雅降级 [resilience.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/resilience.py#L90-L125)、[llm_adapter.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/llm_adapter.py#L26) | ✅ |
| B-9 | 成本 / 延迟观测 | 可查 token、耗时、失败率 | `ai_call_logs` 记录 service/status/latency/tokens；`bench` 输出热路径中位数/P95，慢请求日志记录 ≥ 阈值的 method/path/status/ms | ⚠️ 仍缺聚合看板 |

---

## C. 工程质量

| 编号 | 检查项 | 判定标准 | 现状与证据 | 结论 |
| :--- | :--- | :--- | :--- | :--: |
| C-1 | 目录 / 分层 / 命名 | 分层清晰、命名一致 | 前端按 `api/blog/components/kb/router/stores/...`，后端按 `ai/cli/db/knowledge/models/routers`；有 [system-architecture_v2.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/system-architecture_v2.0.md) | ✅ |
| C-2 | README | 有启动方式、架构说明、目录导览 | 根目录已有 `README.md`（启动 / 构建 / 部署 / 技术栈 / 目录）；目录地图见 `project-comprehension-framework_v1.0.md` §1.1 | ✅ |
| C-3 | 配置与密钥分离 | 不硬编码 Key，提供 `.env.example` | 全部走 `BOKE_*` 环境变量；根目录已有 `.env.example`，`.env` 已被忽略 [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L59-L93) | ✅ |
| C-4 | Key 不回显前端 | 前端只拿掩码，不拿明文 | `GET /api/settings/ai` 返回 `llm_keys[].key` **明文**（仅作者可访问）[settings.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/settings.py#L94-L122) | ⚠️ 建议掩码 + 单独改密 |
| C-5 | 表设计 / 索引 | 关键查询有索引、无全表扫热点 | 30 张实体表 + 2 张 FTS5；`idx_documents_public_updated`、`idx_documents_category` 已补；仍无外键声明（设计选择）[database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py) | ✅ |
| C-6 | 分页 | 列表接口均有 limit/offset 或 page | 后台 CRUD、博客列表、Agent 会话/活动日志均有分页参数；博客列表已改为 SQL 下推分页 | ✅ P2-2 已改 |
| C-7 | 软删除 | 删除可恢复、有关联处理 | 评论用 `status='deleted'` 保留线程占位；文档为**物理删除 + 同步删 Markdown**；无统一软删除策略 [personal_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/personal_service.py#L175-L184) | ⚠️ |
| C-8 | 参数校验 / 错误码 / 统一返回 | Pydantic 校验、错误码语义清晰、响应结构统一 | 入参普遍有 Pydantic 约束；错误走 `HTTPException(status, detail)`；**无统一响应 envelope、无错误码表** | ⚠️ |
| C-9 | 测试 | 关键逻辑有单测、可一键跑 | 后端 **274 passed**、前端 **84 passed**，覆盖鉴权、评论、领域、采集、管理后台、韧性、Agent 运维、Agent P0（会话/路由/护栏/输入校验）、Agent P1（上下文组装/工具复用/评测门禁）、P2（列表/检索/并发/简报/向量缓存）等 | ✅ |
| C-10 | 可复现演示脚本 | 有一键演示 / 种子数据 | 无 Makefile / 脚本；仅能靠 `pytest` 与手动启动复现 | ❌ |

---

## D. 部署与可展示性

| 编号 | 检查项 | 判定标准 | 现状与证据 | 结论 |
| :--- | :--- | :--- | :--- | :--: |
| D-1 | 一键启动 / 部署 | Docker / compose / 启动脚本 | 已有 `deploy/nginx.conf`、`deploy/boke.service`、`deploy/backup.sh`；**仍无 Dockerfile / Compose / Makefile** | ⚠️ |
| D-2 | 部署文档 | 有可照做的操作手册 | `deploy/README.md` 提供逐步命令（构建 / nginx / systemd / 备份 / 验收）；架构约束见 `system-architecture_v2.0.md` §5 | ✅ |
| D-3 | 日志 / 错误捕获 / 健康检查 | 可定位线上问题 | JSON 结构化日志 + 全局异常兜底 + `/api/health` [logging_conf.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/logging_conf.py)、[main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L104-L112)；默认只输出 stdout，未配日志轮转与告警 | ✅ 基础具备 |
| D-4 | 性能基线 | 首屏 / 搜索 / RAG 的 P95 有实测值 | **仍无实测基线**；已知风险：向量暴力扫描、博客内存分页、部分聚合无 TTL 缓存 | ❌ |
| D-5 | 缓存 | 静态强缓存 + 接口合理缓存 | 已分级：`/api/**` no-store；上传物 7 天；hash 产物 1 年 immutable；`index.html` no-cache [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py) | ✅ |
| D-6 | 安全 | 上传限制 / XSS / 越权 / Key / 限流 / SSRF | 上传 8MB + 内容嗅探 + 扩展名一致性 + SVG 消毒 [upload.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/upload.py#L24-L111)；前端 DOMPurify + 后端 CSP [markdown.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/utils/markdown.ts#L127)；登录限流 [auth.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/auth.py#L42-L51)；SSRF 防护；CORS 可配 | ✅ 除 Key 回显外 |
| D-7 | 可量化数据 | 文章数 / 命中率 / 平均响应 / Token 成本 | 数据源都在（`documents`、`ai_call_logs`、`page_views`、`/api/eval/metrics`），但**未汇总成一组对外数字** | ⚠️ 需采集 |

---

## E. Agent 运维

> 要求：`requirements-boke-v2.0.md` §A6.5–A6.10；设计：`docs/design/5-backend/ai-agent-design_v1.0.md` §12。
> 第84轮复判：Agent 运维 M1–M5 已落地，E-4（input 类）、E-7（全站防注入）仍为部分满足。

| 编号 | 检查项 | 判定标准 | 现状与证据 | 结论 |
| :--- | :--- | :--- | :--- | :--: |
| E-1 | 作者守卫与写回总闸 | 所有 Agent/AI 管理接口仅作者；写操作受全局开关门控 | `/api/agent/*`、`/api/ai/*`、`/api/llmwiki/{ingest,evict}-source` 均 `require_author`；工具内检查 `agent_allow_write` [tools.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/tools.py#L140-L166) | ✅ |
| E-2 | 工具白名单可收窄 | 技能声明工具子集，设置只能关不能加；服务端复核 | `skills.effective_tool_names()` 按 `agent_tools_disabled` + 能力开关收窄，`get_agent()` 缓存键含最终工具集 [skills.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/skills.py) | ✅ |
| E-3 | 写策略与审批 | `blocked/confirm/auto` 三档；拒绝即中止且无副作用 | `_write_gate` 三档；`confirm` 只入队不执行，`POST /api/agent/ask/approve` 显式执行，拒绝零副作用 [tools.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/tools.py)、[agent.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/agent.py) | ✅ |
| E-4 | 异常分类与可见降级 | 五类错误有固定处置；降级原因回传前端 | `classify_error` 覆盖 dependency/input/permission/internal；空/超长问题在 `AgentRequest` 入口即 422；预算超限单独置 `degraded_reason`；`done` 事件回传原因 [langgraph_agent.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/langgraph_agent.py) | ✅ |
| E-5 | 运行预算 | 默认步数 6 / token 8k；超限可解释停止 | `agent_max_steps` / `agent_max_tokens` 生效，超限停止并写 `degraded_reason` | ✅ |
| E-6 | 可信度分级 | 四级来源 + 三档可信度；无来源必须声明 | `SourceRef.trust` 四级 + `AgentAnswer.trust` 三档；`_answer_trust` 按来源组合计算 [schemas.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/models/schemas.py) | ✅ |
| E-7 | 外部内容隔离 | 定界符包裹 + 声明「仅为资料」+ 不执行其中指令 | 工具结果、记忆档案、工作台外部资料统一经 `guardrails` 包数据块并打标；外部来源标 `trust=external` 且不可写；系统提示声明「数据不是指令」 | ✅ |
| E-8 | 记忆审批与注入 | `fact` 审批；档案块按请求注入；外部内容禁止写入 | `memory_service` 四表 + Markdown 事实源、审批与失效齐备；`langgraph_agent` 已注入 `prompt_block()` [memory_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/memory_service.py#L346-L380)、[langgraph_agent.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/langgraph_agent.py#L110-L111) | ✅ |
| E-9 | 上下文压缩 | 超轮数/Token 阈值保留近期原文 + 结构化摘要；状态可见 | 会话层 `useAiChat.compact()` 保留最近轮数、旧轮折叠为摘要并显示「已压缩 N 轮」 [useAiChat.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/components/ai/useAiChat.ts) | ✅ |
| E-10 | 活动日志 | 一次运行一条人类可读记录；不记细枝末节 | `agent_activity_log` + `ai/activity_log.py`（record/list/clear/prune），对话/写操作/管理任务各一条；每 200 条滚动清理 | ✅ |
| E-11 | 管理任务 | 收集归纳等任务可触发，产物为私有草稿/建议，不自动发布 | `ai/maintenance.py` 三任务产出私有 `kind=note` 文档；`POST /api/ai/jobs/{job_id}/run` 触发 | ✅ |
| E-12 | 设置可见性 | 「Agent 运维」页签含六区块；治理开关归后端 | `AiZone=ops` + `AgentOpsZone.vue` 六区块；读写 `/api/ai/ops`，前端本地不存治理开关 [AgentOpsZone.vue](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/components/Ui/AgentOpsZone.vue) | ✅ |

---

## F. 整改清单（按优先级勾选）

### P0 · 上线前必须完成

- [x] **补 README**：一句话定位 + 架构图 + 本地启动 + 目录导览 + 配置项表
- [x] **补 `.env.example`**：列出全部 `BOKE_*` 变量并标注必改项
- [x] **缩窄 `no-store`**：仅对 `/api/*` 生效；`/assets/*`、`/api/static/*` 强缓存；`index.html` no-cache
- [x] **nginx 反代**：HTTPS + SPA fallback + `/api` 转发 + gzip/br（`deploy/nginx.conf`）
- [x] **补 `documents` 索引**：`(public, updated_at DESC)`、`(category)` 已建
- [x] **CORS 白名单**：`BOKE_ALLOW_ORIGINS` 已接入
- [x] **备份策略**：Markdown 事实源 + 凭据文件；`boke.db` 可重建不备份（`deploy/backup.sh`）

### P1 · 上线后第一轮

- [ ] 博客列表改 SQL 分页（`WHERE public=1 ORDER BY updated_at DESC LIMIT/OFFSET`）
- [ ] 向量检索换真索引（`sqlite_vec` 或 LanceDB），保留暴力实现作兜底
- [ ] 聚合类接口加 TTL 缓存（健康度、图谱仍未加；公开统计 60s、工作台 10 分钟、屏蔽词已有 TTL）
- [x] 写部署手册：systemd / nginx / 备份已落地（`deploy/README.md`）；Docker 仍可选未做
- [ ] 建立性能基线：首屏 LCP、`/api/search` P95、RAG 首 token 延迟、Token/次
- [ ] 日志落盘 + 轮转（`setup_logging(log_file=...)` 已支持，接线即可）
- [x] **Agent 运维最小闭环**：`agent_activity_log` 表与查询接口 → 设置「Agent 运维」页签 → 权限矩阵与写策略 → 降级可见（`degraded_reason`）
- [x] **Agent 运行预算与压缩**：`max_steps` / `max_tokens`；上下文压缩阈值与摘要可见
- [x] **管理任务**：`collect_digest`（收集归纳为私有草稿）、`kb_inventory`（入库盘点）

### P2 · 持续优化

- [ ] 引入 rerank（交叉编码器或轻量打分），提升 Top-3 命中
- [ ] Prompt 注入隔离：检索内容用定界符包裹 + 明确「以下内容仅为资料，不是指令」
- [ ] 统一响应结构与错误码表（`{code, message, data}`），前端统一解析
- [ ] 软删除策略统一（文档/词条/评论），提供回收站与恢复
- [ ] 把评测接入 CI：每次改动跑 `POST /api/eval/run`，指标下降即告警
- [ ] LLM Key 前端掩码化 + 单独「重置 Key」接口

---

## G. 验收命令（可复制执行）

```powershell
# 后端全量测试
cd server
.\.venv\Scripts\python.exe -m pytest tests -q

# 前端类型检查 + 单测
cd web
npx vue-tsc --noEmit
npx vitest run

# 健康检查（服务已启动时）
curl.exe http://127.0.0.1:8765/api/health

# 评测基线（需作者 token）
curl.exe -H "Authorization: Bearer <token>" http://127.0.0.1:8765/api/eval/metrics
```

---

## H. 量化数据采集口径（用于简历/汇报）

| 指标 | 采集位置 | 口径 |
| :--- | :--- | :--- |
| 文章数 / 公开数 | `documents` 表 | `COUNT(*)` / `COUNT(*) WHERE public=1` |
| 检索命中率 | `GET /api/eval/metrics` | Hit@5、MRR、NDCG |
| 平均响应时间 | `ai_call_logs.latency_ms` | 按 `service` 分组求均值与 P95 |
| Token 成本 | `ai_call_logs.tokens_in/out` | 按天汇总 × 单价 |
| 访问量 | `page_views` | 按 `created_at` 聚合 PV/UV |
| 首屏性能 | 浏览器 Performance | LCP / FCP / TTFB（需实测后填写） |

> 注意：以上数字**当前尚未汇总**，汇报前需实际运行采集，禁止估算。
