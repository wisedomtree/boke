# Boke 系统架构与技术栈选型（V2.0 · 实现对齐）

版本：V2.0 | 日期：2026-11-27 | 状态：现行（唯一权威架构文档）
取代：旧版架构 v1.0 选型稿与 2026-09 现状快照（均已删除，历史见 Git 提交记录）

> 本文以 **2026-11-27 代码实测与依赖安装结果** 为准，回答四件事：系统怎么分层、模块职责边界在哪、数据怎么流、怎么部署。
> 技术栈章节只写「实际在用」的组件与版本；未采用的方案单独列出并说明原因，避免与实现脱节。
> 架构约束与历史决策追溯见 `project-memory/03-决策记录.md`；跨系统定位速查见 `project-comprehension-framework_v1.0.md`。

---

## 0. 一句话定位

本地优先（local-first）的 **个人知识博客兼知识库**：

- 前台是公开博客（初始页 / 三栏首页 / 关于 / 展示 / 工作台）；
- 后台是个人知识库（记录 / 收集 / LLM Wiki / 动态域 / 图谱）；
- **Markdown 是事实源，SQLite 是可删除重建的派生索引**；
- 同一份内容同时供人阅读与 AI 检索、问答、整理；
- 单机单进程、可离线运行；未配置 LLM Key 时全链路降级为 demo，不阻塞本地读写。

---

## 1. 设计原则（代码中实际贯彻的）

| # | 原则 | 落地方式 |
| :--- | :--- | :--- |
| 1 | 事实源唯一 | `BOKE_DATA_ROOT` 下的 Markdown（`kb/`、`collect/`、`domains/`、`llmwiki/`、`memory/`）是内容本体；`boke.db` 只做索引 |
| 2 | 索引可重建 | `knowledge/rebuild.py` 启动后台增量重建，`manifest` 作断点；删库不影响内容 |
| 3 | 单一读写入口 | 前端与（未来）外部插件只能经后端 API 访问数据，权限边界统一在服务端 |
| 4 | 离线优先 | 未配 Key 走 demo / HashEmbedder；核心 CRUD 与检索不依赖网络 |
| 5 | 单机低运维 | 单进程单 worker、SQLite WAL、进程内缓存与限流，不引入 Redis / 消息队列 |
| 6 | 前后端契约清晰 | Pydantic v2 定义响应模型，FastAPI 自动生成 OpenAPI；前端走统一 `api/` 层 |
| 7 | 可替换点收敛 | RAG 六段与图谱只认 `knowledge/protocols.py` 的 Protocol 契约 |
| 8 | 能力开关不是权限 | 前端能力开关只表达意图，服务端按作者守卫、工具白名单与写策略再校验 |

---

## 2. 分层架构

### 2.1 总图

```
┌──────────────────────────────────────────────────────────────────────┐
│ 表现层  web/（Vue 3 SPA）                                             │
│   初始页 Hero │ 博客三栏 │ 文章详情 │ 关于 │ 展示 │ 工作台 │ 知识库后台 │
│   组件系统（widget / Ui / 编辑器）· 个性化（外观令牌）                  │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ REST /api/* · SSE（Agent 流式）
┌───────────────────────────────▼──────────────────────────────────────┐
│ 接入层  FastAPI（server/app/main.py）                                 │
│   CORS · 安全头 · 分级缓存 · 全局异常兜底 · 静态托管 · /api/health      │
│   auth（PBKDF2 + 不透明 session token）· ratelimit（内存滑动窗口）      │
└───────────────────────────────┬──────────────────────────────────────┘
┌───────────────────────────────▼──────────────────────────────────────┐
│ 应用服务层  routers/（28 个 router 实例）                              │
│   公开：blog / about / showcase / music / account / upload / stats     │
│   作者：personal / collect / llmwiki / domains / links / graph /       │
│         search / agent / ai / eval / memory / workbench / export /     │
│         settings / admin / comments_admin / interactions / git         │
└───────────────────────────────┬──────────────────────────────────────┘
┌───────────────────────────────▼──────────────────────────────────────┐
│ 领域能力层  knowledge/ + ai/                                          │
│   内容：personal / collect / normalize / llmwiki / domain / memory     │
│   检索：chunkers → embedder → storage → retriever(bm25/vector/rrf)     │
│   智能：agent_service → langgraph_agent → skills/tools → llm_adapter   │
│   治理：activity_log / call_logs / ledger / maintenance / evaluator    │
└───────────────────────────────┬──────────────────────────────────────┘
┌───────────────────────────────▼──────────────────────────────────────┐
│ 数据层                                                                │
│   事实源：BOKE_DATA_ROOT 下 Markdown + 媒体文件                       │
│   派生索引：boke.db（SQLite WAL + FTS5 + 向量 BLOB + 图谱/记忆/统计）   │
│   运行时配置：settings.json（经 runtime_settings 覆盖环境变量）         │
└──────────────────────────────────────────────────────────────────────┘
```

### 2.2 五层职责

| 层 | 职责 | 不该做的事 |
| :--- | :--- | :--- |
| 表现层 | 渲染、交互、偏好持久化、外观令牌计算 | 不直接读文件、不直接调 LLM、不绕过 `api/` 发业务请求 |
| 接入层 | 鉴权、限流、CORS/安全头、缓存分级、异常兜底、静态托管 | 不写业务逻辑 |
| 应用服务层 | 参数校验、权限判定、编排领域服务、返回契约 | 不直接拼 SQL / 不直接读写文件（走 knowledge 服务） |
| 领域能力层 | 内容管线、检索、AI Agent、索引重建、评估、治理 | 不依赖路由或 UI；不反向依赖表现层 |
| 数据层 | Markdown 事实源、SQLite 派生索引、运行时配置 | 索引不得成为唯一来源 |

### 2.3 横切能力

| 能力 | 位置 | 说明 |
| :--- | :--- | :--- |
| 鉴权 | `auth.py` | 首个注册用户为 `author`，其余 `reader`；PBKDF2-SHA256 12 万轮；session token 7 天；`<audio>`/iframe 用查询令牌变体 |
| 限流 | `ratelimit.py` + `auth.check_login_throttle` | 进程内滑动窗口；登录/注册同 IP 60 秒 10 次 |
| 重试与熔断 | `resilience.py` | LLM/Embedding 连接类异常重试 3 次，连续失败熔断 30 秒 |
| 安全 | `security.py` / `_ssrf.py` | 环回守卫、路径穿越校验、SSRF 逐跳校验、XSS 消毒开关 |
| 日志 | `logging_conf.py` | 单行 JSON 输出 stdout，交 journald 收集 |
| 审计 | `db/audit_log.py` | 数据后台写操作留痕 |
| 运行时设置 | `runtime_settings.py` | `settings.json` 覆盖环境变量；`set_many()` 单次落盘 |

---

## 3. 模块职责与边界

### 3.1 前端 `web/src`

| 模块 | 职责 | 关键入口 |
| :--- | :--- | :--- |
| `views/` + `router/` | 4 条壳路由（初始页 / 博客 / 知识库 / 设置），就地切换不刷页 | `Desktop.vue`、`router/index.ts` |
| `blog/` | 博客三栏、文章流、关于/展示、中区补间 | `BlogView.vue`、`useMidMorph.ts` |
| `blog/workbench/` | 作者专属第 4 视图：壳 + 注册表 + 布局 + 面板总线 | `WorkbenchShell.vue`、`registry.ts`、`useWorkspace.ts` |
| `kb/` | 知识库三栏、文件浏览器、编辑器容器、图谱 | `KbView.vue`、`KbExplorer.vue`、`KbMid.vue` |
| `components/widgets/` | 侧栏 widget 注册表与详情态 | `registry.ts`、`WidgetBox.vue`、`WidgetStage.vue` |
| `components/Ui/` | 通用控件与设置面板 | `SettingsNav.vue`、`settingsTabs.ts`、`AgentOpsZone.vue` |
| `components/ai/` | 对话共享内核（会话 / 能力 / 可信度 / 压缩 / 待确认写） | `useAiChat.ts`、`AiChatCore.vue` |
| `components/Editor/` | 编辑器 | `EditorMilkdown.vue`（默认）、`EditorVditor.vue`（回退） |
| `stores/` | 偏好三桶与业务状态 | `ui.ts`、`blog.ts`、`kb.ts`、`player.ts` |
| `theme/` + `styles/` | 外观令牌唯一计算入口与设计令牌 | `theme/appearance.ts`、`styles/app.css` |
| `api/` | 统一请求层 | `client.ts`（含 `authHeaders()`）、各业务 `*.ts` |
| `composables/fx/` | 3D/动效引擎（three、星河、声场） | `engine.ts`、`starRiver.ts`、`sonicStage.ts` |

**前端铁律**：

1. 中区统一为「面」：`.mid-face` 只补间宽高且恒不透明，`.mid-body` 是唯一透明度入口。
2. 玻璃祖先不得有 `opacity < 1`；宽度只取根变量。
3. 弹窗必须 `Teleport`；提示框只认 `data-tip`；文字着色只走受控语法。
4. 组件只接收 props / 注入，不自己取业务数据。
5. 能力开关只是意图，服务端必须再校验。

### 3.2 后端路由 `server/app/routers`

| 分组 | 路由 | 职责 |
| :--- | :--- | :--- |
| 公开读 | `blog` `about` `showcase` `music` `account` `stats` `upload` | 博客投影、关于/展示、音乐清单与流、公开统计、上传 |
| 内容 | `personal` `collect` `llmwiki` `domains` `links` `graph` | 记录 CRUD、收集与归一化、Wiki 摄入与编译、动态域、链接/血缘、图谱 |
| 检索与 AI | `search` `agent` `ai` `memory` `workbench` `eval` | 统一检索、Agent 问答/流式/审批、AI 能力与运维、记忆、工作台、评估 |
| 账号与治理 | `auth` `settings` `admin` `comments_admin` `interactions` `git` `export` | 登录注册、运行时设置、数据后台、评论管理、点赞/评论、Git 版本化、目录导出 |

### 3.3 领域服务 `server/app/knowledge`

| 子系统 | 职责 | 入口 |
| :--- | :--- | :--- |
| 内容事实源 | 记录、收集、归一化、账号、关于 | `personal_service.py`、`collect_service.py`、`normalize_service.py` |
| 知识编译 | LLM Wiki 双轨（Raw → Wiki）、OKF 读写、增量账本 | `llmwiki_service.py`、`okf_io.py`、`ai/ledger.py` |
| 动态域 | 域实体、成员关系、零依赖发现、六维质量 | `domain_service.py`、`domain_discovery.py`、`domain_index.py` |
| RAG 管线 | 切分 → 向量化 → 存储 → 检索 → 评估 | `protocols.py`、`chunkers/`、`embedder.py`、`storage/`、`retriever/` |
| 检索 | 混合检索、RRF 融合、图谱 1-hop 扩散 | `search_service.py` |
| 索引 | 启动增量重建、全量重建、清单 | `rebuild.py`、`manifest.py`、`vector_store.py` |
| 记忆 | 四表 + Markdown 事实源、审批与召回 | `memory_service.py` |
| 外部获取 | GitHub Trending、仓库 README、网页正文、SSRF 校验 | `workbench_service.py` |
| 媒体与办公 | 音乐导入、平台账号、Office/PDF 预览 | `music_*.py`、`office_preview.py`、`_kugou.py` |

### 3.4 AI `server/app/ai`

| 模块 | 职责 |
| :--- | :--- |
| `agent_service.py` | 门面：真 Agent / demo 双轨，熔断回退，每次对话落活动日志 |
| `langgraph_agent.py` | LangGraph 流式执行：异常五分类、预算、重试、可信度、记忆开关、能力收窄 |
| `skills.py` | 技能包、工具元数据、工作流、写策略、可信度规则、`effective_tool_names()` |
| `tools.py` | JSON Schema 原子工具、来源可信度、写门控 `_write_gate`、待确认队列 |
| `llm_adapter.py` | DeepSeek / OpenAI 兼容 chat / streaming / token 估算 + demo 回退 |
| `activity_log.py` | 人类可读活动日志 + 滚动清理 + 异常摘要 |
| `call_logs.py` / `ledger.py` | 工具级技术明细、Wiki 整理账本 |
| `maintenance.py` | 管理任务：收集归纳 / 入库盘点 / 词条整理建议 |

### 3.5 依赖方向

允许：

```
页面 / 工作台 / 组件 → api/* → routers/* → knowledge|ai/* → db|文件系统
```

禁止：

1. 组件 / 面板直接读文件、调 LLM、写数据库。
2. 领域服务反向依赖路由或 UI。
3. AI 工具绕过 `search_service` 另造检索。
4. 为假设需求新增抽象；可替换点只认 `protocols.py` 既有契约。

---

## 4. 数据流

### 4.1 写入

```
编辑器 / 工作台便签
  → PUT /api/kb/docs/{id}（或 POST 首次落库）
  → personal_service 写 Markdown（frontmatter）
  → 更新 documents / chunks / FTS5 / manifest
  → 可选：Git 自动提交（默认关）

收集 / 网址 / 上传
  → POST /api/collect
  → 原始文件落 collect/ + 元数据
  → 首次预览/摄入时懒归一化到 collect_md/

LLM Wiki 编译
  → POST /api/llmwiki/*
  → chunker → embedder → 向量与词条写入
  → 状态机 pending | indexing | ready | failed
```

### 4.2 读取与检索

```
TopBar 搜索 / AI 工具
  → GET /api/search?q=&scope=&mode=
  → search_service.unified_search
  → 标题/目录/标签预筛 → FTS5/BM25 → 向量 → RRF 融合
  → balanced/quality 档做 1-hop 图谱扩散
  → 返回 SearchHit（含来源、域、标签、hit_via）
```

### 4.3 索引重建

```
启动（lifespan）
  → init_db + ensure_dirs
  → rebuild.start_rebuild(full=False)（daemon 线程）
  → 读 manifest 比对内容 hash
  → 有变更：先删后写分批重建
  → 写 index_meta / rebuild_logs
```

读路径必须容忍重建空窗：列表空结果回退扫盘。

### 4.4 Agent 对话

```
前端 useAiChat
  → POST /api/agent/ask/stream（SSE，带 authHeaders）
  → agent_service.run()
  → langgraph_agent.stream()
      ├─ 真模型：LLM + tools（读库 / 写回门控 / 外部资料）
      └─ 无 Key：demo 模板应答
  → 事件流：文本增量 / 工具调用 / 来源 / 可信度 / 待确认写
  → 活动日志 + ai_call_logs 落库
写操作：confirm 策略进入待确认队列 → POST /api/agent/ask/approve 再执行
```

### 4.5 鉴权

```
注册（首个用户 → author）
  → PBKDF2 哈希入库
登录 → 校验 → secrets.token_urlsafe → sessions 表（7 天）
请求 → Authorization: Bearer <token> → require_auth / require_author
媒体请求 → 查询令牌 ?t=<token>（<audio>/iframe 无法带头）
```

---

## 5. 部署架构

### 5.1 开发态

```
浏览器 :5173
  → Vite dev server（/api 代理到 127.0.0.1:8765）
  → uvicorn app.main:app --reload
  → BOKE_DATA_ROOT（开发建议 .boke-data-dev）
```

### 5.2 生产态（单机）

```
浏览器
  │ HTTPS
  ▼
nginx（443，终止 TLS、gzip、静态托管）
  ├── /            → $BOKE_DATA_ROOT/web_dist（SPA fallback，no-cache）
  ├── /assets/     → 带 hash 静态产物（1 年 immutable）
  ├── /api/images/、/api/static/ → 反代后端（7 天缓存）
  └── /api/        → 127.0.0.1:8765（proxy_buffering off，SSE 长连接）
                        │
                     uvicorn --workers 1（systemd 守护）
                        │
                $BOKE_DATA_ROOT（Markdown + boke.db + settings.json）
```

物理产物：

| 文件 | 作用 |
| :--- | :--- |
| `deploy/nginx.conf` | HTTPS、静态托管、缓存分级、SSE 反代 |
| `deploy/boke.service` | systemd 单元，`--workers 1` 写死 |
| `deploy/backup.sh` | 事实源打包 + SQLite `.backup` 快照，日备 7 / 周备 4 |
| `.env.example` | 全部环境变量样例（生产必改项已标注） |

### 5.3 关键约束

1. **单 worker**：SQLite 单写者 + 启动增量重建在进程内，多 worker 会并发重建并放大写锁竞争。
2. **uvicorn 只监听回环**：对外由 nginx 终止 TLS，不直接暴露后端。
3. **前端产物不在仓库**：`web_dist` 位于数据根，部署时必须显式构建并拷贝，否则 `/` 不挂载。
4. **备份只备事实源**：`boke.db`、`collect_md/`、`web_dist/` 可重建；`settings.json` 含 LLM Key，权限固定 600。
5. **单机优先**：默认 systemd + nginx；另提供 `Dockerfile` / `docker-compose.yml` 单镜像单 worker 方案（本机无 Docker 守护进程，构建未实测）。

### 5.4 可观测性

| 项 | 现状 |
| :--- | :--- |
| 健康检查 | `GET /api/health` 恒 200，附 `db` / `index` 诊断字段 |
| 日志 | JSON 行输出 stdout，`journalctl -u boke -f` 查看 |
| 慢请求 | `app.cli bench` 性能基线，≥500ms 记录路径/耗时/状态 |
| 量化汇总 | `GET /api/eval/ops-summary`（作者）与 `python -m app.cli.main metrics`：内容量 / 索引量 / LLM 延迟与 Token / PV·UV |
| AI 调用 | `ai_call_logs`（技术明细）+ `agent_activity_log`（人类可读） |
| 评估 | `evaluator/`：Recall@K / nDCG / MRR、延迟分位、逐层指标 |

### 5.5 错误响应契约

所有失败响应统一为 `{"detail": {"code": "...", "message": "..."}}`（成功响应结构不变）。历史 `HTTPException(status, "说明")` 由 `app/errors.py` 按状态码补默认 code，新增代码可用 `api_error(status, code, message)` 显式指定。

| HTTP | 默认 code | 语义 |
| :-- | :-- | :-- |
| 400 | `bad_request` | 参数语义非法（如枚举值不在白名单） |
| 401 | `unauthorized` | 未登录 / 令牌失效 |
| 403 | `forbidden` | 已登录但非作者 / 越权 |
| 404 | `not_found` | 资源不存在 |
| 409 | `conflict` | 状态冲突（如恢复时同名文件已存在） |
| 413 | `payload_too_large` | 上传超限 |
| 422 | `validation_error` | 入参校验失败（附 `errors` 明细） |
| 429 | `rate_limited` | 触发限流 |
| 500 | `internal_error` | 未捕获异常（响应不暴露内部细节） |
| 503 | `dependency_unavailable` | 依赖不可用 |

前端 `web/src/api/client.ts` 的 `ApiError` 同时携带 `status` 与 `code`，展示用 `message`。

---

## 6. 技术栈清单（实测版本）

> 版本取自 2026-11-27 本机 `pip freeze` 与 `npm ls --depth=0`，与 `server/requirements.txt`、`web/package.json` 的实际安装一致。

### 6.1 前端

| 组件 | 实测版本 | 用途 | 选型依据 |
| :--- | :--- | :--- | :--- |
| Vue | 3.5.42 | 视图框架 | 组合式 API + `<script setup>` 适合高交互单页；生态成熟 |
| Vue Router | 4.6.4 | 4 条壳路由 | 只需就地切换，不依赖 SSR/SEO |
| Pinia | 2.3.1 | 状态管理 | 轻量、TS 友好；偏好三桶与业务 store |
| Vite | 5.4.21 | 构建 / dev server | 启动快、按路由与重依赖分包 |
| TypeScript | 5.9.3 | 类型系统 | 严格模式；`vue-tsc` 纳入构建门禁 |
| vue-tsc | 2.2.12 | 模板类型检查 | `npm run build` 前置门禁 |
| Vitest | 3.2.7 | 单元测试 | 与 Vite 同源，配置零成本 |
| jsdom | 25.0.1 | DOM 测试环境 | 组件与 store 测试 |
| @vue/test-utils | 2.5.0 | 组件测试工具 | 官方方案 |
| markdown-it | 14.3.1 | Markdown 渲染 | 前端博客正文渲染，可控插件 |
| DOMPurify | 3.4.14 | XSS 消毒 | 渲染前净化 HTML |
| highlight.js | 11.12.0 | 代码高亮 | 独立 chunk，避免首屏负担 |
| Milkdown（Crepe） | 7.22.1 | 编辑器（默认） | ProseMirror 内核，Markdown 双向，替代 Vditor 的迁移目标 |
| Vditor | 3.11.3 | 编辑器（回退） | 迁移期共存，`KbMid` 一行切换；计划后续移除 |
| three | 0.169.0 | 3D 视觉 | 初始页星河、声场地形；懒加载独立 chunk |
| Lenis | 1.3.26 | 平滑滚动 | 初始页/长页滚动体验，独立 chunk |

### 6.2 后端

| 组件 | 实测版本 | 用途 | 选型依据 |
| :--- | :--- | :--- | :--- |
| Python | 3.13.4 | 运行时 | 本地环境既有版本；RAG/LLM 生态完整 |
| FastAPI | 0.141.1 | Web 框架 | Pydantic v2 契约、自动 OpenAPI、SSE 流式友好 |
| Starlette | 1.6.0 | ASGI 基础 | FastAPI 依赖 |
| Uvicorn | 0.52.4 | ASGI 服务器 | 单进程单 worker，配合 systemd |
| Pydantic | 2.13.4 | 数据契约 | 请求/响应模型与校验 |
| httpx | 0.28.1 | HTTP 客户端 | 外部抓取与连通检测 |
| openai | 3.6.0 | LLM/Embedding SDK | DeepSeek 走 OpenAI 兼容协议 |
| LangGraph | 1.2.11 | Agent 编排 | 流式事件、工具调用、checkpoint |
| LangChain / langchain-openai | 1.3.18 / 1.6.0 | LLM 抽象 | LangGraph 运行时依赖 |
| langgraph-checkpoint | 4.2.0 | 会话状态 | Agent 运行状态持久化 |
| GitPython | 3.1.61 | 版本化 | 事实源提交/历史；要求 ≥3.1.53 规避注入风险 |
| pypdf | 7.1.1 | PDF 解析 | 收集归一化进 RAG |
| python-frontmatter / PyYAML | 1.3.0 / 6.0.3 | Frontmatter | Markdown 元数据读写 |
| Typer | 0.27.2 | CLI | 重建索引、性能基线等运维命令 |
| pytest / pytest-cov | 9.1.1 / 7.1.0 | 测试 | 当前基线 274 条用例 |
| sqlite3（标准库） | 3.13 内置 | 数据访问 | 零 ORM 依赖，SQL 直写，迁移可控 |

### 6.3 中间件与存储（非独立服务）

| 能力 | 实现 | 说明 |
| :--- | :--- | :--- |
| 关系型存储 | SQLite（WAL + `synchronous=NORMAL` + `busy_timeout`） | 30 张实体表 + 2 张 FTS5 虚拟表 |
| 全文检索 | SQLite FTS5 + BM25 打分 | 中文分词弱，个人库用 LIKE 计数补足 |
| 向量存储 | `chunks.vector` BLOB + 全量暴力余弦 | 零依赖、可离线；`sqlite_vec` 为占位演进方向 |
| 向量化 | 远程 OpenAI 兼容 embedding / `HashEmbedder` 降级 | 未配 Key 也能跑完整 RAG 链路 |
| 缓存 | 进程内 TTL | 公开统计 60s、工作台 10 分钟、屏蔽词 TTL；无通用查询向量缓存 |
| 限流 | 进程内滑动窗口 | 零依赖；重启清零 |
| 会话 | SQLite `sessions` 表 + 不透明 token | 7 天有效期 |
| 异步任务 | `threading.Thread`（daemon） | 启动增量重建；无 Celery/队列 |
| 日志 | 标准库 logging + JSON Formatter | stdout → journald |
| 流式 | FastAPI StreamingResponse（SSE） | Agent 回答增量输出 |

### 6.4 运行环境与开发工具

| 项 | 版本 / 形态 |
| :--- | :--- |
| 操作系统 | Windows 开发；Linux 生产（systemd + nginx） |
| Node.js / npm | 24.15.0 / 11.12.1（本机） |
| Python 虚拟环境 | `server/.venv`（Python 3.13.4） |
| 前端代理 | Vite `/api` → `127.0.0.1:8765` |
| 桌面壳 | Electron（`electron/main.cjs` + `preload.cjs`，手动启动，未接构建） |
| 版本锁定 | 前端 `package-lock.json` 已提交；后端仅 `requirements.txt` 下限约束（已知风险） |

### 6.5 未采用的技术及原因

| 方案 | 未采用原因 |
| :--- | :--- |
| LanceDB / 外部向量库 | 当前数据量下暴力余弦足够；引入嵌入式向量库会增加二进制依赖与运维面。`sqlite-vec` 作为零服务演进方向预留 |
| PostgreSQL / MySQL | 单机单用户，SQLite WAL 已满足；迁移收益低于复杂度 |
| Redis | 缓存与限流用进程内实现即可；单 worker 下无跨进程共享需求 |
| Celery / RQ / Kafka | 索引重建用 daemon 线程，任务量小；引入队列需额外进程与部署成本 |
| SQLAlchemy / Alembic | 表结构稳定、迁移为手写判缺列；ORM 会遮蔽 SQLite 特性（FTS5、BLOB 向量） |
| Docker / K8s | 单机个人站，systemd + nginx 足够；容器化收益低 |
| TipTap | 选型稿曾列，实际采用 Milkdown（Crepe）；本文以实际为准 |
| DSH 插件 | 上游仍为 developer preview，破坏性变更频繁；当前仅保留连通检测占位 |

---

## 7. 技术栈评估：是否是较好的选型

### 7.1 结论

**整体方向正确，属于「与定位高度匹配」的选型；问题不在选错技术，而在版本滞后与少量技术债。**

- 本地优先、单机、单用户、内容型产品 → 「Vue 3 SPA + FastAPI 单进程 + SQLite + Markdown 事实源」是低成本、可离线、易迁移的组合。
- RAG 与 Agent 采用 Protocol 抽象 + 双轨降级，既能在无 Key 时演示，也保留了替换空间，属于克制的设计。
- 没有为了「看起来先进」引入向量数据库、消息队列、微服务，避免了个人项目常见的过度工程。

### 7.2 匹配点（应保留）

| 决策 | 为什么合适 |
| :--- | :--- |
| Markdown 事实源 + SQLite 派生 | 备份简单、可迁移、可重建；个人知识库最重要的资产是文本本身 |
| FastAPI + Pydantic v2 | 契约清晰、OpenAPI 可生成；SSE 流式实现直接 |
| 单进程单 worker | 与 SQLite 单写者模型一致，避免并发写锁与重建冲突 |
| 零 ORM | 能直接使用 FTS5、BLOB 向量、`json_each` 等 SQLite 特性 |
| 进程内缓存/限流 | 单机场景够用，少一个中间件就少一处故障源 |
| 前端分包 + 3D 懒加载 | three / Milkdown / highlight 独立 chunk，首屏可控 |

### 7.3 风险与短板

| # | 风险 | 证据 | 影响 | 建议 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 前端工具链落后约 3 个大版本 | Vite 5.4 vs 最新 8.4；TS 5.9 vs 7.0；Pinia 2 vs 4；Router 4 vs 5；Vitest 3 vs 5 | 生态兼容、安全补丁、未来升级跨度持续放大 | 按第 8.1 节分阶段升级，先低风险后大版本 |
| 2 | 双编辑器依赖 | `KbMid` 默认 Milkdown，Vditor 回退仍打包 | 包体与维护面翻倍 | 迁移期结束后删除 Vditor 与回退分支 |
| 3 | 向量检索为暴力余弦 | `storage/sqlite_bruteforce.py`；`sqlite_vec` 抛 `NotImplementedError` | 分块数增长后检索延迟线性上升 | 触发条件：chunk > 5k 或检索 P95 > 300ms 时实现 `sqlite-vec` |
| 4 | 后端依赖无锁且版本落后 | `requirements.txt` 只有 `>=`；实测 FastAPI 0.141 vs 最新 0.165、openai 3.6 vs 3.60、LangChain 1.3 vs 1.5 | 安装结果漂移；缺少安全与兼容修复 | 生产机固化 `pip freeze`；后端升级单独立项，不与前端工具链混做 |
| 5 | 迁移无版本号 | `_migrate()` 靠 `PRAGMA table_info` 判缺列 | 复杂变更（改类型/删列/数据迁移）难以追踪 | 保持「只加列」策略；确需破坏性变更时再引入 `schema_version` |
| 6 | 单 worker 是硬约束 | `deploy/boke.service` 写死 `--workers 1` | 无法水平扩展；长任务会占用请求线程 | 当前规模可接受；扩展前先把重建/长任务移出进程 |
| 7 | 运行时设置明文含 Key | `settings.json` 含 `llm_keys` | 备份泄露风险 | 已用权限 600 + 备份提示；后续可接系统密钥环 |

---

## 8. 演进方向

### 8.1 前端工具链升级计划（本次确认纳入）

> 原则：**先补丁/次版本，再构建工具，最后运行时框架**；每阶段独立回归，不一次性跨多个大版本。

| 阶段 | 范围 | 风险 | 验收 |
| :--- | :--- | :--- | :--- |
| P1 低风险补丁 | Vue 3.5.46、markdown-it 14.3.3、DOMPurify 3.5.0、Lenis 1.3.29、Milkdown 7.23.0、@vue/test-utils 2.6.0、@types/node | 低 | `npm run test` + `npm run build` + 浏览器冒烟 |
| P2 构建与测试链 | Vite 5→8、@vitejs/plugin-vue 5→6、Vitest 3→5、jsdom 25→31 | 中 | 分包策略仍生效（three/milkdown/lenis 独立 chunk）；单测全绿 |
| P3 类型链 | TypeScript 5.9→7、vue-tsc 2→3 | 中高 | `vue-tsc --noEmit` 0 错；逐包修类型，不关闭 strict |
| P4 运行时框架 | Pinia 2→4、Vue Router 4→5、vue 3.5.46 | 高 | 路由/偏好持久化/工作台布局回归；浏览器实机走查 |

**门禁命令（每阶段必跑）**：

```bash
cd web
npm run test          # vitest run
npm run build         # vue-tsc --noEmit && vite build
```

后端回归（涉及契约时）：

```bash
cd server
.venv/Scripts/python.exe -m pytest -q
```

**回滚策略**：每阶段单独提交；`package-lock.json` 随提交更新；任一门禁失败即回滚该阶段，不带病进入下一阶段。

### 8.2 其他候选（本次不实施，仅登记）

| 事项 | 状态 | 触发条件 / 说明 |
| :--- | :--- | :--- |
| 移除 Vditor | 待评估 | Milkdown 稳定运行一个版本周期后删除回退依赖与死代码 |
| `sqlite-vec` 向量后端 | 待评估 | chunk > 5k 或检索 P95 > 300ms |
| 后端依赖锁定 / 升级 | 待评估 | 先在生产机固化 `pip freeze`；FastAPI / openai / LangChain 升级单独立项，按契约与 `pytest` 回归 |
| `schema_version` 迁移表 | 待评估 | 出现改类型/删列/数据回填等破坏性变更时 |
| 多 worker / 独立任务进程 | 待评估 | 出现多实例或写并发 > 10/s |
| DSH 插件 | 后置 | 上游 API 稳定后，经 HTTP/MCP 接入 |

### 8.3 技术栈维护规则

1. **文档与实现同源**：技术栈表以 `pip freeze` / `npm ls` 为准，升级后同步更新本文与 `README.md`。
2. **不记录未采用方案为「已用」**：未采用项只能出现在 §6.5，不得写进分层图或模块表。
3. **版本升级必须过门禁**：`test` + `build` + 后端 `pytest`，禁止只改 `package.json`。
4. **新增依赖先问归属**：优先复用既有能力；确需新增时说明「为什么现有方案不够」。

---

## 9. 非功能与安全基线

| 维度 | 现状 |
| :--- | :--- |
| 离线 | 核心 CRUD/检索不依赖网络；LLM/Embedding 不可用时降级 |
| 安全头 | `nosniff`、`SAMEORIGIN`、`no-referrer`、可选 CSP |
| 缓存 | `/api/**` no-store；上传物 7 天；hash 产物 1 年 immutable；页面 no-cache |
| 路径安全 | 数据根内校验 + 环回守卫；外部抓取 SSRF 逐跳校验 |
| 注入防护 | Markdown 受控渲染 + DOMPurify；AI 外部内容按「不可信资料」处理 |
| 写权限 | 作者守卫 + 工具白名单 + `blocked/confirm/auto` 写策略 + 服务端复核 |
| 备份 | 事实源打包 + SQLite `.backup`；日备 7 / 周备 4 |
| 测试 | pytest 281 / vitest 84 / vue-tsc / build 为当前基线 |

---

## 10. 变更记录

| 版本 | 日期 | 变更 |
| :--- | :--- | :--- |
| V2.0 | 2026-11-27 | 以代码实测重写：合并选型稿与现状快照；补充分层架构、模块职责边界、五类数据流、开发/生产部署；技术栈改为实测版本清单；新增选型评估与前端工具链升级计划；明确未采用技术及原因 |
| V1.0 | 2026-09-03 | 现状梳理初版（功能、交互、数据流、安全现状） |
| V1.0（选型稿） | 2026-08-28 | 技术栈确认稿（Vue3 + FastAPI + LanceDB），部分内容未按实际实现落地 |
