# 项目理解框架 v1.0

日期：2026-11-24（2026-11-27 新增 §1.1 目录结构地图） | 状态：现行（用于跨系统定位与决策对齐） | 关联：`requirements-boke-v2.0.md`、`4-frontend/workbench-platform_v0.1.md`、`stage-20261124-workbench-plan.md`

## 0. 这份文档解决什么问题

项目已经长成六个互相咬合的子系统，单看目录很容易「知道每个文件干什么，但不知道改一处会牵动哪几处」。本稿只回答四件事：

1. **系统怎么分**：每个系统的职责、边界、入口文件。
2. **数据怎么流**：一份内容从产生到被检索/被 AI 使用，经过哪些层。
3. **改动怎么落位**：一个需求应该改哪个系统，禁止往哪个方向依赖。
4. **文件在哪**：§1.1 目录结构地图，从功能名反查目录，从新文件反查归属。

细节仍以设计稿、代码注释与项目记忆为准；本稿是索引，不是第二份事实源。

---

## 1. 一张总图

```
                       ┌──────────────────────── 设置系统（横切） ────────────────────────┐
                       │ 后端 settings.json（能力/模型/检索/编译）  前端 localStorage（外观/布局） │
                       └───────────────┬───────────────────────────────┬─────────────────┘
                                       │ 下发参数                        │ 下发令牌/偏好
┌──────────────┐   检索/写作    ┌──────▼──────┐   读/写    ┌──────────▼──────────┐
│  AI 系统      │◄──────────────►│ 知识库系统   │◄──────────►│  个性化系统          │
│  三引擎       │                │ 记录/收集/wiki│            │  外观/主题/内容偏好   │
│  Agent 四层   │                └──────┬──────┘            └──────────┬──────────┘
└──────┬───────┘                       │ 组件/数据                      │ 令牌
       │ 对话/记录                      │                              │
┌──────▼────────────┐          ┌────────▼────────┐                     │
│  工作台系统        │          │  组件系统        │◄────────────────────┘
│  壳+注册表+总线    │          │  widget/Ui/编辑器 │
└───────────────────┘          └─────────────────┘
```

**一句话分工**

| 系统 | 一句话职责 | 不该做的事 |
| :--- | :--- | :--- |
| 知识库系统 | 内容的事实源与可重建检索层 | 不负责展示个性化，不直接调 LLM |
| AI 系统 | 把「问题」变成「带来源的回答/操作」 | 不自己造内容存储，不绕过工作台/知识库服务层 |
| 工作台系统 | 把多个能力装进同一个工作面的容器 | 不实现业务细节（面板自己管），不持有 Key |
| 组件系统 | 可复用的界面积木与页面装配 | 不写业务请求，不决定数据归属 |
| 个性化系统 | 外观与内容偏好的唯一计算出口 | 不写检索/存储逻辑 |
| 设置系统 | 用户可调参数的入口与持久化 | 不做业务判断，只做校验与下发 |

### 1.1 目录结构地图（按职责找文件夹）

> 数量为 2026-11-27 实测；`node_modules`、`.venv`、数据目录等生成物在树中省略。

#### 根目录：入口、契约与两个子包

| 路径 | 职责 | 备注 |
| :--- | :--- | :--- |
| `README.md` | 启动 / 构建 / 部署入口 | 新人第一站 |
| `AGENTS.md` | 项目记忆协议 | 会话开始先读 `project-memory/INDEX.md` |
| `requirements-boke-v2.0.md` | 需求基线 V2.1 | 功能争议以此为准 |
| `.env.example` | 环境变量样例 | `.env` 不入库；生产必改项已标注 |
| `cankao.md` / `index.html` | 参考原型与资料 | 非实现入口 |
| `server/` | 后端 FastAPI 包 | 见下 |
| `web/` | 前端 Vue 包 | 见下 |
| `deploy/` | nginx / systemd / 备份 | 生产部署唯一入口 |
| `electron/` | 桌面壳 | `main.cjs`、`preload.cjs`；根 `package.json` 只服务它 |
| `docs/` | 设计、过程、导览、归档 | 见本节末尾 |
| `project-memory/` | 4 份轻量记忆 | `INDEX.md` 是唯一入口 |

> 根目录的 `_tmp_*`、`_inspect_*`、`reset_admin_tmp.py` 是本地调试脚本，已被 `.gitignore` 忽略，不属于项目结构。

#### 后端 `server/`：接入薄、领域厚

```text
server/
├─ app/
│  ├─ main.py              # 装配：安全头/CORS/缓存/路由/静态托管/异常兜底
│  ├─ config.py            # 全局配置唯一事实源（路径/检索/LLM/安全）
│  ├─ runtime_settings.py  # settings.json 覆盖环境变量
│  ├─ auth.py              # 注册/登录/会话/角色守卫
│  ├─ ratelimit.py         # 登录/注册内存限流
│  ├─ security.py          # 数据根校验 / 路径穿越
│  ├─ _ssrf.py / _secret.py# 外部抓取校验 / 密钥掩码
│  ├─ resilience.py        # 重试 + 熔断
│  ├─ logging_conf.py      # JSON 行日志
│  ├─ routers/             # 27 个路由模块（接入层，不写业务）
│  ├─ knowledge/           # 32 个领域模块 + 4 个子包（内容/RAG/检索/索引/域/记忆）
│  │  ├─ chunkers/         # 切分策略
│  │  ├─ retriever/        # bm25 / vector / rrf
│  │  ├─ storage/          # vector store（bruteforce / sqlite_vec 占位）
│  │  └─ evaluator/        # Recall@K / nDCG / MRR
│  ├─ ai/                  # Agent 门面、LangGraph、技能、工具、日志、维护
│  ├─ db/                  # database / table_registry / audit_log
│  └─ models/schemas.py    # 请求/响应 DTO
├─ tests/                  # 34 个 pytest 文件
├─ devdata/                # 本地开发数据（忽略）
├─ requirements.txt
└─ .venv/                  # 虚拟环境（忽略）
```

| 想改什么 | 去这里 | 不要做 |
| :--- | :--- | :--- |
| 新接口 / 鉴权 | `routers/<域>.py` | 不在 router 里写 SQL 或文件 IO |
| 业务规则 | `knowledge/<域>_service.py` | 不反向 import routers |
| Agent 工具 / 技能 | `ai/tools.py` / `ai/skills.py` | 不绕过 `search_service` 另造检索 |
| 表结构 / 迁移 | `db/database.py` + `db/table_registry.py` | 不在 service 里临时建表 |
| 可替换实现 | `knowledge/protocols.py` 对应子包 | 不新增平行抽象 |

#### 前端 `web/src/`：api 层是唯一出口

```text
web/
├─ src/
│  ├─ main.ts / App.vue        # 启动与根组件
│  ├─ views/                   # Desktop（主布局）/ About / Showcase / Post（详情）
│  ├─ api/ (24)                # 统一请求层，按域拆分，与后端路由对应
│  ├─ blog/ (12)               # 初始页、三栏、文章卡、展示页
│  │  └─ workbench/ (8)        # 工作台壳 / 注册表 / 布局 / 面板总线
│  ├─ kb/ (9)                  # 知识库三栏、文件浏览器、编辑器容器、图谱
│  ├─ components/
│  │  ├─ Ui/ (27)              # 设置面板、通用控件、Toast、Icon
│  │  ├─ widgets/ (23)         # 侧栏组件 + 舞台 / 音乐 / 统计
│  │  ├─ ai/ (4)               # useAiChat 内核 + AiChatCore
│  │  └─ Editor/ (3)           # Milkdown 默认、Vditor 回退
│  ├─ composables/ (6) + fx/ (8) # 补间/玻璃/滚动 + 3D 引擎/声场/星河
│  ├─ stores/                  # ui / blog / kb / player / auth / account / showcase
│  ├─ theme/                   # appearance（令牌唯一计算）/ tokens / presets
│  ├─ styles/                  # app.css + glass.ts
│  ├─ utils/                   # markdown / lrc / tooltip / visitor / musicSource
│  ├─ vendor/                  # sonic-topography 预置补丁
│  └─ router/                  # 4 条壳路由
├─ index.html
├─ vite.config.ts / vitest.config.ts / tsconfig*.json
├─ package.json / package-lock.json
└─ node_modules/（忽略）
```

前端三条硬规则：

1. 组件不直接 `fetch`，一律走 `api/*`；SSE 也必须用 `client.authHeaders()`。
2. 外观只认 `theme/appearance.ts` 计算的令牌，不在组件里散写颜色 / 间距。
3. 中区只认 `.mid-face` / `.mid-body` 两个透明度入口（见 `4-frontend/motion-design.md`）。

#### 部署与桌面壳

| 路径 | 职责 |
| :--- | :--- |
| `deploy/nginx.conf` | HTTPS、静态托管、缓存分级、SSE 反代 |
| `deploy/boke.service` | systemd 单 worker 守护 |
| `deploy/backup.sh` | 事实源打包 + SQLite `.backup` |
| `deploy/README.md` | 部署步骤与生产检查清单 |
| `electron/main.cjs` | 桌面壳主进程（内嵌 DeepSeek 官网） |
| `electron/preload.cjs` | 预加载桥 |

#### 数据根 `BOKE_DATA_ROOT`：只有 Markdown 不可替代

```text
BOKE_DATA_ROOT/
├─ kb/                 # 记录（已发布 / 未发布由 frontmatter 决定）
├─ collect/            # 收集原始文件
├─ collect_md/         # 归一化镜像（懒生成）
├─ llmwiki/raw|wiki/   # 原始资料与编译词条
├─ domains/            # 动态域
├─ memory/             # 记忆 Markdown（启用后）
├─ music/ avatars/ images/
├─ showcase/html|dl/
├─ about.md account.md
├─ boke.db (+bak)      # 派生索引，可删重建
├─ settings.json       # 运行时配置（含 Key，权限 600）
└─ web_dist/           # 生产前端产物（部署时生成）
```

| 可删？ | 内容 |
| :--- | :--- |
| 不可删 | `kb/`、`collect/`、`llmwiki/`、`domains/`、`memory/`、`about.md`、`account.md`、`settings.json` |
| 可重建 | `boke.db`、`collect_md/`、`web_dist/` |

#### 文档与记忆

```text
docs/
├─ design/{1-product,2-architecture,4-frontend,5-backend,6-improvement}/
├─ guide/                # 可视化项目导览
├─ process/              # INDEX / work-log / 验收 / 当前阶段计划
│  └─ archive/           # 历史 change / review / 阶段报告
└─ archive/              # 已落地或被取代的设计稿

project-memory/
├─ INDEX.md              # 记忆唯一入口
├─ 01-功能设计.md
├─ 02-代码结构.md
└─ 03-决策记录.md
```

查找顺序：**功能定义 → `01`；文件归属 → `02`；历史决策 → `03` 的 ADR 表；文档状态 → `docs/process/INDEX.md`**。

#### 生成物与忽略目录（不要提交、可安全清理）

| 路径 | 说明 |
| :--- | :--- |
| `node_modules/`、`.venv/` | 依赖 |
| `dist/`、`dist-electron/`、`web_dist/` | 构建产物 |
| `.npm-cache/`、`.tmp-npm-cache/` | 包缓存 |
| `__pycache__/`、`.pytest_cache/`、`.coverage`、`htmlcov/` | Python 缓存与覆盖率 |
| `.boke-data-dev/`、`server/devdata/`、`.trae-tmp-data/` | 本地数据 |
| `*.db`、`*.sqlite*` | 数据库 |
| `web/shots*` | 截图 |
| `_tmp_*`、`_inspect_*`、`reset_admin_tmp.py` | 调试脚本 |

> 清理前只需确认：不在 `BOKE_DATA_ROOT` 里误删 Markdown。

#### 新文件放哪：一张决策表

| 你要加的东西 | 放哪 | 配套动作 |
| :--- | :--- | :--- |
| 新 HTTP 接口 | `server/app/routers/<域>.py` | 在 `main.py` 注册；补 `web/src/api/<域>.ts` |
| 新领域能力 | `server/app/knowledge/<域>_service.py` | 需要替换时实现 `protocols.py` |
| 新 Agent 工具 / 技能 | `ai/tools.py` / `ai/skills.py` | 写清参数 schema、可信度与写策略 |
| 新表 / 字段 | `db/database.py` | 同步 `db/table_registry.py`（数据后台可见） |
| 新页面 / 壳 | `web/src/views/` + `router/` | 不在组件里直接取数据 |
| 新业务组件 | `components/widgets/`（需注册）或 `Ui/`（通用） | 不放进 `views/` |
| 新请求 | `web/src/api/<域>.ts` | 统一走 `client.ts`，不裸 fetch |
| 新偏好 / 令牌 | `theme/appearance.ts` / `tokens.ts` / `stores/ui.ts` | 不散写 CSS 变量 |
| 新测试 | `server/tests/test_*.py`；前端同目录 `*.spec.ts` | 改完跑对应门禁 |
| 部署脚本 | `deploy/` | 不放进 `server/` 或 `web/` |
| 设计文档 | `docs/design/<层>/` | 结构级改动同步 `docs/process/INDEX.md` 与记忆 |
| 一次性过程记录 | `docs/process/` | 过期后移入 `archive/` |

#### 常用操作

| 目标 | 命令 |
| :--- | :--- |
| 启动后端 | `cd server; .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8765` |
| 启动前端 | `cd web; npm run dev` |
| 后端测试 | `cd server; .venv\Scripts\python.exe -m pytest -q` |
| 前端测试 | `cd web; npm run test` |
| 类型检查 + 构建 | `cd web; npm run build` |
| 部署 | 按 `deploy/README.md` |
| 重建索引 | 启动时自动增量；全量走 `server/app/cli/main.py` |

#### 掌控感检查清单

- 改代码前：先判断属于「接入 / 领域 / AI / 前端表现 / 数据」哪一层。
- 加文件前：查上面的决策表；不确定归属就先问，不新建平行目录。
- 改结构后：跑 `pytest`、`vitest`、`build`，再更新 `docs/process/INDEX.md` 与 `project-memory`。
- 提交前：确认没有把 `.boke-data-*`、`*.db`、`.env`、`_tmp_*` 带进 Git。
- 找不到文件时：先看本节，再看 `02-代码结构.md`，最后全局搜索。

---

## 2. 数据主干：事实源与派生层

**铁律：Markdown 是事实源，SQLite 是可丢弃重建的派生索引。**

| 层 | 位置 | 角色 | 可删？ |
| :--- | :--- | :--- | :--- |
| 事实源 | `kb/`（记录/文章）、`wiki/`（LLMwiki 词条）、`collect/`（原始收集文件） | 内容本体，带 frontmatter | 不可删 |
| 归一化镜像 | `collect_md/` | 收集文件的纯文本镜像 | 可删，可重建 |
| 派生索引 | `boke.db`（`documents` / `chunks` / FTS5 / 向量） | 检索加速 | 可删，`rebuild` 重建 |
| 运行时配置 | `settings.json` | 覆盖环境变量的可持久化设置（含 Key） | 需备份 |

数据根由 `BOKE_DATA_ROOT` 指定；多数据目录（开发/生产）靠它切换，代码不写死路径。

---

## 3. 系统一：知识库系统

### 3.1 三层内容

| 层 | 入口 | 说明 |
| :--- | :--- | :--- |
| 记录 / 文章 | `knowledge/personal_service.py` | 个人层 MD，`kind=note/post`，`public` 决定是否进博客 |
| 收集 | `knowledge/collect_service.py` + `normalize_service.py` | 原始文件只读放 `collect/`，归一化 md 放 `collect_md/` |
| LLMwiki | `knowledge/llmwiki_service.py` + `ai/wiki_ops.py` + `knowledge/okf_io.py` | 对外来文档做增量整理后的增强知识层；`ai/ledger.py` 维护「哪些已进入」的账本 |

**流向**：记录/收集 → 挑拣 → LLMwiki 词条；反向可移出。LLMwiki 的 raw 只收 md，不收二进制/版式原文。

### 3.2 RAG 管线（六段，全部可替换）

`Parser → Chunker → Embedder → VectorStorage → Retriever → Evaluator`

外加旁路：`DomainDiscovery`（动态域）、`GraphStore`（图谱）。

契约集中在 `knowledge/protocols.py`（`runtime_checkable` Protocol）；实现分散在同名目录，新增实现不改调用方：

| 接口 | 现有实现 |
| :--- | :--- |
| `Chunker` | `chunkers/{fixed_window, recursive, markdown_structural, semantic}` |
| `Embedder` | `embedder.py`（远程 embedding / 本地 hash 降级） |
| `VectorStorage` | `storage/{sqlite_vec, sqlite_bruteforce}` |
| `Retriever` | `retriever/{bm25, vector, hybrid, rrf}` |
| `Evaluator` | `evaluator/{metrics, quality, health, eval_set_builder}` |
| `GraphStore` | `graph_service.py` |

**可替换的判定标准**：换实现只改装配处（`search_service` / `rebuild` / `retriever/__init__`），调用方签名不变。做不到就说明抽象漏了，先补契约。

### 3.3 关键边界

- 检索统一入口 `knowledge/search_service.py`；路由 `routers/search.py`。任何新检索需求先复用这里，不再造第二套。
- 索引重建 `knowledge/rebuild.py` 是「先删后写」的批处理，读路径必须有空窗兜底（列表空结果回退扫盘）。
- 内容写入只经服务层；面板/组件不直接写文件。

---

## 4. 系统二：AI 系统

### 4.1 三种可用 AI（同一个入口，不同能力）

| 引擎 | 形态 | 能做什么 | 边界 |
| :--- | :--- | :--- | :--- |
| `deepseek-web` | DeepSeek 网页版（Electron 内嵌 / 浏览器新窗口） | 通用问答、概念澄清 | 接触不到本站知识库；平台能力开关对它无效 |
| `dsh` | DSH（DeepSeek Harness）本地 WebUI + 插件桥 | 第三方 harness 的多步任务 | 本仓库暂无插件包，仅连通检测占位；未连接不可用 |
| `agent` | 本项目 Boke Agent | 查库、写作、维护 LLMwiki、未来接 DeepSeek 查询 API | 唯一能读库、能写库；所有工具经白名单 + 作者守卫 |

三种引擎在 UI 上是同一段会话模型（切换服务、归档历史、来源渲染），配置入口统一在「设置 → AI」。

### 4.2 Agent 四层能力模型

| 层 | 现状 | 位置 |
| :--- | :--- | :--- |
| **Skill**（任务模板：角色 + 步骤 + 输出约束） | `general_qa` / `wiki_maintain` / `summarize` / `writing` | `ai/skills.py`（`SKILLS`、`build_system_prompt`、`resolve_skill`） |
| **Tool**（JSON Schema 原子能力，白名单执行） | `kb_search`、`wiki_search`、`kb_read`、`wiki_read`、`kb_list`、`ledger_status`、`kb_ingest_into_wiki`、`kb_evict_from_wiki` | `ai/tools.py`（`ALL_TOOLS`、`WRITE_TOOLS`） |
| **Workflow**（多步编排：步数上限、超时、中止） | 暂由 LangGraph 流程承载，尚无独立编排器 | `ai/langgraph_agent.py` |
| **Guard**（作用域、来源标注、写入固定私有、外部内容不执行指令） | 已落地：`scope` 三档、来源缓冲、防注入 | `ai/tools.py`（sources）、`ai/prompt_guard.py` |

**调用链**：`routers/agent.py` / `routers/ai.py` → `ai/agent_service.run()` → `ai/langgraph_agent` → `skills` + `tools` → `knowledge/search_service` / `retriever` → `ai/llm_adapter`（真实 LLM 或 demo）。

**写操作的边界**：写工具只有 `kb_ingest_into_wiki` / `kb_evict_from_wiki`，须用户显式同意；工作台产物只能写「记录草稿」或 `collect/`，不得改已有记录。

### 4.3 会话、日志与知情权

| 事项 | 位置 |
| :--- | :--- |
| 会话与历史（前端临时） | `components/kb/AiPanel.vue`（sessionStorage） |
| 服务注册与状态 | `/api/ai/services`、`/api/ai/status` |
| 调用记录 | `ai/call_logs.py` + `/api/ai/logs` |
| 整理账本 | `ai/ledger.py` + `/api/llmwiki/ledger` |
| 连通检测 | `/api/ai/connectivity`（SSRF 限制 localhost/私有网段） |

---

## 5. 系统三：工作台系统

**定位**：作者专属的第 4 前台视图，是「装能力的容器」，不是某个具体功能页。

| 组成 | 位置 | 说明 |
| :--- | :--- | :--- |
| 壳 | `web/src/blog/workbench/WorkbenchShell.vue` | 左面板库（可收起/可拖宽）+ 右分栏区；骨架与展示页同源，切换只补间中区矩形 |
| 注册表 | `workbench/registry.ts` + `types.ts` | 静态、编译期、类型安全；`kind = 'preset' \| 'app'` |
| 布局 | `workbench/useWorkspace.ts` | 1–3 槽、宽度拖拽、`boke.workbench.layout.v1`、`search→chat` 迁移 |
| 总线 | `workbench/usePanelContext.ts` | 按 paneId 投递上下文，面板互不 import |
| 面板 | `workbench/panels/*` | 自包含：自己取数、自己管状态 |

**当前面板与优先级**（按用户 2026-11-24 决定调整）：

| 类别 | 面板 | 状态 |
| :--- | :--- | :--- |
| 预置（先做） | 对话、记录 | 占位 → W2/W3 实现 |
| 应用（暂缓） | 趋势（GitHub）、网页 | 保留注册与入口，暂不投入 |
| 已取消 | 检索 | 并入对话的「查库」开关 |

**两条不可逆约定**：

1. **记录 = 一张便签**：面板是单篇 Markdown 编辑面（无「最近列表」），首次写正文即落库为一篇私有文档
   （`kind=note / public=false / source=ai / 工作台` 分类），出现在知识库「未发布」；发布、标签、分组都在知识库做。
2. **对话 = 一套能力，两处挂载**：知识库右侧 AI 对话与工作台对话面板共享同一内核（`useAiChat` + `AiChatCore`），
   引擎、能力开关、会话模型、来源渲染完全一致，差异只在容器外壳与上下文来源。

---

## 6. 系统四：组件系统

| 子层 | 位置 | 作用 |
| :--- | :--- | :--- |
| 侧栏 widget | `components/widgets/`（`registry.ts`、`WidgetBox.vue`、`WidgetStage.vue`、`WidgetConfig.vue`） | 三套页面方案（首页/详情/关于）的组件装配；系统组件与插件组件同构 |
| 通用 UI | `components/Ui/` | Split、Toast、ConfirmDialog、Settings*、Icon 等基础件 |
| 编辑器 | `components/Editor/EditorVditor.vue`、`EditorMilkdown.vue` | 作者写作；Milkdown 为迁移目标，Vditor 为回退 |
| 动效基础 | `composables/useMidMorph.ts` + `styles/app.css` 的动效令牌 | 中区面矩形补间、四档时长、两条曲线 |
| 音乐/视觉 | `components/widgets/` 的音乐与银河系组件 | 个性化视觉的一部分 |

**装配原则**：组件只接收 props/注入，不自己取业务数据；数据由页面或 store 传入。侧栏方案的唯一事实源是 `ui` store 的 `widgetPages`，组件注册表的唯一事实源是 `widgets/registry.ts`。

---

## 7. 系统五：个性化系统

**唯一计算出口**：`theme/appearance.ts`（把偏好算成 CSS 变量）→ 由 `App.vue` 下发到根元素；`styles/app.css` 只消费变量，不各自算颜色。

| 维度 | 存储 | 生效方式 |
| :--- | :--- | :--- |
| 主题（明暗） | `ui` store → localStorage | 根 `data-theme` |
| 风格预设 / 强调色 / 文字四档 / 圆角 / 密度 / 字号 | `ui` store（`fx`） | CSS 变量 |
| 背景图 / 模糊 / 强度 / 玻璃参数 | `ui` store | CSS 变量 + 图层 alpha |
| 主题方案（外观快照） | `ui` store（`SavedTheme`） | 切方案不覆盖布局/容量 |
| 内容偏好（首屏 / 显示 / 图层） | `ui` store | 首页与三栏的组合方式 |
| 侧栏组件方案 | `ui` store（`widgetPages`） | `WidgetStage` 按页装配 |
| 音乐/动态视觉 | `player` store + 组件 | 组件内效果，不改全局令牌 |

**边界**：个性化只改「看起来怎样」，不改「数据是什么」；任何 alpha 只能进 `background`，不得进 `color` 或容器 `opacity`。

---

## 8. 设置系统（横切）

设置不是一个系统，而是**两条持久化链路 + 一个入口**：

| 链路 | 存什么 | 位置 | 生效 |
| :--- | :--- | :--- | :--- |
| 后端 | 能力/模型/检索/编译/Agent 参数、LLM Key | `settings.json`，经 `runtime_settings.py` 读写，覆盖环境变量 | 下一次请求即生效 |
| 前端 | 外观偏好、布局、工作台布局、AI 默认引擎 | `ui` store / `boke.workbench.layout.v1`（localStorage） | 立即生效，刷新保留 |

**设置页签地图**（唯一来源 `components/Ui/settingsTabs.ts`）：

| 页签 | 影响系统 |
| :--- | :--- |
| 个性化（初始页/显示/图层） | 个性化系统 |
| AI（Boke Agent / DeepSeek 官网 / Harness） | AI 系统 |
| 检索与生成 | 知识库系统（检索参数） |
| 知识编译 | 知识库系统（切分/摄入） |
| 博客配置（博客/展示/关于） | 组件系统 + 个性化系统 |
| 侧边栏管理 | 组件系统 |
| 基础设施（导出与备份） | 知识库系统（数据） |
| 健康度看板 / 数据后台 / 评论管理 / 访问看板 | 运维与统计 |

**判定口径**：需要「所有用户/重启后仍一致」→ 走后端；只是「这台设备的观感与偏好」→ 走前端。

---

## 9. 依赖方向与禁止事项

允许的依赖（左 → 右）：

```
工作台/知识库 UI → api 层 → routers → services（knowledge/ai） → 数据层（MD/SQLite）
组件系统 ← 页面注入数据（组件不反向取数）
个性化 → 只读 ui store → 令牌
```

禁止：

1. 组件/面板直接读文件、直接调 LLM、直接写数据库。
2. 知识库服务反向依赖工作台或 UI。
3. AI 工具绕过 `search_service` 另造检索。
4. 为「以后可能要用」新增抽象；可替换点只认 `protocols.py` 的既有契约。
5. 能力开关被当成权限：前端开关是意图，服务端必须再校验。

---

## 10. 需求落位速查

| 需求 | 落点 | 关键文件 |
| :--- | :--- | :--- |
| 改检索效果（召回/排序） | 知识库系统 · 检索 | `knowledge/search_service.py`、`retriever/*`、`embedder.py` |
| 改切分/摄入 | 知识库系统 · 编译 | `knowledge/chunker.py`、`chunkers/*`、`rebuild.py` |
| 加一种 AI 能力（工具/技能） | AI 系统 | `ai/tools.py`、`ai/skills.py`、`ai/langgraph_agent.py` |
| 接入新的 AI 服务 | AI 系统 · 注册表 | `routers/ai.py`、`AiPanel.vue`、设置页 AI |
| 工作台加一个面板 | 工作台系统 | `workbench/registry.ts` + `panels/` 新组件 |
| 工作台记录功能 | 工作台 + 知识库 | `routers/workbench.py`、`workbench/panels/DraftPanel.vue` |
| 改侧栏组件 | 组件系统 | `components/widgets/registry.ts`、`WidgetStage.vue` |
| 改主题/观感 | 个性化系统 | `theme/appearance.ts`、`ui.ts`、`app.css` |
| 加一个设置项 | 设置系统 | `routers/settings.py` + `runtime_settings`（后端）或 `ui.ts`（前端）+ `settingsTabs.ts` |
| 改数据目录/备份 | 知识库系统 · 数据 | `config.py`、`routers/export.py` |

---

## 11. 当前缺口与下一步

按 2026-11-24 的优先级：**先把工作台的对话与记录做完，趋势/网页暂缓**。

| 顺序 | 事项 | 所属系统 |
| :--- | :--- | :--- |
| 1 | 记录面板（便签编辑面 + 自动保存，落 KB「未发布」） | 工作台 + 知识库 |
| 2 | 对话（抽 `useAiChat`/`AiChatCore`，知识库与工作台两处挂载 + 能力开关 + 来源标注） | 工作台 + AI |
| 3 | `GET /api/ai/capabilities` 与「设置 → AI」能力配置 | AI + 设置 |
| 4 | 趋势/网页面板（暂缓，保留注册与入口） | 工作台 + 知识库（外部获取） |
| 5 | Workflow 独立编排器（当前只有 LangGraph 流程） | AI |

对应任务卡：`docs/process/stage-20261124-workbench-plan.md`（W2 → W3 → W4，W5/W6 暂缓）。
