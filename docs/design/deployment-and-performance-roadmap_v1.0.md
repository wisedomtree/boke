# 部署与性能改进路线图 v1.0

> ⚠️ **历史路线图（部分已实施）**：缓存分级、`set_many()` 单次落盘、`/api/health` 扩展、nginx/systemd/备份脚本均已落地。
> 现行部署拓扑与约束以 [2-architecture/system-architecture_v2.0.md](2-architecture/system-architecture_v2.0.md) §5 为准；本文仅保留性能演进思路。

> 状态：历史（草稿，部分已实施）　适用版本：boke 0.1　编写日期：2026-09-12
> 定位：面向「从本地单机 → 公网服务器」的部署形态与性能演进路线。
> 关系：本文不重复产品/架构设计，只回答「怎么部署、瓶颈在哪、按什么顺序改」。

---

## 1. 现状盘点（事实，非推测）

### 1.1 进程与端口

| 项 | 现状 | 证据 |
| :--- | :--- | :--- |
| 后端 | FastAPI + Uvicorn 单进程，默认 `127.0.0.1:8765` | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L52-L53) |
| 前端 | Vite 构建产物，挂 `web_dist` 目录 | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L48-L49) |
| 静态托管 | 若 `web_dist` 存在则 FastAPI 自挂 `/`（SPA html 模式） | [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L106-L108) |
| 上传静态 | `/api/static`（头像）、`/api/images`（编辑器图片） | [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L89-L92) |
| 桌面壳 | Electron 壳（`electron/main.cjs`）仅本地用 | 项目根 `electron/` |

**关键事实**：前端产物目录 `web_dist` 位于**数据根之下**（`$BOKE_DATA_ROOT/web_dist`），不在仓库内。部署时必须显式构建并拷贝到该位置，否则 `/` 不会挂载、只剩 API。

### 1.2 数据与状态

| 项 | 现状 | 证据 |
| :--- | :--- | :--- |
| 数据根 | `BOKE_DATA_ROOT`，默认 `~/BokeData` | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L9) |
| 事实源 | Markdown 文件（kb / collect / llmwiki / account.md / about.md） | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L30-L46) |
| 派生索引 | SQLite `boke.db`（**可重建**） | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L46-L47) |
| 数据库 | SQLite，WAL + `synchronous=NORMAL` + `busy_timeout=5000` | [database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L165-L172) |
| 表数量 | 14 张（12 实体 + 2 张 FTS5 虚拟表） | [database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L10-L162) |
| 迁移 | 手写 `_migrate()`：`PRAGMA table_info` 判缺列 → `ALTER TABLE ADD COLUMN`，**无版本号表** | [database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L201-L228) |
| 外键 | `PRAGMA foreign_keys=ON` 已开，但 **schema 中无任何 `FOREIGN KEY` 声明**（开关空转） | [database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L170) |
| 鉴权 | 不透明 token + `sessions` 表（7 天），`Authorization: Bearer` | [auth.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/auth.py#L30-L33) |

**"事实源 = Markdown、SQLite 可重建"是部署上的最大红利**：备份只需备份 Markdown 树 + 凭据；`boke.db` 丢了可以重建。

### 1.3 与"联网部署"直接冲突的现有默认值

| # | 默认值 | 位置 | 联网时的后果 |
| :--- | :--- | :--- | :--- |
| 1 | `allow_origins=["*"]` | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L54-L57) | 任意站点可调用 API（凭据走 header，风险可控但应收敛） |
| 2 | 所有响应 `Cache-Control: no-store` | [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L50-L61) | **静态资源也无法缓存**，nginx/浏览器缓存全部失效 |
| 3 | `fs_external_allowed=False` | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L86-L88) | 非回环访问时 `ingest-folder` / `open-folder` 一律 403 |
| 4 | `git_enabled=False`、`agent_allow_write=False` | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L96-L110) | 需按部署策略显式开启 |
| 5 | 除登录外**无限流** | [auth.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/auth.py#L36-L51) | 公网下 API 可被刷 |
| 6 | `rebuild_on_startup=True` | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L93) | 多 worker 部署时会**多进程同时重建**，必须限制为单 worker 或改为独立任务 |

---

## 2. 部署形态建议

### 2.1 目标拓扑（单机服务器）

```
浏览器
  │ HTTPS
  ▼
nginx  ──┬── /            → 静态文件 $BOKE_DATA_ROOT/web_dist（SPA fallback → index.html）
         ├── /assets/     → 静态文件，强缓存 immutable（带 hash 文件名）
         ├── /api/static/ → 用户上传（长缓存 + 版本查询串）
         └── /api/        → 反代 127.0.0.1:8765（uvicorn，仅监听回环）
```

要点：

1. **uvicorn 只监听 `127.0.0.1`**，由 nginx 对外；不要直接把 uvicorn 暴露公网。
2. **nginx 承担静态与压缩**，不依赖 FastAPI 的 `StaticFiles`（后者在 `no-store` 中间件下无法缓存）。
3. **SPA fallback**：`try_files $uri $uri/ /index.html`，否则刷新 `/post/xxx` 会 404。
4. **进程模型**：`BOKE_REBUILD_ON_STARTUP=0` + 单 worker（SQLite 单写者 + 后台重建线程），或改造成「独立重建任务 + 多 worker 只读」。

### 2.2 必须修改的配置（P0）

- nginx 层覆盖缓存头：`/assets/` 用 `expires 1y; add_header Cache-Control "public, immutable"`；`index.html` 用 `no-cache`。
- **同时修正后端 `no-store`**：改为按路径分级——`/api/**`（动态数据）保持 `no-store`；上传静态资源改为 `public, max-age` + `ETag`。
- `BOKE_ALLOW_ORIGINS` 收敛为真实域名（启动时已有告警，见 [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L64-L72)）。
- 关闭 `/api/docs`（当前固定在 [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L46-L47)，生产应可关）。
- 补充 CSP 的 `connect-src`/`img-src`（当前 CSP 仅在 `xss_sanitize_html` 下启用，且只允许 `'self'`）。

### 2.3 进程守护与灰度

- systemd unit（或 Docker Compose）托管 uvicorn；`Restart=always`。
- 日志走 stdout，由 journald / docker 收集（当前已是结构化 JSON 行日志，见 [logging_conf.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/logging_conf.py#L18-L35)）。
- 健康检查复用 `/api/health`（[main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L95-L97)），但建议扩展为「DB 可写 + 索引状态」两项。

---

## 3. 缓存策略（分层）

| 层 | 对象 | 现状 | 建议 |
| :--- | :--- | :--- | :--- |
| 浏览器 | JS/CSS/字体 | 全部 `no-store`，无缓存 | 带 hash 文件名 → `immutable, max-age=31536000` |
| 浏览器 | `index.html` | `no-store` | `no-cache`（可协商缓存，保证发版即时生效） |
| 浏览器 | 上传图片/头像 | `no-store` | `public, max-age=604800` + 查询串版本号 |
| CDN/nginx | 静态资源 | 无 | gzip + brotli 预压缩；`open_file_cache` |
| 应用进程 | 聚合读（见下） | **完全无缓存**（无 redis / 无 lru_cache / 无 TTL） | 进程内 TTL 缓存（单机够用） |
| 应用进程 | 查询向量 | 每次请求重算 embedding | 查询文本 → 向量 短 TTL 缓存 |
| 数据库 | 重复聚合查询 | 每次重算 | 见第 5 节 |

**明确的「可缓存但未缓存」清单**：

| 目标 | 位置 | 说明 |
| :--- | :--- | :--- |
| 评测健康度聚合 | [health.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/evaluator/health.py#L12-L69) | 多次 count + manifest 两次 count |
| 博客元信息 | [blog.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/blog.py#L49-L68) | 全量扫描后 Python 聚合 |
| 展示页清单 | [showcase.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/showcase.py#L46-L53) | 每次读盘 + `json.loads` |
| 音乐列表 | [music.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/music.py#L154-L167) | 全表查询 |

**反向问题（写入放大）**：`runtime_settings.set()` 每次重读并整体重写 `settings.json`，而设置的 PUT 接口一次调用会触发 9~11 次 `set()`——一次保存 = 9~11 次全量读写文件。位置：[runtime_settings.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/runtime_settings.py#L111-L116) + [settings.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/settings.py#L45-L53)。修法：新增 `set_many()` 一次写盘。

**注意事项**：`runtime_settings` 读路径已是内存读（`get()` 不走文件），不必改造；缓存要加在**读多写少**的聚合接口上，并对写操作做失效。

---

## 4. 资源加载（前端侧）

### 4.1 打包现状与问题

| 问题 | 证据 | 影响 |
| :--- | :--- | :--- |
| 两套编辑器共存（Milkdown + Vditor） | [package.json](file:///g:/.A-progect-File/traecode/project/boke0.1/web/package.json#L14-L20) | 安装与构建体积大；虽已按引擎异步加载（[KbMid.vue](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/kb/KbMid.vue#L20-L23)），但分包规则未覆盖 |
| `manualChunks` 只拆了 4 类 | [vite.config.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/vite.config.ts#L26-L31) | milkdown/vditor/lenis 未单独成 chunk，缓存命中差 |
| Desktop 同步引入全部视图与 widget | [Desktop.vue](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/views/Desktop.vue#L7-L13)、[registry.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/components/widgets/registry.ts#L4-L12) | 9 个 widget + 播放器全进首屏 chunk |
| 无 gzip/brotli、无 bundle 分析 | [vite.config.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/vite.config.ts#L18-L34) | 传输体积无压缩；改动收益无法量化 |
| hljs 全量主题 CSS 同步引入 | [main.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/main.ts#L5-L7) | 首屏阻塞 |
| 无 `preload/prefetch` | `web/index.html` 12 行 | 关键请求无法提前发起 |

### 4.2 外部资源

- **iframe**：展示页 iframe 缺 `loading="lazy"` 与 `sandbox`（[BlogShowcase.vue](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/blog/BlogShowcase.vue#L52-L53)）。加 `lazy` 免非当前项加载；加 `sandbox` 是安全兜底（注意会限制站内 HTML 脚本，需先确认展示页是否依赖脚本）。
- **音乐**：已按曲设置 `src`，非全量预加载（[player.ts](file:///g:/.A-progect-File/traecode/project/boke0.1/web/src/stores/player.ts#L53-L81)）——无需改造，可补 `preload="metadata"` 提升切歌体验。
- **图片**：无统一懒加载策略（未发现 `loading="lazy"`）。建议对博客卡片封面统一加。

---

## 5. 查询与索引（后端侧）

### 5.1 索引缺口（最高性价比）

- **`documents` 表无任何二级索引**（[database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L11-L27)），而它是个人层关键字检索（LIKE）与博客过滤的主表。
- 建议补：`documents(public)`、`documents(category)`、`documents(updated_at DESC)`、`documents(kind)`。
- 其他缺失：`graph_edges.to_id`、`llmwiki_docs.status`、`sessions.expires_at`、`chunks.kind`、`ai_call_logs.service`。
- 顺带决策：**是否补 `FOREIGN KEY` 声明**。当前仅开了 PRAGMA 却无约束，属"假开启"；补约束需先清理历史脏数据（删文档后的孤儿 chunks）。

### 5.2 N+1 与全表扫描

| 问题 | 位置 | 建议 |
| :--- | :--- | :--- |
| 个人层 BM25 按 token 循环查库（每个 token 一次全表 LIKE） | [search_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/search_service.py#L27-L50) | 合并为一次 SQL / 走 FTS5 |
| 检索结果循环 `get_doc` + `fetch_chunk` + `_wiki_source_path` | [search_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/search_service.py#L111-L163) | 改 `IN (...)` 批量取回 |
| 博客列表"全量含正文 → Python 切片"，`page/page_size` 形同虚设 | [blog.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/blog.py#L12-L32) | 下推 `LIMIT/OFFSET`，列表不返回正文 |
| 个人文档列表 rglob 全盘扫描 + 逐文件解析 frontmatter | [personal_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/personal_service.py#L212-L234) | 走 `index_manifest` 索引，不扫盘 |
| 多处 `SELECT *` | `auth.py` / `music.py` / `llmwiki_service.py` 等 | 显式列名，避免向量/正文列被误载 |

### 5.3 向量检索（规模瓶颈）

- 当前 `vector_store.search` 是**全量暴力扫描**：一条 SQL 取回所有候选行，逐行 `json.loads` + `struct.unpack` + 纯 Python 三重循环余弦（[vector_store.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/vector_store.py#L74-L112)）。
- `sqlite_vec` 后端**未实现**（直接 `raise NotImplementedError`，[sqlite_vec.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/storage/sqlite_vec.py#L14-L16)），配置项存在但会回退到 bruteforce。
- 阈值建议：chunk 数 < 5k 时暴力扫描可接受；> 2 万后必须落地 ANN（sqlite-vec）或改向量库。

### 5.4 阻塞与并发

- 部分 `async def` 路由内做同步磁盘 IO（上传类）：[upload.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/upload.py#L88-L113)、[music.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/music.py#L251-L272)、[collect.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/collect.py#L50)、[account.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/account.py#L48)。并发上传会阻塞事件循环 → 全站卡顿。建议改同步路由（走线程池）或 `run_in_threadpool`。
- `db()` 每次调用新建连接 + 执行 8 次 `mkdir`（[database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L175-L187) + [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L112-L123)）。建议：`ensure_dirs` 只做一次；`db()` 改线程本地连接复用。
- LLM 客户端**每次调用新建**（[llm_adapter.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/llm_adapter.py#L17-L26)），与 embedder 的单例做法不一致；且 LLM/embed 调用无限流闸（[resilience.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/resilience.py#L128-L130) 为空实现）。

---

## 6. 数据库演进触发条件

**留在 SQLite 的条件**：单机、单写者、chunk 数 < 5 万、并发写 < 10/s。当前形态满足。

**必须迁移到 PostgreSQL 的信号**（任一命中）：

1. 需要多实例/水平扩容（SQLite 单写者成为硬约束）；
2. 写入并发持续 > 10/s，或出现 `database is locked`；
3. 需要在线备份 / 主从 / 行级权限；
4. 全文与向量规模需要专门的 `pgvector` + `tsvector`；
5. 后台管理需要细粒度审计与多管理员并发编辑。

**迁移成本控制点（现在就该做）**：

- 让 SQL 集中：目前手写 SQL 分散在各 service/router，迁移成本高。建议逐步收敛到「一层薄 repository」，即使不换库也能减少重复。
- `_migrate()` 补一张 `schema_version` 表，为将来迁移框架（Alembic）留钩子。

---

## 7. 备份、可观测与安全

### 7.1 备份

- **必须备份**：`$BOKE_DATA_ROOT` 下的 Markdown 事实源（`kb/`、`collect/`、`llmwiki/`、`account.md`、`about.md`）、`music/`、`avatars/`、`images/`、`settings.json`、`eval/`。
- **可重建**：`boke.db`（增量重建靠 `index_manifest` 的 hash 断点，见 [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L35-L42)）。
- 建议：每日 `tar` 事实源 + 保留 7 份；若开启 `BOKE_GIT_ENABLED`，事实源已自带版本历史（见 `factsource_roots()`，[config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L125-L128)）。

### 7.2 可观测

- 现状：结构化 JSON 日志（[logging_conf.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/logging_conf.py#L18-L56)）+ `ai_call_logs` 表（延迟/token/错误，[call_logs.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/ai/call_logs.py#L23-L51)）。
- 缺口：无请求耗时指标、无慢查询日志、无进程级监控、无告警。
- 建议：先在 nginx 打开 `$request_time` 日志；后端加一个「响应耗时」中间件并按阈值打慢日志；再考虑 Prometheus 指标端点。

### 7.3 安全加固清单（公网必做）

1. CORS 白名单收敛（[config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L54-L57)）。
2. 除登录外的接口补限流（尤其检索、Agent 流式、上传）——[auth.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/auth.py#L36-L51) 的滑动窗口可复用。
3. `collect` 抓取补 SSRF 校验，并去掉 `socket.setdefaulttimeout` 全局副作用（[collect_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/collect_service.py#L201-L214)）；现有 `_ssrf.py` 只覆盖探针。
4. 关闭 `/api/docs` 与 `/api/openapi.json`（或加鉴权）。
5. nginx 层补 HSTS、`X-Forwarded-*` 处理、请求体大小上限。
6. 上传校验：类型/大小/文件名（防穿越），当前 `_read_capped` 只做了大小上限（[upload.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/routers/upload.py#L96)）。

---

## 8. 路线图（按依赖顺序）

### 阶段 0：可度量（前置，无此则无法验收）

- 建立基线：首屏体积与 LCP、`/api/blog` 与 `/api/search` P95、`/api/health` 之外的健康指标。
- 工具：`rollup-plugin-visualizer`（前端）、nginx `$request_time` + 后端慢日志（后端）。

### 阶段 1（P0）——上线阻塞项

| 项 | 类型 |
| :--- | :--- |
| nginx 反代 + 静态托管 + SPA fallback + HTTPS | 部署 |
| 修正 `no-store` 全响应问题（分级缓存头） | 部署 |
| CORS 收敛、关 `/api/docs`、补基础限流 | 安全 |
| `documents` 表补索引 | 性能 |
| `runtime_settings` 合并写盘（`set_many`） | 性能 |
| `ensure_dirs` 去重复调用 | 性能 |

### 阶段 2（P1）——体验与成本

| 项 | 类型 |
| :--- | :--- |
| gzip/brotli（nginx 或构建期预压缩） | 交付 |
| `manualChunks` 补 milkdown/vditor/lenis；hljs CSS 改按需 | 前端 |
| Desktop 的 widget 注册表改动态 import | 前端 |
| 博客列表 SQL 分页 + 列表不返正文 | 后端 |
| 检索 N+1 批量化；个人层走 manifest 而非扫盘 | 后端 |
| 聚合接口加进程内 TTL 缓存（评测健康度/博客元信息/展示清单） | 后端 |
| 上传类路由移出事件循环 | 后端 |
| blog 搜索加防抖；GET 补默认超时 | 前端 |
| 备份脚本 + 恢复演练 | 运维 |

### 阶段 3（P2）——规模化

| 项 | 类型 |
| :--- | :--- |
| sqlite-vec 落地（替代全量余弦） | 检索 |
| 连接复用 / 连接池；LLM 客户端单例；LLM 并发闸 | 后端 |
| 查询向量短 TTL 缓存 | 检索 |
| 后台管理写操作审计 | 治理 |
| `schema_version` + 迁移框架；repository 层收敛 | 架构 |
| 需要多实例时的 PostgreSQL 迁移 | 架构 |

---

## 9. 待确认事项（需产品/架构决策）

1. **多 worker 还是单 worker**：单 worker 最简单（SQLite + 后台重建线程安全）；多 worker 需先把「启动即重建」拆出去。
2. **是否长期保留 SQLite**：决定现在是否投入 repository 层收敛。
3. **公网是否需要开放写操作**：若仅作者一人使用，可考虑「写接口只允许内网/白名单 IP」这一更低成本方案替代完整限流体系。
4. **iframe `sandbox` 是否可用**：取决于展示页 HTML 是否依赖脚本，会影响展示功能。
5. **后台管理功能的边界**：见下一节（与 `settings` 后台 CRUD 功能共同决策）。

---

## 10. 关联文档

- [system-architecture_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/system-architecture_v1.0.md)
- [current-architecture_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/current-architecture_v1.0.md)
- [kb-framework-okf-git_v0.1.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/2-architecture/kb-framework-okf-git_v0.1.md)（M4 sqlite-vec 计划出处）
- [settings-center-redesign_v1.0.md](file:///g:/.A-progect-File/traecode/project/boke0.1/docs/design/settings-center-redesign_v1.0.md)（后台管理入口所在的设置中心）
- 项目记忆：[INDEX.md](file:///g:/.A-progect-File/traecode/project/boke0.1/project-memory/INDEX.md)
