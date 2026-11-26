# boke · 知识博客系统 —— 项目现状与功能架构说明书 v1.0

> ⚠️ **历史快照，停止维护（2026-09）**：现行架构与实现说明见 [docs/design/2-architecture/system-architecture_v2.0.md](docs/design/2-architecture/system-architecture_v2.0.md)。本文仅用于历史追溯。

> 本文档基于 2026-09 当前代码库实测梳理，参考 `cankao.md` 的布局与结构组织，目标是「了解现状」：系统是什么、怎么分模块、各模块怎么运转、规模与隐患在哪。
> 行号引用形如 `registry.ts#L36-46`，均相对 `web/src/` 或 `server/app/`。

---

## 一、核心理念与架构哲学

### 1.1 现状一句话定位

一个**本地优先**的个人知识博客系统：前台是带初始页封面、星系音乐、可配置侧栏组件的公开博客；后台是「记录 + 收集 + LLM Wiki 编译」三源一体的知识库与 RAG 问答（LangGraph Agent）。前端 Vue 3 单桌面应用，后端 FastAPI 单进程 + SQLite。

### 1.2 设计原则（代码中实际贯彻的）

- **Markdown 文件是事实源，SQLite 只是派生索引**：文章/知识/关于/账号全部是数据根目录下的 `.md` 文件，`boke.db` 存元数据、FTS5 全文、向量 BLOB、图谱，可随时从文件重建（`knowledge/rebuild.py` 启动时后台增量重建）。
- **单桌面 + 就地切换，极少路由**：全站只有 4 条壳路由，博客首页/关于/展示、文章详情、知识库全部由 Pinia 状态驱动就地切换，无页面跳转刷新。
- **注册表驱动的组件系统**：侧栏 widget 在 `registry.ts` 静态声明（元数据 + 实现），`WidgetBox` 按 id 动态挂载，新增组件零侵入。
- **偏好三桶分层持久化**：访客桶 / 登录用户桶 / 会话覆盖桶，按身份与读写层（author/session）自动路由。
- **离线可跑 + demo 回退**：未配 LLM Key 时全链路 demo 回退；embedding 有 HashEmbedder 离线兜底；LangGraph 缺依赖时 Agent 优雅降级。
- **公开读、作者写**：博客/关于/展示/音乐公开免登录；一切写操作与知识库经 `require_author` 门禁。

### 1.3 核心架构图

```
┌────────────────────────────────────────────────────────────────────┐
│                         浏览器（Vue 3 SPA）                          │
│  ┌──────────────┐  ┌──────────────────────┐  ┌──────────────────┐  │
│  │ 初始页 Hero   │  │   博客（公开）         │  │ 知识库（作者）     │  │
│  │ 星球→银河      │→ │ 三栏 + 侧栏组件系统    │→ │ 三栏 + AI 面板    │  │
│  │ GalaxyPlayer  │  │ 就地详情/关于/展示     │  │ RAG/图谱/编译     │  │
│  └──────────────┘  └──────────────────────┘  └──────────────────┘  │
│           ui store（偏好/视图） · blog/kb/player store（数据）        │
└────────────────────────────────┬───────────────────────────────────┘
                                 │ /api/*（fetch，SSE for agent）
┌────────────────────────────────▼───────────────────────────────────┐
│                     FastAPI 单进程（server/app）                     │
│  公开层: blog/about/showcase/music/upload/account                    │
│  私域层: personal/collect/llmwiki/search/agent/graph/eval（作者）     │
│  基建层: auth（会话）/settings（runtime key）/resilience（重试熔断）   │
│  AI 层:  agent_service → langgraph_agent → llm_adapter（demo 回退）  │
└──────────────┬──────────────────────────────┬──────────────────────┘
               │                              │
     ┌─────────▼─────────┐          ┌─────────▼──────────────┐
     │  BOKE_DATA_ROOT/  │          │  boke.db (SQLite WAL)  │
     │  kb/ llmwiki/     │  ←重建──  │  documents/chunks(向量) │
     │  music/ showcase/ │          │  FTS5/图谱/users/sessions│
     │  about.md boke.db │          │  ai_call_logs/music     │
     └───────────────────┘          └────────────────────────┘
```

---

## 二、功能模块详细设计

### 2.1 初始页（Hero）

**定位**：全站封面。滚轮推进「星球→银河」形变，配星系音乐播放器，达到阈值触发跃迁动画进入博客首页。

| 区域 | 内容 | 交互说明 |
| --- | --- | --- |
| 背景层 | `binaryEarth.ts` canvas 粒子（浅色主题：0/1 星球自转→解体→螺旋银河；深色主题：SVG 太阳系） | hero 进度 0..1 插值形变，`heroFx` 控粒子密度 |
| 播放器 | `GalaxyPlayer.vue` hero 模式（隐藏圆盘/控件行） | 点击/回车/空格快速进场 |
| 文案 | 打字机标题 | 进场后冻结 |

**关键机制**：

- 挂载状态机：`BlogView.vue#L42-83` —— `heroActive = blog 模式 + home 视图 + 无 currentPost + !heroOnce`；激活时 `setHero(0)` + `heroOn=true`；进场完成后 `setHeroOnce(true)`（仅内存态，刷新重现）。登录成功后 `auth.ts#L62` 复位 heroOnce。
- 滚轮驱动：`BlogHero.vue#L122-126` deltaY 累入 target，主循环 `#L193-201` 以 0.085 阻尼逼近并写回 `ui.hero`，≥0.93 触发 enter。
- 音乐：`player.ts` 持有**单例 `<audio>`**，`ensureTracks()` 从 `GET /api/music` 幂等拉曲目；`applyHeroMusic()` 单向消费 `ui.heroMusic`（enabled/volume/track/loop，`ui.ts#L46-51`）；离场 `fadeOutAndPause()`。低频包络经 `musicBeat.ts`（12 行模块级单例）输出给月球粒子跳动，形成音画联动。
- 歌词：`utils/lrc.ts` 解析 LRC（一行多时间标签）+ 二分定位当前行。
- 个性化入口：`SettingsPanel.vue#L404-437`（作者/读者均可）；`setHeroMusic` 本地持久化 + 登录后 fire-and-forget 同步服务端 settings。

**关键文件**：`blog/BlogHero.vue`（575 行，封面+双主题背景+播放器宿主）、`blog/BlogView.vue`（状态机）、`blog/binaryEarth.ts`（31KB 渲染器）、`blog/musicBeat.ts`、`components/widgets/GalaxyPlayer.vue` + `GalaxyDisc.vue`、`stores/player.ts`（291 行）、`utils/lrc.ts`。

### 2.2 博客首页（三栏 + 三视图就地切换）

**定位**：公开博客主体。可拖拽三栏，左右栏为 widget 系统，中栏文章流；首页/关于/展示三视图就地切换。

| 区域 | 内容 | 交互说明 |
| --- | --- | --- |
| 顶栏 TopBar | 模式开关（blog/kb）、导航、全局搜索、后端健康点、主题、A−/A/A+、个性化、登录头像 | heroOn 时从上方滑入 |
| 左/右栏 | BlogLeft / BlogRight 按 widget 方案渲染 | Split 拖拽列宽（`boke-cols` 持久化） |
| 中栏 BlogMain | 单/双列 PostCard 瀑布流 + 精选项目卡 | 就地打开详情（IDE 式行号 gutter） |

**关键机制**：

- 视图切换不走路由：`ui.blogView`（home/about/showcase）驱动 `BlogView.vue#L92-116` 就地替换；home/about 共用三栏骨架（左右栏同实例常驻，仅中栏过渡），showcase 整体替换。真实路由仅 4 条：`/`（Desktop）、`/post/:id`（独立文章页）、`/showcase`、`/about`（`router/index.ts#L6-12`，hash 模式）。
- 详情就地打开：`PostCard → blog.openPost(id)` → `GET /api/blog/posts/:id` 写 `currentPost`（带 openPostSeq 竞态守卫），左右栏自动切到 `detail` widget 方案（目录组件联动）。
- 数据流：`stores/blog.ts` —— `loadMeta()`→`/api/blog/meta`（分类/标签/最近/统计，inflight 去重，被 6 个 widget 共享）、`load()`→`/api/blog/posts`（分页）、`search()`→`/api/search`。
- 访客个性化：`BlogPanel.vue` 下拉面板调主题/强调色/字号/栏宽上限 `blogCap`，并可对当前页 widget 做**会话层开关**（`toggleWidgetSession` → sessionStorage，不污染作者层）。
- 展示页：`BlogShowcase.vue` 左项目卡右 iframe；`showcase-data.ts` 为静态 schema 遗留，仅独立路由 `/showcase` 的 `ShowcaseView.vue` 在用。

### 2.3 侧边栏组件系统（widget registry）

**定位**：博客左右栏的插件化内容单元，静态注册表 + 动态挂载，三套页面方案独立配置。

**注册表**（`registry.ts#L36-46`，九个系统组件）：

| id | 标题 | 栏 | 默认启用 | 数据来源 |
| --- | --- | --- | --- | --- |
| cats | 分类 | 左 | ✅ | `/api/blog/meta` |
| tags | 标签 | 左 | ✅ | `/api/blog/meta` |
| types | 内容形态 | 左 | ✅ | `/api/blog/meta` |
| stats | 文章统计 | 右 | ✅ | `/api/blog/meta` |
| recent | 最新发表 | 右 | ✅ | `/api/blog/meta` |
| activity | 每月活跃度 | 右 | ✅ | `/api/blog/meta` |
| visit | 访问统计 | 右 | ✅ | **纯本地模拟**（localStorage `boke-visit`） |
| toc | 目录 | 右 | ✅ | 当前文章目录（仅 detail 方案） |
| music | 音乐播放器 | 右 | ❌ `type:'plugin'` | player store → `GET /api/music` |

**关键机制**：

- 渲染链：`BlogLeft/Right` 按 `renderPage`（home/detail/about）取 `ui.widgetsOf(page)` → 过滤 `slot + enabled` → `WidgetBox.vue` 以 `<component :is="widgetDef(wid.id)?.component">` 挂载，接口统一 `props { wid: WidgetItem }`。
- 三套方案：`WidgetItem` 带 `page/order/slot/enabled/config`（`ui.ts#L34-43`）；`defaultWidgetsFor(page)` 生成默认清单（detail 含 toc 且置顶 `order:-1`）。
- 管理界面：`SettingsBlog.vue`（侧边栏管理页签）—— 三方案页签、开关、换栏、上移/下移、删除、「从组件库补齐」（列 registry 有而当前方案无的）、新建自定义组件、右侧 WidgetBox 实时预览。
- 弹窗：每 widget 的 `.wt-exp` 放大按钮 → `ui.widgetPopup` 置 id → `WidgetStage.vue`（Teleport+Transition 统一容器）复用真实配置渲染大面板；music 专用 `MusicStage.vue`。
- 会话层覆盖：访客经 BlogPanel 的开关写 `sessionOverrides.widgetsEnabled['page:id']`（sessionStorage），restore 时叠加且兼容旧 key。

**⚠ 已知结构性缺口（本次「音乐组件不可用」的根因）**：`restore()`（`ui.ts#L669-679`）的补齐粒度是**页面方案级**（方案整体缺失才补默认清单），不是**单组件级**。music 的 `defaultEnabled:false` 且 `type:'plugin'`，老偏好桶（29 轮组件化之前的 localStorage）里没有 music 条目时，升级后 music **永远不会自动出现**，也谈不上 enabled。恢复方式：登录 → 设置 → 博客配置 → 侧边栏组件 → 「添加组件 → 从组件库补齐 → 音乐播放器」（addWidget 时 `enabled:true`）。

### 2.4 主题与个性化系统

**定位**：Pinia ui store 单一事实源 → App.vue 写 CSS 变量 → app.css 消费。即改即生效，无刷新。

**关键机制**：

- 令牌唯一定义：`theme/tokens.ts` 仅两档映射表——`RADII`（sm/md/lg）与 `DENSITIES`（cozy/comfy/loose），`tokens.spec.ts` 防止预览与全局漂移。
- 生效路径：`App.vue#L106-160 applyCssVars()` 直接 `documentElement.style.setProperty`——强调色（custom 走 `shade()` 推导）、`--r*` 圆角、`--sp-*` 间距、`fsTokens()` 字号（12/14/16px 基数派生 `--fs-xs~2xl`）、`--tb-a/--surf-a` 玻璃通透度；`#L157-159` 设 `data-theme/data-bg-effect/data-glass` 根属性。
- 玻璃拟态三态：`glassType: glass|liquid|solid`，经 `--tb-a`（顶栏图层3）/`--surf-a`（卡片图层2）`color-mix` 混透明度（`app.css#L210-233`），solid 强制全不透明；背景光斑浓度 `--bg-str`；壁纸 `.desktop.has-wall`（上传/透明度/模糊三参数）。
- 预设风格 4 种（apple/mono/graphite/pearl）：`applyStyleVars()` 写中性色并优先于样式表。
- 偏好持久化**三桶**（详见 §3.1）。
- 设置面板：`SettingsPanel.vue`（**1268 行**，八页签 personal/account/ai/retrieve/compile/blog/infra/eval；后六者仅作者，`AUTHOR_ONLY_TABS` 强制回落 personal）；`SettingsPreview.vue` 与全局令牌同源实时预览。

### 2.5 知识库（kb）与 AI

**定位**：作者私域。三栏 IDE 式布局，以「记录 + 收集 + LLMwiki」三类事实源为底座，支撑混合检索、RAG 问答、图谱与评测。

| 区域 | 内容 | 交互说明 |
| --- | --- | --- |
| 左 KbLeft | 文档导航：已发布/未发布、文件夹、收集与 LLMwiki 词条（带 DualTrack 双轨状态徽章） | 拖拽分组/右键删除 |
| 中 KbMid | Vditor 编辑（懒加载 + DOMPurify）、发布/编译、收集预览、KnowledgeMap 图谱 | 内联 SVG 力导向（160 轮迭代，无 D3 依赖） |
| 右 KbRight | 目录 toc / AI 对话 AiPanel / 知识推荐（按标题/标签检索插入 `boke://doc/` 引用） | 三 Tab 切换 |

**知识管线**（collect → chunk → embed → retrieve → compile）：

```
收集 routers/collect.py → collect_service（扫描/上传/转记录）
  ↓
切片 knowledge/chunkers/（fixed_window / recursive / semantic / markdown_structural）
  ↓
向量化 embedder.py（OpenAI 兼容 + HashEmbedder 离线回退）→ storage/sqlite_bruteforce.py（向量 BLOB）
  ↓
检索 search_service.unified_search：FTS5 BM25 + 向量双路 → retriever/hybrid.py RRF 融合
  （compiled 块优先、superseded 剔除）→ GET /api/search
  ↓
编译 llmwiki_service 两阶段：① 零 token 直切（pending_compile）→ ② 用户确认后 LLM
  按 WIKI_SCHEMA structured output 编译 → 重建向量（rebuild.py 基于 manifest hash 增量）
```

**AI 问答链路**：`AiPanel.vue`（三服务切换）→ `api/agent.ts` SSE → `routers/agent.py`（require_author）→ `ai/agent_service.py` 门面（真体/demo 双轨）→ `ai/langgraph_agent.py`（+ `skills.py` 四能力包：general_qa/wiki_maintain/summarize/writing，写工具受 `aiAllowWrite` 门控）→ `ai/tools.py` 原子工具（`emit_sources()` ContextVar 收集来源）。事件契约：`plan_start→tool_call→sources→delta→done`。

**可观测性面板**：`DualTrack.vue`（索引轨+编译轨状态）、`RetrieveLab.vue`（切分策略/chunk 参数/检索设置）、`EvalDashboard.vue`（`/api/eval`，BM25/向量/混合三路 Hit@K/MRR/NDCG，零 LLM 成本）、`CompileSchema.vue`、`HarnessZone.vue`（外部 Harness 连通）。

**门禁**：`ui.goMode('kb')` → `auth.requestKb()`（`ui.ts#L176-181`）——仅作者可进，访客弹登录浮层。

### 2.6 后端支撑（server/app）

**入口装配**（`main.py`）：17 个 router + `GET /api/health`；`security_headers`（CSP/nosniff）+ CORS 白名单 + 全局 500 兜底 + JSON 行日志；lifespan 中 `init_db` + 后台增量重建。静态挂载 `/api/static`（头像）、`/api/images`、`/`（web_dist 构建产物）。

**API 一览**：

| 分组 | 端点（主要） | 权限 |
| --- | --- | --- |
| blog | GET `/api/blog/posts[/id]`、`/meta` | 公开 |
| about/showcase/account/music/upload | 各 CRUD + 上传 | 读公开/写作者 |
| personal | `/api/kb`（文档/文件夹/发布） | 作者 |
| collect / llmwiki / graph / eval | 摄入、编译、图谱、评测 | 作者 |
| search | GET `/api/search?q&scope` | 公开 scope、私域作者 |
| agent | POST `/ask[/stream SSE|/approve]` | 作者 |
| settings | `/api/settings`（ai/检索/基建/编译、llm_keys） | 作者 |
| auth | register/login/logout/me/settings/users/reset-password | 混合 |

**可靠性**：`resilience.py` 指数退避重试 + 熔断器（closed→open→half-open），供 llm_adapter/embedder 复用；`runtime_settings.py` 运行时 Key（settings.json）优先于环境变量，`llm_config()` 使改 Key 即生效。

**CLI**（`cli/main.py`，Typer）：`init / ingest / rebuild / seed / reset_password / run`。

---

## 三、核心运行机制

### 3.1 偏好持久化三桶流转

```
写入（persist, ui.ts#L546-598）
  layer=session + 未登录 → sessionOverrides（theme/fs/accent/blogCap/…/heroMusic）
                            → sessionStorage 'boke-ui-session'（退出即删）
  layer=session + 已登录 → 并入个人桶 boke-ui.<username>（防刷新回落旧默认）
  layer=author（kb 模式） → 全量写 boke-ui.<username>（含 widgets/apiKeys）
读取（restore, ui.ts#L599-706）
  登录读个人桶 → 访客再叠加会话覆盖 → widgets 迁移（无 page 归 home；
  过滤 home 的 toc）→ 三方案缺失兜底补齐 → _widgetsInited=true → persist 回写
身份切换：登录/登出 → reloadForUser() 重读对应桶
```

### 3.2 widget 渲染与启用链路

```
registry.ts（元数据+实现）
  → defaultWidgetsFor(page)（首次/方案缺失）
  → ui.widgets[]（WidgetItem: page/slot/order/enabled/config）
  → widgetsOf(renderPage) → slot+enabled 过滤 → order 排序
  → WidgetBox <component :is>
  → 组件内 onMounted 拉 blog.loadMeta() / player.ensureTracks() 等
放大弹窗：.wt-exp → ui.widgetPopup=id → WidgetStage(Teleport) → 复用真实配置
```

### 3.3 音乐播放链路

```
GET /api/music（music_tracks 表为事实源，表空回退目录扫描；LRC 全文存表）
  → player store 单例 <audio>（ensureTracks 幂等）
  → ui.heroMusic（enabled/volume/track/loop，三桶持久化 + 服务端同步）
  → GalaxyPlayer（hero 形态：仅歌词/律动；compact 形态：圆盘+控件，侧栏 MusicWidget 复用）
  → Web Audio 频谱 → musicBeat 单例 → binaryEarth 月球跳动（音画联动）
```

### 3.4 启动时序

```
前端：main.ts → restore()（桶恢复）→ App.vue applyCssVars() → Desktop
      → BlogView heroActive? → BlogHero : 三栏 → 各 widget onMounted 拉数据
后端：uvicorn → lifespan → init_db（建表/迁移）→ 后台增量 rebuild（manifest hash）
```

---

## 四、技术选型

| 层级 | 组件 | 方案 | 说明 |
| --- | --- | --- | --- |
| 前端框架 | SPA | Vue 3.4 + TypeScript 5.4 + Vite 5 | 组合式 API + Pinia 2 |
| 路由 | vue-router 4（hash） | 仅 4 条壳路由 | 主流程就地切换 |
| 编辑器 | Vditor 3.11 | 懒加载 | + DOMPurify 消毒 |
| Markdown | markdown-it + highlight.js | 博客/关于渲染 | utils/markdown.ts |
| 滚动 | Lenis | 博客平滑滚动 | BlogView |
| 测试 | Vitest 3（37 用例）+ pytest（13 文件 85 用例） | 前后端 | 含 tokens/lrc/markdown/ui 持久化 |
| 后端 | FastAPI + SQLite(WAL) + FTS5 | 单进程 | 向量 BLOB + bruteforce 余弦 |
| AI | OpenAI 兼容 SDK（默认 DeepSeek）+ LangGraph（可选） | 重试+熔断 | 未配 Key → demo 回退 |
| 桌面 | Electron（electron/main.cjs + preload.cjs） | 壳已具备 | 可选分发形态 |
| 运维 | Typer CLI | init/ingest/rebuild/seed/reset_password/run | |

---

## 五、数据模型

### 5.1 文件事实源（`BOKE_DATA_ROOT`，默认 `~/BokeData`，可环境变量覆盖）

```
BOKE_DATA_ROOT/
├── kb/            个人层 Markdown（frontmatter 携带元数据），文件夹分组
├── llmwiki/       raw/（原始切片）+ wiki/（编译后词条，含 confidence）
├── collect/       收集的原始素材
├── music/         音频文件（music_tracks 表存引用与 LRC 全文）
├── showcase/      manifest.json + html/ 下载件
├── avatars/ images/  头像与文章图片
├── about.md account.md
├── settings.json  运行时设置（llm_keys/检索/编译策略，优先于环境变量）
└── boke.db        SQLite（WAL）—— 派生索引，可重建
```

### 5.2 boke.db 表清单（`db/database.py`）

| 表 | 用途 | 备注 |
| --- | --- | --- |
| documents / chunks | 文档元数据 / 切片 | **chunks.vector BLOB**（float32 打包） |
| fts5_docs / fts5_wiki_raw | FTS5 全文虚表 | BM25 一路 |
| llmwiki_docs | Wiki 词条 | superseded 防重复召回 |
| graph_nodes / graph_edges | 知识图谱 | 共现+词频派生 |
| users / sessions | 账号 / 不透明会话 token（7 天） | 非 JWT；PBKDF2-SHA256 |
| music_tracks | 音乐曲目 | 文件名引用 + LRC 全文 |
| ai_call_logs | AI 调用日志 | 替代了 cankao 设计中的 query_logs |
| index_manifest / index_meta / rebuild_logs | 增量重建账本 | 启动后台重建 |

> 与 `cankao.md` 设计的差异：无 query_logs 表（由 ai_call_logs 承担）；sqlite_vec.py 为 M4 占位未实现，向量检索用全量 bruteforce 余弦。

---

## 六、页面导航结构

```
🖥 Desktop（/，唯一主壳）
│
├── 🌌 初始页 BlogHero（heroOnce 门控，刷新重现）
│
├── 📝 博客 blog（默认，会话层）
│   ├── 首页：三栏（左 widget | 文章流 cols-1/2 | 右 widget）
│   │   └── 就地详情（currentPost，左右栏切 detail 方案）
│   ├── 关于 about（就地切换，about.md）
│   └── 展示 showcase（就地切换，iframe）
│
├── 🧠 知识库 kb（作者门禁，作者层）
│   ├── 左：文档导航（记录/收集/LLMwiki，双轨状态）
│   ├── 中：阅读/编辑/发布/编译/图谱
│   └── 右：目录 | AI 对话 | 知识推荐
│
└── 🪟 全局弹层：BlogPanel / SettingsPanel（八页签）/ WidgetStage
              / ReaderSettings / AuthGate / Toast
独立路由：/post/:id（独立文章页）· /showcase · /about（AboutView）
```

---

## 七、工程现状体检

### 7.1 关于「index.html 太大」的结论

**不存在入口文件过大问题**，你看到的大文件是另一个东西：

| 文件 | 体积 | 身份 |
| --- | --- | --- |
| `web/index.html` | 12 行 / <1KB | **Vite 真正的入口**，只含 `<div id="app">` + `<script type="module" src="/src/main.ts">`，完全标准 |
| 根目录 `index.html` | **102.5KB / 1012 行** | 「boke · 桌面 · A4 纸 原型 v8」——Vue 化之前的设计原型（HTML+CSS+JS 全内联），**不参与构建**（Vite root 是 `web/`） |

单文件原型是前端常见做法，本身没问题；但它放在项目根目录、与 `cankao.md` 并排，极易被误认为构建入口。**建议**：移入 `docs/prototype/` 或改名为 `prototype-a4-v8.html` 留档。

### 7.2 代码规模

| 部分 | 规模 | 真正的大文件（Top） |
| --- | --- | --- |
| web/src | 106 文件 / 939KB | SettingsPanel.vue 70.4KB(1268行)、app.css 57.9KB(633行)、KbMid.vue 40.2KB、SettingsPreview.vue 33.6KB、stores/ui.ts 32.2KB、BlogHero.vue 31.3KB、binaryEarth.ts 31KB |
| server/app | 81 文件 / 336KB | knowledge/llmwiki_service.py 38.5KB、auth.py 13.6KB、rebuild.py 13.4KB |

规模判断：前后端体量与功能复杂度匹配；**单文件偏大**集中在 SettingsPanel（八页签塞一个文件）与 app.css（博客+知识库样式混一段），是后续拆分的第一候选，但不构成当前风险。

### 7.3 已知问题与隐患清单

| # | 问题 | 位置 | 影响/建议 |
| --- | --- | --- | --- |
| 1 | **widget 补齐粒度缺陷**：restore 只按「页面方案缺失」补齐，不补单组件 | `ui.ts#L669-679` | 老偏好桶升级后 music 永不出现（本次音乐组件"不可用"根因）。建议：单组件级 backfill（新 registry 组件按 defaultEnabled 补入），或至少给 music 一次性迁移 |
| 2 | music `defaultEnabled:false` | `registry.ts#L45` | 新桶/重置后侧栏默认无音乐；若希望默认可见需改 true（仅影响新桶） |
| 3 | 访问统计为纯本地模拟 | `VisitWidget.vue#L13-30` | 数据非真实，浏览/运行时长仅本机 localStorage |
| 4 | showcase-data.ts 静态遗留 | `blog/showcase-data.ts` | 仅独立路由 /showcase 使用，与博客内展示视图数据源割裂，建议合并或移除 |
| 5 | sqlite-vec 占位未实现 | `knowledge/storage/sqlite_vec.py` | 向量检索为全量 bruteforce，知识量数千级无碍，万级以上需落地 |
| 6 | 根目录 index.html 原型混放 | 项目根 | 易混淆，建议归档 |
| 7 | 控制台 `/api/health` ERR_ABORTED | `useBackendHealth.ts` | 探活时序性报错，非致命，可静默处理 |
| 8 | Electron 壳未接入构建脚本 | `electron/*.cjs` | 已有壳与 preload，未打包流程 |

---

## 八、关键设计亮点总结

| 设计亮点 | 实现方式 | 用户价值 |
| --- | --- | --- |
| 单桌面就地切换 | 4 条壳路由 + ui store 驱动 | 零刷新、类原生 App 手感 |
| 注册表组件系统 | registry + WidgetBox `<component :is>` | 新增组件一行注册，零侵入 |
| 三桶偏好分层 | 访客桶/用户桶/会话覆盖 + author/session 写入层 | 访客试用不污染作者配置，多身份隔离 |
| 音画联动 | Web Audio 频率包络 → musicBeat 单例 → 粒子律动 | 初始页沉浸感 |
| 文件为事实源 | Markdown 目录 + boke.db 派生 + manifest 增量重建 | 数据可迁移、可 git、可重建 |
| 两阶段 LLM Wiki | 零 token 直切 → 用户确认 → structured output 编译 | 省 token + 人机协同把关 |
| 混合检索 | FTS5 BM25 + 向量 RRF 融合 + superseded 剔除 | 召回质量与去重 |
| 离线可跑 | demo Agent 回退 + HashEmbedder + 离线评测 | 无 Key 全功能可演示 |
| 溯源与门禁 | emit_sources ContextVar + require_author/require_auth | 答案带来源，私域不越权 |
| 可观测性 | EvalDashboard（Hit@K/MRR/NDCG）+ ai_call_logs + 熔断 | 检索质量量化、外部依赖稳态 |
