# Boke 需求定义文档（重新定义 v1）

版本：V1.0（定稿）| 日期：2026-08-28
定位：作为"知识库 + 博客"产品重定义的唯一需求基线，替代原 docs/requirements-baseline.md 中与新版冲突的旧需求。

> 状态：**V1.0 已确认**。开放问题已全部按既定倾向收敛（见 §12），可作为设计与编码输入。

## 修订记录
| 版本 | 日期 | 变更 |
|------|------|------|
| V0.1 | 2026-08-28 | 初稿（草案） |
| V1.0 | 2026-08-28 | 收敛 5 个开放问题为正式决策，定稿 |

---

## 1. 产品定位与目标

### 1.1 一句话定位
以 **Markdown 为核心的本地优先个人知识库（知识库 + 博客）**，同时以 **DeepSeek Harness 插件**形式存在：既给"人"用（独立 Web 应用，网页优先），也给"DeepSeek 智能体"用（Agent 工具 + 管理视图），让智能体真正"了解我、会用我的知识"。

### 1.2 定位要点
- **知识库是主体，博客是子集**：博客不再与知识库平级，而是"个人层知识"中可对外公开的一类（文章）。
- **单一数据、两个入口**：同一份知识数据，Web 应用负责管理/写作/展示，DSH 插件负责被智能体消费。
- **CSS/UI 无强依赖**：本需求只定义"是什么、做什么"，端/框架细节留待架构阶段。

### 1.3 目标
- 一处沉淀知识，两处消费（人用 Web，Agent 用插件）。
- 用 **RAG** 把"外来文档型加强知识"（LLMwiki）喂养给 DeepSeek，降低幻觉、提供可溯源答案。
- 博客/笔记即知识，强制 Markdown 文件化，数据不锁定、可迁移。

### 1.4 非目标（v1 明确不做）
- 多团队 / 多租户 / 个人·团队·Pro 分档。
- 独立移动端 App。
- 实时多人协作。
- 深度绑定 DSH 内部 API（只做薄适配，因为 DSH 处于 developer preview、易破坏性变更）。

---

## 2. 目标用户与场景

### 2.1 用户
单人主导的知识工作者 / 半技术个人用户，重度使用 DeepSeek 智能体（DeepSeek Harness），希望智能体基于"自己的知识"而非泛化知识作答，并能沉淀、管理这些知识。

### 2.2 核心场景
| # | 场景 | 涉及层 |
|---|------|--------|
| S1 | 在 Web 写博客 / 记笔记，自动沉淀为个人层知识 | 个人层 |
| S2 | 导入/抓取外部文档，构建 LLMwiki 增强层，随时被检索 | 增强层(RAG) |
| S3 | 在 DSH 与 DeepSeek 对话：智能体调用知识库工具，给出"带我的来源"的回答 | 插件·工具 |
| S4 | 在知识管理视图里浏览/检索/管理两层知识 | 插件·视图 |
| S5 | DeepSeek 帮忙写文章/整理知识时，读取上下文并写回知识库 | 插件·工具 |

---

## 3. 核心概念模型

```
知识库 KnowledgeBase（单人一个实例）
├── 个人层 Personal（"与我相关"，Markdown 文件落地）
│   ├── 博客文章 Article
│   ├── 笔记 Note
│   ├── 习惯 Habit / 偏好 Preference
│   └── 记忆 Memory（智能体交互沉淀，可选回写）
└── 增强层 LLMwiki（RAG 库，外来文档知识）
    └── 文档 → 分块 → 向量 → 混合检索
```

- **知识库**：顶层容器，代表某个人的全部知识。
- **个人层**：关于"我"的知识，直观可读，无需强检索。以 Markdown 文件 + frontmatter 落地，配轻量索引。
- **博客**：个人层中可公开的子集（文章→发布为博客）。
- **增强层（LLMwiki）**：需要 RAG 的外来加强知识。管线：摄取 → 分块 → embedding → 向量库；查询：向量 + 关键词混合检索，返回可引用片段。

---

## 4. 功能需求 A：独立 Web 应用（网页优先）

### A1 博客
- Markdown 文章 CRUD、分类/标签、公开/私密、渲染预览、TOC。

### A2 个人知识（博客之外）
- 笔记、习惯/喜好条目的管理；frontmatter 元数据编辑；本地索引与检索。

### A3 增强层知识库（LLMwiki）
- 文档导入：Markdown / PDF / 文本（网页抓取后置）。
- 摄取管理：分块参数、摄取状态、重新向量化。
- 对该库的问答 / 混合检索面板（带来源展示）。

### A4 统一检索
- 跨个人层 + 增强层的一次统一搜索，结果标注来源与所属层。

### A5 AI 协同（Web 内）
- 用 DeepSeek 帮写 / 总结 / 整理；可选择检索范围（个人层 / LLMwiki）作上下文；相关问答问答引文。

### A6 数据与导出
- 数据即 Markdown 文件（frontmatter 规范见 §6）；目录级备份 / 导出。

---

## 5. 功能需求 B：DeepSeek Harness 插件

> 插件 = TypeScript 模块 `apply(ctx)`，通过 `ctx.tools` 注册 Agent 工具、`ctx.router/views` 注册视图。安装 `dsh plugin add github:owner/repo`。

### B1 Agent 工具集
| 工具 | 语义 | 返回 |
|------|------|------|
| `kb_search(query, scope?)` | 跨层检索知识 | 来源列表（文件路径/文档ID + 片段） |
| `kb_read(pathOrId)` | 读取某篇原文 | Markdown 全文 |
| `llmwiki_search(query)` | RAG 混合检索增强层 | 可引用片段 |
| `kb_remember(entity)` | 沉淀一条个人记忆/偏好 | 落库确认（可回写 Markdown） |
| `kb_write(doc...)` | 智能体新建/修改一篇 Markdown 知识 | 需用户确认后的结果 |
| `blog_publish(id)` | 将个人层文章发布为公开博客（可选） | 发布状态 |

**约束**：所有检索类工具必须返回**来源引用**（路径/ID + 片段），以保证可追溯、防幻觉。

### B2 管理视图
- 在 DSH Web UI 提供"知识库"面板：浏览两层知识、统一检索、查看引文来源、快捷新建/编辑。
- 与 Web 应用共享**同一份数据**（视图与 Web 共用 Boke 后端 API，或内嵌 Boke Web）。

---

## 6. 数据与存储（高层）
- **个人层**：`~/BokeData/kb/` Markdown 文件（含 frontmatter：`id, title, type, tags, category, date, public, source, version, synced`）+ 轻量本地索引（SQLite）。
- **增强层**：原始文档 + 分块切片 + embedding 向量（本地向量存储：sqlite-vec / LanceDB 候选），embedding 由 LLM 提供方 API 生成。
- **唯一读写入口**：Boke 后端（本地服务）承担全部读写；Web 与 DS 插件皆经由它访问同一份数据。

---

## 7. 平台与架构需求（高层）
- **独立 Web**（React/Next，网页优先）：管理 + 展示入口。
- **Boke 后端**：本地/远程 API——个人层 CRUD、增强层摄取与检索、统一搜索、元数据索引。
- **DSH 插件包**：类型安全 + **薄适配层**（隔离 DSH preview 易变 API）：本地运行时直读本地数据/向量库，或经 Boke API。
- **复用现有资产**：TipTap/Markdown 编辑器、现有知识库实体与部分 API、LLM 客户端、Markdown 文件化思路。

---

## 8. 非功能需求
- **本地优先 / 可离线**：核心读写不依赖网络；仅有 AI/RAG 构建依赖在线模型。
- **隐私与发布控制**：单人默认私有，对外公开须显式操作。
- **检索质量**：混合检索 + 来源引用，可溯源、防幻觉。
- **安全**：Markdown 渲染 XSS 防护；对话/上下文注入隔离；对外内容受控。
- **可扩展**：DSH 变化经薄适配层吸收；数据格式开放（纯 Markdown）。
- **性能**：本地索引轻量、摄取/检索低延迟；低 CPU/内存常驻（个人工具需长期挂机）。

---

## 9. 与现有 Boke 的取舍
| 项 | 处理 |
|----|------|
| TipTap / Markdown 编辑器、文章与知识库实体/API、LLM 客户端 | **复用** |
| Markdown 文件化思路 | 保留并强化 |
| "博客"定位 | 收敛为"个人层可公开子集"（不再平级） |
| Agent 体系 / WebLLM Bridge / 评论 / 管理后台 / 多租户 / 跨端桌面·移动 | **裁剪 / 暂缓**，聚焦知识核心 |
| 账号体系 | 降为单人本地（保留轻量身份概念） |

---

## 10. 范围与优先级（MVP 排定）
- **P0 / MVP**：个人层 Markdown 知识库 + 简单博客 + 基础 RAG(LLMwiki) + 统一检索 + DSH 插件（`kb_search / kb_read / llmwiki_search` 三工具 + 1 个管理视图）。
- **P1**：智能体写回与记忆（`kb_remember / kb_write`）、混合检索增强、知识图谱可视化。
- **P2**：网页抓取、批量导入、AI 协作文稿、博客发布管理。

---

## 11. 验收标准（建议）
1. 在 DSH 对话中，DeepSeek 能引用"我的博客/偏好"作答，并附来源路径/片段。
2. LLMwiki 检索能带回切题文档片段供 DeepSeek 作为依据。
3. Web 应用与 DSH 插件看到同一份 Markdown 数据，改动互通。
4. 全部数据以标准 Markdown 文件存在，可脱离系统导出。
5. tsc 全绿 + 核心函数单测通过（沿用现有质量基线）。

---

## 附录 A：DSH 技术要点（调研快照）
- DeepSeek Harness = DeepSeek 开源智能体框架（`deepseek-ai/deepseek-harness`，MIT），"万物皆插件"，底层 Cordis；`npx @deepseek-ai/dsh web` 启动到 `127.0.0.1:3080`。
- 插件即导出 `apply(ctx)` 的 TS 模块；`ctx` 注册事件/工具/命令/服务/视图/MCP；可 `inject` 依赖 `tools`、`llm` 等服务。
- 安装：`dsh plugin add github:owner/repo`；已被安装到 `config`。
- ⚠️ developer preview（当前 `0.1.0-rc.8`），会破坏性变更——必须经薄适配层隔离。

## 附录 B：数据模型 / frontmatter 参考
```yaml
---
id: uuid
title: 标题
type: article | note | habit | preference | memory
tags: [标签]
category: 分类
date: 2026-08-28
public: false
source: human | ai | web
version: 1
synced: false
---
```
（增强层文档另有 `chunks` / `embedding` 元数据，存于向量库。）

---

## 12. 已确认决策（V1.0 定稿）

| # | 待定问题 | 最终决策 |
|---|----------|----------|
| D1 | 博客文章与个人层笔记是否同一编辑器 | **是**：同一 Markdown 编辑器实例，仅靠 frontmatter `public: true` 区分为"公开博客" |
| D2 | "偏好/习惯"是否需要独立实体 | **否**：统一为带 `type` 的笔记（`type: preference | habit`），不设独立实体 |
| D3 | RAG 增强层导入范围 | **上传文档进 MVP**（Markdown/PDF/文本）；网页抓取后置到 P2 |
| D4 | DSH 管理视图实现方式 | **先用 Boke Web 内嵌 iframe 复用**；DSH 原生视图组件作为后续增强 |
| D5 | 现有 NestJS 后端处理 | **复用改造**：留核心（知识/检索/AI），裁剪非核心模块；不新建后端 |

> 备注：D5 与 §9 的取舍一致 —— 复用编辑器与知识资产，收敛定位、裁剪跨端/多租户/评论/管理后台等。