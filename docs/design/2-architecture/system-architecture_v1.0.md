# Boke 系统架构与技术栈选型

> ⚠️ **已被取代（历史文档，勿作为实现依据）**：2026-11-27 起由 [system-architecture_v2.0.md](system-architecture_v2.0.md) 统一承载分层架构、模块边界、数据流、部署与技术栈实测清单。
> 本文保留作选型追溯；其中 LanceDB、TipTap 等方案**未按实际实现落地**，与当前代码不一致。

版本：V1.0（已确认）| 日期：2026-08-28
定位：承接 `docs/process/req-alignment-2026-08-28-kb-blog.md`，把已确认需求落为架构与技术栈。

> 状态：技术栈已由用户确认 —— **前端 Vue3 + 后端 FastAPI（Python）**。本文为定稿基线。

---

## 1. 架构目标与设计原则

1. **单一数据源**：马尔当注个人层 Markdown + LLMwiki 知识层；博客 = 个人层 `public` 子集的动态投影；插件后置但数据同源。
2. **AI 为第一消费者**：RAG 管线（检索→组装→生成→溯源）是一等公民；token 可配置（默认省，可质量优先）。
3. **性能与常驻**：按需运行 + 后台异步；懒加载 + 缓存 + 增量索引；待机近零占用。
4. **本地优先 / 可离线**：核心读写不依赖网络；仅 AI/RAG 构建依赖在线模型。
5. **求职展示**：RAG / Agent / 函数调用 / 知识图谱作为可见能力呈现。
6. **可演进**：前后端职责边界清晰，DSH 插件最终经后端 API/MCP 复用同一数据。

---

## 2. 总体架构（分层）

```
┌───────────────────────────────────────────────┐
│  前端 Web（Vue3 + TS + Pinia + Vite）           │
│  博客前台(public 投影) │ 知识库后台 │ AI/RAG 助手面板│
│  (承接 index.html 原型：顶栏/双模式/三栏/编辑器)  │
└─────────────────────┬─────────────────────────┘
                      │ REST / SSE(流式) / WS
┌─────────────────────▼─────────────────────────┐
│  后端服务（FastAPI, Python, 本地 127.0.0.1:port）    │
│  模块: 个人层 | LLMwiki知识层 | RAG/Retrieve |       │
│        AI-Agent(工具/函数调用) | Ingest(异步worker) | │
│        Search(统一检索) | Graph(简单图谱)             │
│  LLM 适配层（DeepSeek / OpenAI-compatible, Python）  │
└──────┬──────────────┬──────────────┬───────────┘
       │              │              │
  ┌────▼───┐     ┌────▼────────┐   ┌─▼──────────────┐
  │ 磁盘    │     │ SQLite       │   │ LanceDB（本地    │
  │ Markdown│     │ (轻量索引/    │   │ 嵌入式向量库：     │
  │ 个人层 +│     │ 元数据/FTS/  │   │ 分块向量+过滤)    │
  │ LLMwiki│     │ 图谱节点/边)  │   │ + wiki词条文件    │
  │ 原始文件│     └─────────────┘   └────────────────┘
  └────┬───┘
       └─ 摄取队列(worker, 低优先级, 近零待机)
```

- **唯一读写入口**：所有读写经后端服务；前端与（后续）DSH 插件都只能通过它访问同一份数据，保证一致性与权限边界。
- **博客前台**渲染的是后端对 `public:true` 条目的只读投影，不维护独立文章源。

---

## 3. 组件职责

| 组件/模块 | 职责 |
|-----------|------|
| 博客前台 | 渲染 public 子集：搜索、分类/标签、卡片网格（文章/视频/音乐/链接）、分页、访客主题/字号、单双列。 |
| 知识库后台 | 个人层 CRUD（Markdown+frontmatter）、目录/文件树、Markdown 编辑器（TipTap）、公开开关。 |
| LLMwiki 后台 | 上传/目录批量导入、摄取进度、分块参数、向量化、LLMwiki 知识层浏览（wiki 词条/概念页+chunk 溯源）。 |
| AI/RAG 助手面板 | 联合检索个人层+LLMwiki → agent 工具调用(kb_search/llmwiki_search/kb_read/kb_write) → 带来源回答 → 可视化工具调用与溯源。可配置检索模式。 |
| 统一检索 | 跨个人层+LLMwiki 混合检索，结果标注来源与层。 |
| Ingest worker | 异步摄取（分块→embedding→向量库→wiki 词条），SHA256 增量缓存，低优先级、近零待机。 |
| Graph | MVP：从 frontmatter(`tags`/`category`)+正文（标题/概念）提取节点与边，SQLite 存，JSON 供可视化；完整社区检测后置。 |
| LLM 适配层 | 封装 DeepSeek/OpenAI-compatible；统一 chat/embedding/streaming 接口；为后续 MCP/DSH 复用。 |

---

## 4. 技术栈选型（推荐 + 权衡）

### 4.1 前端：Vue3 + TypeScript + Pinia + Vite
- **理由**：原型为纯 Web 富交互（双模式/三栏拖拽/编辑器/agent 面板），Vue3 组件化契合；生态成熟；求职展示需要的精致 UI 可控。
- **替代**：Next/React（若更看重 SSR/SEO 博客）。——博客为本地个人 site，SSR 非必需，故优先 Vue3。

### 4.2 后端：FastAPI（Python）
- **理由（用户确认）**：FastAPI 在企业/后端生态更主流；Python 在 RAG/embedding/图谱生态成熟；LanceDB 提供 Python 一等支持；REST + SSE 流式一体，`BackgroundTasks`/worker 适合异步摄取。
- **取舍（ADR）**：与前端跨语言（TS↔Python），需维护双栈；类型一致性靠 OpenAPI（FastAPI 自动生成，前端可用 `openapi-typescript` 生成 TS 客户端），弥补双语言成本。

### 4.3 Markdown 编辑器：TipTap（Vue 封装）
- 富文本 ↔ Markdown 双向，贴合个人层文章/笔记编辑与博客渲染。

### 4.4 存储与检索
| 用途 | 方案 |
|------|------|
| 个人层正文 | Markdown 文件（`~/BokeData/kb/`）+ frontmatter |
| 轻量索引/元数据/FTS/图谱 | **SQLite**（Python `sqlite3` / SQLAlchemy） |
| LLMwiki 向量 | **LanceDB**（嵌入式、与 nashsu/llm_wiki 同源；Python client，向量+过滤混合检索，本地无服务） |
| LLMwiki 词条/知识层 | Markdown wiki 页面（Raw→Wiki→Schema 思路：原始→整理后词条→schema/图谱） |

- **混合检索**：向量（LanceDB）+ 关键词（SQLite FTS5/BM25，Python `rank-bm25` 可选）加权合并。`sqlite-vec` 为极简替代，MVP 如需过渡可换。

### 4.5 LLM 适配：DeepSeek（OpenAI-compatible）或可配 provider（Python）
- 统一 chat / embedding / streaming 接口（`httpx`/`openai` SDK 均可）；embedding 缓存 + 增量索引降 token。

### 4.6 运行形态
- 前端 Vite dev / `vite build` 静态产物；后端 `uvicorn` 本地服务（`127.0.0.1:port`）。
- 脚手架：仓库根含 `web/`（Vue3）与 `server/`（FastAPI）两个子包；CLI 用 `Typer` 承担运维/摄取命令（对齐"CLI 最高权限"偏好）。
- 后续 DSH 插件 + 可选 Electron 壳，均经后端 API/MCP 复用数据，无需改架构。

### 4.7 关键依赖
- **前端**：`vue, pinia, vue-router, vite, typescript, @tiptap/vue-3, markdown-it + DOMPurify`。
- **后端**：`fastapi, uvicorn, pydantic, sqlalchemy, lancedb, rank-bm25, openai(或 httpx), typer, python-frontmatter/pyyaml`。

### 4.8 技术栈趋势校验（调研佐证 2026-08）
- **Vue3**：内容型/知识管理产品采纳度高（State of Vue 2025：93.4% 愿继续用；亚太创业公司框架占比 28%）。博客为本地个人 site，SSR/SEO 非必需，故 Vue3 优先于 Next。
- **FastAPI**：Professional Python 开发者使用率约 38%，AI/API 场景增长显著；配合 Pydantic 自动生成 OpenAPI，可与前端 `openapi-typescript` 对齐。
- **LanceDB**：嵌入式/本地优先向量库趋势上升，契合本地优先 + 低常驻；纯工具属本地知识场景合理选择。
- **MCP**：已捐给 Linux Foundation 下属 Agentic AI Foundation，成为跨厂商标准；是"把知识库暴露给智能体"的重要协议，但作为**外部访问接口**而非内部 RAG 唯一协议。

---

## 5. AI 协作与 token 消耗设计（一等公民）
1. **分块策略**：按**语义边界**切分（标题/段落/代码块/表格），保留重叠；每 chunk 携带 metadata（source_id/路径/标题/前后文/mtime）保证溯源；代码块与表格不随意截断。
2. **检索预算档位（可配置）**：
   - 检索优先：TopK 小（3–5 起）、每文档块少、只喂相关 chunk、优先缓存。
   - 质量优先：更多块 / 可读整篇，示踪 token 用量。
3. **分级上下文预算**：简单问题只喂标题+少量 chunk；复杂问题喂段落/代码块；溯源问题保留 source/chunk/行号。
4. **缓存与增量**：embedding 按内容 SHA256 缓存；检索结果短期缓存；重复摘要复用；**仅内容变化时重新向量化**（先文件级增量，再 chunk 级）。
5. **混合检索**：BM25（FTS5）+ 向量加权合并；标题/目录作轻量预筛，避免每次全库读取。
6. **工具调用**：agent 只调最小工具集；`kb_write`/`kb_remember` 走权限门（用户确认）杜绝随意写库。

## 5.1 混合检索与安全（防注入）
- **混合检索**：简单精确术语（代码/路径/标签）走 BM25，语义/概括走向量；结果合并去重。
- **提示注入隔离**：检索到的 Markdown **先转义/结构化再进 prompt**，不直接拼接外部内容；对公开博客渲染禁用内联 HTML / `dangerouslySetInnerHTML`；图片/链接 URL 白名单。
- **可观测性**：记录每次检索 query→source/chunk/score/TOPK 与每次 LLM token 用量 → 供溯源面板与 token 统计。

## 6. 性能设计
- Ingest/embedding 入 worker/队列，低优先级、近零待机；前端视图懒加载 + 组件缓存；
- SQLite 索引 + FTS 本地检索低延迟；SSE 流式输出提升感知；
- 无网络时不阻塞本地读写（离线优先）。

---

## 7. 目录结构（建议）
```
boke0.1/
  docs/{design/*, process/*}
  web/                     # Vue3 + TS
      src/{views(blog/kb), components, stores, router, api(client)}
  server/                  # FastAPI (Python)
      app/{routers, services(personal/llmwiki/rag/ai_agent/search/ingest/graph),
           llm(adapter), db, models, schemas}
      cli/                 # Typer CLI（运维/摄取）
```

---

## 8. P0 里程碑（MVP 排序）
| 里程碑 | 内容 | 演进 |
|--------|------|------|
| M1 骨架 | 单仓+LS+DB+个人层 CRUD+博客 public 投影+顶栏/双模式/三栏布局 | 架构落库 |
| M2 编辑与博客 | TipTap 编辑器、public 切换、卡片网格(文章/视频/音乐/链接)、搜索/分类/标签/分页 | 内容形态 |
| M3 LLMwiki | 上传+目录批量导入、摄取队列、向量化(LanceDB)、wiki 词条浏览+溯源 | 知识层+RAG基础 |
| M4 AI助手+RAG | agent 工具调用+溯源面板、统一检索、简单图谱、检索档位配置 | 展示核心 |

## 9. 非功能校验清单（承接需求 §8）
- [ ] 本地离线可读写；Markdown 可导出迁移
- [ ] 检索可溯源、防幻觉（来源引用强制）
- [ ] Markdown XSS 防护（DOMPurify）；对话/上下文注入隔离
- [ ] 低 CPU/内存常驻；懒加载+缓存；摄取/检索低延迟
- [ ] tsc 全绿 + 核心单测（≥80% 行覆盖，探索项目可宽）

## 10. 风险与开放项
- ~~技术栈确认~~：已确认 Vue3**(前端)+FastAPI**(后端)+LanceDB；跨语言靠 OpenAPI 生成 TS 客户端衔接（ADR 见 §4.2）。
- embedding 模型与费用：MVP 默认远端 DeepSeek；如需离线可选本地模型（性能换 token 成本）。
- LanceDB 与 sqlite-vec 取舍：MVP 可先 sqlite-vec（最简）过渡，图谱/多层筛选再上 LanceDB。
- DSH 插件（后置）：薄适配层已预留（后端 API / MCP）。

---

## 11. 与 DeepSeek Harness（dsh）的后续集成设计

> 目标：让 DeepSeek 智能体能访问本知识库（检索/读原文/沉淀/写回），成为 dsh 的插件。
> 依据调研：dsh 现 `0.1.1-rc.2`，developer preview，破坏性变更频繁；核心为 Cordis 的 `apply(ctx)` + 依赖注入 + `ctx.effect`。

### 11.1 插件化的核心机制（实测/官方视角）
- 插件 = 导出 `apply(ctx)` 的 TypeScript 模块；`inject` 声明依赖（`['tools','llm',...]`）；注册的能力随插件卸载自动清理（`ctx.effect`）。
- 暴露给模型的工具：`ctx.tools.register(defineTool({ name, description, parameters, execute }))`。
- 写回审批：`tools/pre-execute` 对写操作返回 `ask` → 用户经 `ctx.approval` 决策（官方确认）。

### 11.2 三种暴露方式（推荐：混合）
| 方式 | 说明 | 取舍 |
|------|------|------|
| **A. `ctx.tools` 直注册** | 插件内直连后端 API 或本地数据 | 耦合高、开发快 |
| **B. MCP server** | 后端提供 MCP endpoint，dsh 插件经 MCP 发现→注册工具 | 解耦最佳、被多客户端复用（Claude/Cursor 等） |
| **C. 混合（推荐）** | 现在 HTTP API 直连（快）；后续补 MCP endpoint（生态） | 分阶段低成本演进 |

### 11.3 工具面（后续插件）
`kb_search` / `kb_read` / `llmwiki_search` / `kb_remember` / `kb_write` / `blog_publish`。
- **所有返回必须带来源引用**：`source_type` + `source_id` + `source_path` + `source_content` + `source_chunk_id`（防幻觉、可追溯）。
- 写回类（`kb_write`/`kb_remember`）必须经 `tools/pre-execute` + `ctx.approval` 审批。

### 11.4 现在架构就需预留的点（MUST）
1. **后端 API 统一带 `source` 元数据**：所有 KB 检索/读取响应包含来源字段，直接复用为工具返回。
2. **知识核心独立模块**：`knowledge-core`（个人层+LLMwiki+检索+摄取）与 Web/插件解耦，二者都走同一层。
3. **预定义工具 schema**：现架构阶段定义好 JSON Schema / TS 类型，后续一键转 `defineTool` 参数或 MCP tool 描述。
4. **薄适配层 `dsh-kb-adapter`**：单独 npm 包，封装 `ctx.tools.register`/审批/旧 API 变化；版本锁定 `@deepseek-ai/cordis`、`@deepseek-ai/dsh-tools` 于 `0.1.x`。
5. **进程隔离**：dsh 插件运行在 dsh 进程内，与 Web 后端进程独立，经 HTTP/MCP 通信；不直接耦合数据存储。

### 11.5 演进路径（阶段）
1. **现在（Web 交付）**：后端暴露 REST/JSON API + source 元数据；knowledge-core 独立；工具 schema 定义完成。
2. **插件化**：新建 `dsh-kb-adapter` 包，`apply(ctx)` 注册 kb_* 工具，直连后端 API，写回走审批门。
3. **生态化**：后端新增 MCP endpoint，注册独立 MCP server，dsh 经 MCP 发现接入，承接多客户端复用。

### 11.6 风险与缓解
| 风险 | 缓解 |
|------|------|
| dsh API 破坏性变更 | 版本锁定 `0.1.x` + 适配层封装 |
| 插件与知识库耦合 | HTTP/MCP 解耦，独立进程 |
| 写回权限失控 | `tools/pre-execute` + `ctx.approval` 权限门 |
| MCP 协议演进 | MCP 为标准协议，风险低于 dsh 内部 API |