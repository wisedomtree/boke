# Boke 0.1 架构与文件结构文档

> 更新：第 28 轮（2026-09-08）。配套过程记录见 `docs/process/work-log.md`。

## 1. 总览

- **前端** `web/`：Vue 3 + TypeScript + Vite 5 + Pinia + vue-router 4；编辑器 Vditor；渲染 markdown-it + DOMPurify；平滑滚动 Lenis。开发端口 **5173**（绑定 `localhost`，探活用 `http://localhost:5173/`，勿用 127.0.0.1）。
- **后端** `server/`：FastAPI + SQLite（`server/.venv` 虚拟环境，Python 3.13）。端口 **8765**，静态资源挂载 `/api/static`（头像）、`/api/images`；生产模式下挂载前端构建产物。
- **桌面壳** `electron/`：`main.cjs` + `preload.cjs`，加载 5173（dev）或构建产物。
- **数据落盘** `.trae-tmp-data/`：`boke.db`（SQLite 主库）、`kb/`（知识库 md 文档，按文件夹分类）、`llmwiki/`（编译产物 index/log）、`music/`、`avatars/`、`images/`、`showcase/`。
- **代理链路**：前端 fetch `/api/*` → vite proxy（`vite.config.ts`，`VITE_API_PORT || 8765`）→ FastAPI。前端代码无硬编码后端端口。

## 2. 文件结构

```
boke0.1/
├─ docs/                      # 设计文档（design/）、过程记录（process/work-log.md）、架构图（archify/）
├─ electron/                  # 桌面壳
├─ web/                       # 前端
│  └─ src/
│     ├─ api/                 # 14 个后端接口薄包装 + client.ts（http 封装：AbortController 超时、401 全局钩子）+ types.ts
│     ├─ views/               # 路由级页面：Desktop / PostView / ShowcaseView / AboutView
│     ├─ blog/                # 博客域：BlogView（三栏容器）+ BlogHero（初始页）+ Left/Main/Right + binaryEarth.ts（01 星球银河 canvas）
│     ├─ kb/                  # 知识库域：KbView（三栏容器）+ KbLeft / KbMid / KbRight + KnowledgeMap
│     ├─ components/
│     │  ├─ Ui/               # 通用件：TopBar、SettingsPanel/Nav、Split、Toast、ConfirmDialog、ReaderSettingsDialog 等
│     │  ├─ widgets/          # 挂件：WidgetBox、GalaxyPlayer（5×5 立体柱音频可视化）、MusicWidget、registry.ts
│     │  ├─ Editor/           # EditorVditor（所见即所得 md 编辑器）
│     │  └─ kb/               # AiPanel / AiAdmin
│     ├─ stores/              # Pinia：ui（模式/布局/持久化）、blog、kb、auth、account、showcase
│     ├─ router/              # 4 条路由（见 §3）
│     ├─ composables/         # useBackendHealth（后端健康轮询）
│     ├─ utils/               # markdown.ts（renderMarkdown = markdown-it + DOMPurify）、lrc.ts、deepseekEmbed.ts
│     ├─ theme/tokens.ts      # 主题变量
│     └─ styles/app.css       # 全局样式（三栏布局、卡片、视图互斥规则等）
└─ server/
   └─ app/
      ├─ main.py              # FastAPI 入口：include_router(17 个) + 静态挂载 + CORS
      ├─ config.py / auth.py / security / resilience / _ssrf.py / logging_conf.py
      ├─ routers/             # blog, kb, search, collect, llmwiki, graph, settings, account, auth,
      │                       # agent, ai, music, upload, personal, eval, git, showcase, about
      ├─ knowledge/           # 知识引擎：chunkers/（fixed/recursive/semantic）、retriever/（bm25/vector/rrf/hybrid/graph）、
      │                       # storage/（sqlite_vec）、evaluator/（health/metrics）、embedder、vector_store、
      │                       # llmwiki_service、collect_service、personal_service、search_service、git_service、rebuild
      ├─ ai/                  # Agent：langgraph_agent、agent_service、llm_adapter、skills、tools、wiki_ops、ledger
      ├─ models/schemas.py    # Pydantic 模型
      ├─ db/database.py       # SQLite 连接
      └─ cli/main.py          # 运维命令行
```

## 3. 页面与路由

### 3.1 vue-router（`web/src/router/index.ts`）

| 路径 | 视图 | 说明 |
|---|---|---|
| `/` | Desktop | 唯一主容器：双 layer（初始页层 + 博客层）由 `ui.mode` 切换 |
| `/post/:id` | PostView | 独立文章页（守卫完整） |
| `/showcase` | ShowcaseView | 展示墙 |
| `/about` | AboutView | 关于页 |
| `*` | redirect `/` | 兜底 |

### 3.2 模式与内部视图（无路由，状态驱动）

- **初始页 → 博客**：`Desktop` 监听 `ui.mode`；`BlogHero` 全屏封面 + `binaryEarth.ts` 01 数字星球/银河 canvas。进入时 `onEnter` 播 140ms（三栏组装启动）/1050ms（封面卸载）双定时器（已加卸载清理），`.bv-cols` 交叉渐显 0.9s（延迟 140ms 与组装同步）。`ui.heroOnce` 保证本会话不重复打扰。
- **BlogView 内部视图**：`ui.blogView` ∈ home / about / showcase，左中右三栏常驻，仅中栏 `BlogMain/BlogAbout` 切换。
- **BlogMain 就地详情**：`blog.currentPost` 有值时中栏切文章详情（`openPost` 带请求序号守卫防竞态）。
- **KbView 三栏**：左 `KbLeft`（分组/tab/导航）、中 `KbMid`、右 `KbRight`（挂件/推荐/AI 面板）。中栏四视图 **v-if/v-else-if 强互斥**：settings（SettingsPanel）/ mine（Vditor 编辑器或 md 阅读器）/ other（收集页）/ wiki（LLMwiki），由 `kb.group` 驱动；`kb.openSettings/closeSettings` 用 `prevGroup` 记忆返回分组。

## 4. 状态管理（Pinia）

| Store | 职责 |
|---|---|
| `ui` | mode/blogView/布局列宽/动效强度/持久化（localStorage）恢复 |
| `blog` | 博客 meta/列表分页/筛选/`currentPost`（含 openPost 竞态守卫）/搜索 |
| `kb` | 分组 group/文档列表与当前文档（openDoc 竞态守卫）/文件夹/收集/LLMwiki 词条 |
| `auth` / `account` | 登录态、用户资料 |
| `showcase` | 展示墙数据 |

## 5. 关键横切机制

- **HTTP**：`api/client.ts` 统一封装——AbortController 超时、401 全局防抖钩子、错误抛出；SSE（`api/agent.ts` askStream）自管 fetch 可取消。
- **渲染安全**：8 处 `v-html` 全部经 `utils/markdown.ts` 内置 DOMPurify（FORBID style/script/iframe）。
- **事件卫生**：17 处 window/document 监听全部对称清理（onBeforeUnmount，capture 标志一致）；rAF/interval 同样有清理。
- **视图互斥规范**：兄弟视图组一律用 `v-if/v-else-if`（`display:none` 类切换易残留，已废弃；KbRight rp-tabs 等单容器内 tab 属合法用法）。
- **Vditor 行号锚定**：`sourceBlockStarts` 解析源文 + `collectBlocks` 收集渲染块 + offsetTop 对齐（第 27 轮落地）。

## 6. 本轮（第 28 轮）质量排查结论

**已修复**：
- H1 KbMid 四视图 v-if 强互斥迁移完成（消除 md 阅读区在设置面板下方残留）
- M1/M2 `openPost`/`openDoc` 请求序号竞态守卫
- M3/M4 CompileSchema/RetrieveLab 保存提示定时器跟踪 + 卸载清理
- L1 BlogView hero 过渡定时器卸载清理
- UI：5×5 立体柱真 3D 重做（perspective + 四侧面 + 顶面，ring 明暗用颜色 alpha 规避 opacity 强制扁平化）；初始页文字区重排；银河清晰度参数调优；`.bv-cols` 交叉渐显；`.blog-main` 内边距统一 16px 节奏

**遗留（低危，择机处理）**：
- L2 TopBar 防抖定时器未清理（常驻组件，实际影响极低）
- L3 `stores/ui.ts:93` 默认 AI Harness URL 硬编码 `localhost:8001`
- L4 四处原生 `confirm()`（AiAdmin/HarnessZone/SettingsBlog/MusicLibraryConfig）宜统一换 ConfirmDialog
- L5 EditorVditor 上传 handler 空 catch 静默吞错

**运维备注**：
- 后端 8765 若报 `sqlite3.OperationalError: database is locked`，多为并发写竞争，重启 uvicorn 即可；探活用 `http://localhost:8765/`。
- 前端探活必须用 `http://localhost:5173/`（vite 绑定 localhost/IPv6）。

## 7. 验证命令

```powershell
# 前端类型检查 + 单测（web/ 下）
npx vue-tsc --noEmit
npx vitest run

# 后端（server/ 下，使用 .venv）
.venv\Scripts\python.exe -m pytest

# 启动
# 后端: server/.venv/Scripts/python.exe -m uvicorn app.main:app --port 8765   (cwd=server)
# 前端: npm run dev                                                            (cwd=web)
```
