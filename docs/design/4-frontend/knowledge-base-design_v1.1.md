---
title: 知识库设计 · v1.2
type: 设计文档
status: 生效
date: 2026-11-19
related: [knowledge-base-redesign_v1.0.md, page-structure-and-effects_v1.0.md, ai-agent-design_v1.0.md]
---

# 知识库设计（v1.2）

> 本文是知识库的**设计基线**：讲清「它是什么、为什么这样分层、Agent 在其中承担什么」。
> v1.0 是审计稿，v1.1 起改为设计文档——不再罗列待你回答的问题，而是给出已定方案与待演进项。
> v1.2（2026-11-19）：校正收集归一化（原始文件 + `collect_md/` 派生 Markdown 双产物），新增 §10「系统框架全景」。
> 实现细节以源码与 `knowledge-base-redesign_v1.0.md` 为准。

---

## 1. 定位

**前台是作品，后台是工厂。**

- 前台（博客）：只展示 `public` 知识，追求阅读体验与个人风格。
- 后台（知识库）：管理「我写的 / 我捡的 / 机器整理的」三类素材，追求分类效率与可追溯。
- 唯一的桥：**发布**。素材只有被明确 publish 才进入前台。
- Agent 的角色：工厂里的**工段长**，不替代作者判断，负责搬运、整理、检索、起草与校验。

---

## 2. 五条设计原则

| 原则 | 含义 | 落地 |
| --- | --- | --- |
| **文件是事实源** | 磁盘上的 Markdown / 原文件就是真相，数据库是可重建索引 | 删库可重建；manifest hash 增量；编辑直接写盘 |
| **分组即心智** | 记录 / 收集 / LLM Wiki 是三种「我与内容的关系」 | 左栏三组各自独立：文件夹、计数、右键、中栏视图 |
| **层级即路径** | 文件系统有层级，界面就该表达层级 | 记录用 `parentId` 元数据树；收集 / 词条用真实目录路径树；左栏可展开收起 |
| **原地完成** | 能在一屏内做的事不跳页 | 备注就地编辑、歌单浮层可切歌、右键菜单承载全部文件操作 |
| **人确认机器整理** | 机器只做可回滚的加工，是否「成为知识」由人决定 | LLM Wiki 两阶段：直切 → 确认编译；写回工具走 HITL |

> v1.0 的「层级不超过两层」已废除：目录本来就是树，强行压平只会让深层内容「能建但看不见」。
> 现在统一为树，深度由用户决定，界面用缩进 + 折叠箭头表达。

---

## 3. 信息架构

### 3.1 左栏（四分组）

```
记录（我写的）            收集（不是我写的）        LLM Wiki（整理过的）        设置
├ 已发布 ▸ 总览          ├ 文件夹 A                ├ 文件夹 A                  ├ 个性化
│   └ 文件夹树（可折叠）    │  └ 子文件夹 B           │  └ 子文件夹 B            ├ 账号
├ 未发布 ▸ 总览          └ 未归类                  └ 未归类                    ├ AI 设置
│   └ 文件夹树（同上）                                                         ├ 检索与生成
└ 未归类                                                                      └ 知识编译
```

- **记录**：按发布态分区；每区顶部是总览大文件夹（跨文件夹聚合，标题行可折叠），下方是同一棵文件夹树。
  同一文件夹在两区各出现一次，计数**只算本态**且**含整棵子树**。
- **收集 / 词条**：真实目录树，按路径段渲染层级；后端只返回「直属文件数」，父级计数在前端沿祖先链聚合为子树量。
- **未归类**：固定存在、不可删不改名；删文件夹后条目自动回落，是防误操作的兜底。
- **展开状态**：默认展开，显式收起后记忆在本次会话；新建子文件夹时自动展开父级。

### 3.2 中栏（一次只做一件事）

| 场景 | 中栏 | 顶栏 |
| --- | --- | --- |
| 文件夹浏览 | 条目列表 / 网格 / 时间线 | 面包屑 + 搜索 + 排序 + 视图 + 组内动作 |
| 记录编辑 | Milkdown 编辑器 | 返回 + 标题 + 保存态 + 发布开关 |
| 收集预览 | 按 `kind` 分派：图片/音视频原生、PDF iframe、HTML `sandbox` iframe、Office 结构化（docx 标题段落表格 / xlsx 页签表格 / pptx 分页）、文本 Markdown | 格式徽标 + 文件名 + 文件夹与大小 + 下载 |
| 词条阅读 | 渲染后的 wiki 正文 | 返回 + 标题 + 编辑 / 删除 |
| 知识地图 | 关系图 | 同浏览态，隐藏搜索 / 排序 / 视图 |

**列表行信息层级（v1.1）**：

1. 第一行：标题（主）＋ 状态徽标（记录为已发布/草稿）。
2. 第二行：分类、格式、大小、子路径等**元信息胶囊**；标签用品牌色胶囊二次区分；**备注**（左侧品牌细条 + 「备注」字样，单行省略）作为本行末尾项，不单独占行。
3. 第三行：摘要（列表一行、网格两行）；有备注时摘要仍在第三行。
4. 右侧固定信息列：时间（等宽数字）＋ 备注按钮；数字纵向对齐，扫读不跳动。备注也可右键条目直接添加。

**第62轮**：两区标题行可折叠；子文件夹改为 IDE 式紧凑行（22px、无逐行卡片描边）；返回按钮改主题实底；歌单浮层删除标题行、歌单切换置顶，并在音量左侧提供「打开播放器」。

**第63轮**：左栏行高回归根因是类名冲突（`.fdir-caret.empty` 被全局空状态 `.empty` 命中），占位箭头改名 `.blank`；备注并入元信息行；收集预览改为按 `kind` 分派的独立组件（图片/音视频/PDF/HTML/Office/文本/二进制），Office 走后端零依赖结构化提取，收集目录同时放开图片与音视频后缀。

### 3.3 右栏（上下文辅助）

| 页签 | 出现条件 | 作用 |
| --- | --- | --- |
| 目录 | 仅打开有正文的文档 | 跳转到标题 |
| 同文件夹 | 收集预览时 | 就地切换上级文件夹其他文件 |
| 关联 | 有引用 / 被引用时 | 反向链接 |
| AI 对话 | 常驻 | 以当前内容为上下文提问 |
| 推荐 | 有相似内容时 | 相关内容 |

> 文件夹浏览态不出现「目录」：那时没有正文，空目录页只是噪音。

---

## 4. 三条内容流水线

### 4.1 记录

```
新建 → 编辑（Markdown 即时落盘）→ 保存 → 索引增量重建 → 决定是否发布
```

发布态是**文档属性**而非文件夹属性；文件夹只是 `doc_meta.folder` + `parentId`，不改磁盘结构。

### 4.2 收集

```
上传 / 网页收藏 / 文件夹导入
  → 原始文件（事实源，只读，collect/**）
  → 首次打开详情时懒转换 → 派生 Markdown（collect_md/** 镜像，可重建）
  → 详情双页签「原始预览 / Markdown」
  → 可选：转存为记录 / 摄入 LLMwiki
```

- 原始文件永不改写；派生 md 保留 `source_path/source_format/source_hash/converted_at`，按源文件 mtime 判过期。
- 状态机：`native`（本身是 md/txt）/ `ready` / `missing`（待转）/ `unsupported`（图片、音视频、旧二进制）/ `error`。
- 支持 docx/pptx/xlsx（复用 `office_preview` 零依赖提取）、csv、pdf（pypdf）、html、weblink；图片与音视频只作附件，不进 RAG。
- 转存为记录、摄入 LLMwiki 都先取归一化正文，保证「记录与收集是同一类原料」。

### 4.3 LLM Wiki

```
原始文档 → 零 token 直切（pending_compile）→ 人确认 → structured output 编译 → 阅读 / 图谱
```

`doc_id = hash(绝对路径)`，移动 / 重命名目录必须迁移派生索引；已具备 `_migrate_doc_id`。

---

## 5. 数据与索引

```
磁盘（事实源）                          SQLite boke.db（派生索引，可删可重建）
DATA_ROOT/kb/**/*.md              →    documents + chunks（kind=personal） + fts5_docs
DATA_ROOT/collect/**              →    documents（kind=collect，原始文件只读）
DATA_ROOT/collect_md/**/*.md      →    不单独入索引：归一化镜像，供转记录/摄入
DATA_ROOT/llmwiki/raw/**          →    llmwiki_docs（status）+ fts5_wiki_raw
DATA_ROOT/llmwiki/wiki/**         →    llmwiki_docs（status=compiled）+ chunks（kind=compiled）
                                  →    chunks（FTS5 + 向量 BLOB）+ index_manifest(hash) + graph_nodes/edges
```

- 检索链路：个人层 FTS5(BM25)；LLMwiki 向量余弦 + FTS5 → RRF 融合 → `superseded` 剔除 → 编译块优先 → LLM 带引用合成。
- 备注当前存前端 localStorage（`boke-kb-notes`，键 `group:key`）：属个人批注，不进入事实源。

---

## 6. 交互与视觉规范（v1.1 增补）

| 规范 | 约定 |
| --- | --- |
| 文件夹操作 | 全部收进**右键菜单**：新建子文件夹 / 新建文件 / 重命名 / 删除；行内不放常驻「×」 |
| 新建子文件夹 | 右键哪个文件夹，输入框就出现在它下方并缩进一级，落点可见 |
| 输入框 | 统一 32px 高、10px 圆角、聚焦品牌环；不再复用 22px 的临时小输入 |
| 提示框 | 全站 `title` 统一由 `utils/tooltip.ts` 接管：MutationObserver 把 `title` 搬成 `data-tip`，自绘圆角气泡，**不允许系统原生提示漏出** |
| 删除确认 | 统一 `ConfirmDialog` 并 Teleport 到 body（玻璃 / 滚动容器会裁剪 fixed 层） |
| 返回 | 统一主题色实底按钮（编辑器 / 阅读 / 收集预览 `.back-btn`；博客文章与博客主区 `btn-primary`），文案统一「返回」 |
| 拖拽 | 中栏条目可拖入左栏文件夹，只允许同组，跨组拒绝 |
| 辅助说明 | 布局能表达的就不写文案；设置页只保留「不写会误操作」的提示 |

**四图层**：L1 背景 / L2 区域面 / L3 容器面 / L4 浮层；文字不参与通透度，只调背景与描边。
知识库另有 `--kb-frame` / `--kb-inner` / `--kb-tile` 三条边界令牌——用边界表达结构，不给面板染色。

---

## 7. Agent 能力与架构

### 7.1 能力边界

Agent **做**：检索、阅读、盘点、起草、改写、摘要、归类建议、把素材摄入/移出 LLM Wiki、编译词条。
Agent **不做**：未经确认的删除、发布、跨组搬运；不编写无来源的事实；不直接操作数据库。

### 7.2 能力矩阵

| 角色（skill） | 面向场景 | 读工具 | 写工具 | 需确认 |
| --- | --- | --- | --- | --- |
| `general_qa` 知识问答 | 跨库提问、找依据 | `kb_search` `kb_read` | — | 否 |
| `wiki_maintain` 词条管理员 | 盘点整理日志、摄入/移出 | `ledger_status` `kb_list` `wiki_search` `wiki_read` `kb_read` | `kb_ingest_into_wiki` `kb_evict_from_wiki` | 是 |
| `summarize` 摘要 | 单篇/多篇结构化摘要 | `kb_read` `wiki_read` | — | 否 |
| `writing` 写作助手 | 润色、续写、纠错、翻译 | `kb_read` | **规划中**：`doc_update_draft` | 是 |
| `organize` 组织助手（规划） | 文件夹建议、批量归类、域发现 | `kb_list` `ledger_status` | `folder_create` `doc_move` `domain_assign` | 是 |

现有实现：`server/app/ai/skills.py` 定义 skill → 工具子集与系统提示，`langgraph_agent.py` 按 skill 编译 agent，
写工具通过 `WRITE_TOOLS` 标记并在 `agent_hitl` 开启时以 `interrupt_before=["tools"]` 挂起等待确认。

### 7.3 分层架构

```
┌──────────────────────────────────────────────────────────────┐
│ 交互层  右栏对话 / 编辑器内联 / 列表批量操作（同一个 run 协议）      │
├──────────────────────────────────────────────────────────────┤
│ 编排层  Router(意图→skill) → Planner(步骤) → Executor(工具)     │
│        → Verifier(来源/格式) → Responder(流式回答)              │
├──────────────────────────────────────────────────────────────┤
│ 能力层  检索 · 读写 · 目录 · 摄入/编译 · 发布 · 摘要 · 归类       │
│        （统一 Tool 契约：name / schema / risk / scope）          │
├──────────────────────────────────────────────────────────────┤
│ 模型层  ChatOpenAI（可换 base_url / model）· Embedding · Rerank  │
├──────────────────────────────────────────────────────────────┤
│ 记忆层  会话记忆 · FTS/向量知识 · 项目记忆 · 用户偏好             │
├──────────────────────────────────────────────────────────────┤
│ 约束层  鉴权(作者/读者) · 作用域 · HITL · token/步数预算 · 审计   │
└──────────────────────────────────────────────────────────────┘
```

**关键分工**：

- **Router 只做选择**：显式 skill 优先；否则按 `scope`（llmwiki / collect / personal）推导，不额外花 token。
- **Planner 只做拆解**：一步能答的绝不拆成三步；拆解结果必须落到工具名，不能是自由文本计划。
- **Verifier 只做否决**：回答没有来源、越权写入、超出作用域时中止并解释原因。
- **Responder 只做表达**：流式输出 + `sources` 引用；不允许补写工具没返回的内容。

### 7.4 工具契约

| 字段 | 说明 |
| --- | --- |
| `name` | 动词_名词，全库唯一 |
| `schema` | 必填参数最小化；枚举值内联注释 |
| `risk` | `read` / `write` / `destroy`；`destroy` 必须 HITL |
| `scope` | `personal` / `collect` / `llmwiki` / `any`，越界直接拒绝 |
| `returns` | 文本 + 结构化 `sources`；失败返回可读原因而非抛栈 |

写工具统一走「预演 → 确认 → 执行」：预演返回将影响的条目清单，确认后才落盘；执行结果写审计日志。

### 7.5 运行状态机

```
idle → planning → tool_calling ⇄ observing → (await_confirm) → responding → done
                                     ↘ error → (retry≤1) → done
```

- 单次运行上限：8 步、1 次重试、可配置 token 预算。
- 每次工具调用产出事件（前端复用现有 SSE：`tool_call` / `sources` / `token`）。
- 用户可随时中止；中止后保留已完成步骤的产物，不写回半成品。

### 7.6 上下文组装

1. **焦点**：当前分组 / 文件夹 / 文档 / 选中文本（有则优先）。
2. **召回**：FTS + 向量混合检索 Top-K，按 RRF 融合、去 superseded。
3. **预算**：系统提示 < 15%，焦点原文 < 35%，检索片段 < 40%，对话历史 < 10%。
4. **裁剪**：超预算先砍历史，再砍低分片段；焦点原文最后才截断。
5. **可追溯**：每个片段带 `source_type/source_id/path`，回答末尾统一列引用。

### 7.7 权限、确认与成本

| 风险级 | 例子 | 策略 |
| --- | --- | --- |
| 读 | 检索、读文档、盘点 | 直接执行，记录审计 |
| 写 | 摄入 / 移出 / 改稿 / 归类 | 默认需确认；作者可开「自动执行低风险写」 |
| 销毁 | 删除文档 / 清空文件夹 | 必须确认，且二次校验目标非空 |

- 读者身份只允许读与问答；作者才可触发写。
- 每次运行记录：`run_id`、skill、工具序列、耗时、token、是否被确认，用于回放与调优。

### 7.8 可观测与失败处理

- 工具失败：一次重试后转为「可解释失败」，返回失败工具与原因，不编造替代结果。
- 检索空：明确说「知识库中没有」，并建议换关键词或扩大范围。
- 模型不可用：降级为纯检索结果列表，不静默失败。
- 指标：P50/P95 时延、工具成功率、引用覆盖率、确认通过率、用户中止率。

---

## 8. 演进路线

### P0（结构已定，待补实现）

1. `writing` 授予受限写工具（`doc_update_draft`），走 HITL；只改草稿，不碰已发布版本。
2. `organize` skill 落地：文件夹建议、批量归类、域归属——先出**建议清单**，确认后执行。
3. 备注若需跨设备，迁移到 `doc_meta.notes`；否则维持本地。
4. 收集目录树与词条目录树的**空目录**也要展示（当前仅展示含文件的目录）。

### P1（体验增强）

5. 图谱节点 → 词条卡 → 阅读的闭环。
6. 搜索范围切换：当前文件夹 / 当前分组 / 全库。
7. 记录软删除（`deleted_at`）与回收站。
8. 编辑器工具栏插入文字着色语法，降低记忆成本。

### P2（结构演进）

9. 三组文件夹逻辑抽公共契约（元数据树 / 真实目录树两套实现，接口统一）。
10. `doc_id` 路径派生的迁移由后端统一挂到「移动/改名」事件，而非依赖调用方。
11. 批量导入 / 重建的进度反馈。

---

## 9. 已落地对照

**第60轮**：文字着色（`==高亮==` + 五色语法）、右键菜单替代行内删除、确认弹窗 Teleport、右栏目录按场景出现、
收集 PDF/Office 预览与同文件夹切换、返回按钮统一、LLM Wiki 页签位置固定、真实目录重命名迁移索引。

**第61轮**：

1. 设置页删除多余说明文案，让分组与控件自解释。
2. 列表行信息重构：元信息胶囊、右侧时间列、就地备注（三组通用）。
3. 左栏文件夹改为可折叠树；右键新建即建子文件夹；父级计数含子树。
4. 文件夹名输入框改为 32px / 10px 圆角 / 聚焦环。
5. 全站提示框统一接管 `title`，杜绝原生方形提示。
6. 歌单浮层任意时刻可触发，顶部切歌单、底部播放控制。
7. 本文档由审计稿升级为设计文档，并新增 Agent 能力与架构设计。

---

## 10. 系统框架全景（v1.2 校订 · 以当前代码为准）

> 本章回答「知识库现在由哪些部分组成、数据怎么流、边界在哪」。
> 前端：`web/src/kb/*`；后端：`server/app/knowledge/*`、`server/app/routers/{collect,llmwiki,search,graph,eval,domains}.py`。

### 10.1 三条主线：同一类原料，不同来源

| 主线 | 定义 | 事实源位置 | 进入 LLMwiki 的方式 |
| --- | --- | --- | --- |
| 记录 | 用户自己写的 md 文档 | `DATA_ROOT/kb/<category>/*.md` | 阅读页「摄入 LLMwiki」/ 工具 `kb_ingest_into_wiki` |
| 收集 | 他人文档或已有文件，经归一化变成可读 md | 原始文件 `DATA_ROOT/collect/**`；派生 `DATA_ROOT/collect_md/**` | 详情页「摄入 LLMwiki」/ 工具 |
| LLMwiki | 面向 RAG/图谱的增强层 | `DATA_ROOT/llmwiki/raw/**`（原料）+ `wiki/**`（编译词条） | 本身就是终点 |

统一原则：**原始文件只读，派生物可重建**。记录与收集都是 LLMwiki 的上游原料，摄入时统一转成 `<stem>.md` 落入 `raw/`，因此双轨状态与血缘都按 stem 对齐。

### 10.2 收集归一化（`normalize_service.py`）

```
collect/**（原始文件，只读）
   │ 首次打开详情 / 手动 force
   ▼
ensure_markdown(rel) → collect_md/<同相对路径>.md（带 frontmatter）
```

- 状态机：`native`（md/txt 本身可读）、`ready`（已转换）、`missing`（尚未转换）、`unsupported`（图片/音视频/旧二进制）、`error`（转换失败，带 reason）。
- 转换器：docx/pptx/xlsx → `office_preview`；csv → 标准库（utf-8-sig/utf-8/gb18030 依次尝试）；pdf → `pypdf`（空文本判为扫描件）；html → 去 script/style/svg 后标题/列表/表格转 md；weblink → 元数据 + 6s 超时抓正文，失败静默回落。
- frontmatter：`title/source_path/source_format/converter/converted_at/source_hash/source_kind=collect`。
- 过期判定：源文件 mtime 晚于镜像即重转；文件夹移动/重命名/删除时同步搬运镜像，失败静默（下次打开会重转）。
- 安全：`_src()` 校验解析后路径必须位于 `collect_dir` 内。

### 10.3 LLMwiki 管线

```
raw/** ──ingest_item──► raw_cut 块（kind=raw_cut）
   │                       ├─ 表格类（xlsx/csv）：结构化直切，status=ready
   │                       ├─ 文字类：直切后 status=pending_compile（等确认）
   │                       └─ track='raw_cut'：强制只直切，status=ready
   ▼ 用户确认
compile_doc ──LLM structured output──► wiki/**/<title>-<id6>.md（status=compiled）
   │                                        └─ 正文再切为 kind=compiled 块（主检索对象）
   └─ 同源 raw_cut 标记 superseded（防重复召回）
```

- 文档状态：`indexing / ready / pending_compile / compiled / failed`；失败保留 `error` 与原文，可重试。
- 编译 Schema（`WIKI_SCHEMA`）：`title/summary/type/category/aliases/confidence/sections/key_points/tags/links/source_note`，约束区间可由 `compile_advanced` 覆盖（`schema_manifest()` 暴露给设置页）。
- 幂等：`body_hash` 未变则跳过重切；`compiled_hash` 未变则跳过重编译；`index_manifest` 记录文件级 hash。
- 血缘：`llmwiki_service._origin_of()` 按 stem 回溯到记录（`kb-` 前缀）或收集相对路径，供 `/docs/{id}/lineage` 与前端展示。

### 10.4 分块、索引与检索

| 层 | 实现 |
| --- | --- |
| 分块器 | `chunkers/`：`fixed_window` / `markdown_structural` / `recursive` / `semantic`，按文档类型选择；默认窗口 `chunk_size=600`，重叠可配 |
| 向量 | `embedder`：`RemoteEmbedder`（有 Key + `embedding_model`）否则 `HashEmbedder`；维度 `vector_dim=128` |
| 向量存储 | `storage/`：当前仅 `bruteforce` 全量余弦；`sqlite_vec` 为预留（选了会告警回退） |
| 关键词 | 个人层 `fts5_docs`；Wiki 原料 `fts5_wiki_raw`；chunk 级 BM25 |
| 融合 | `retriever/rrf.py`：BM25 + 向量排名做 RRF；`compiled` 优先于 `raw_cut`，`superseded` 剔除 |
| 图谱 | `graph_nodes/graph_edges` + `retriever/graph.py`；`/api/graph` 提供全图与按域子图 |
| 检索模式 | `fast`（k≤3）/ `balanced`（默认）/ `quality`（k≥8）；另有 `min_score` 阈值 |

重要事实：**个人层（记录）目前只走 FTS5 关键词**，向量召回只作用于 LLMwiki；因此「语义搜记录」尚不成立，属于下一步演进项。

### 10.5 目录模型与迁移

| 主线 | 目录模型 | 移动/改名行为 |
| --- | --- | --- |
| 记录 | 逻辑树：`doc_meta.folder` + `parentId`，磁盘只有 category 目录 | 只改元数据，不动文件 |
| 收集 | 真实子目录（`fs_folders` 安全层） | 同步搬 `collect_md` 镜像 |
| LLMwiki | 真实子目录 `raw/**` | `doc_id` 随路径派生，移动走 `_migrate_doc_id` 迁移派生索引 |

`fs_folders.py` 负责真实目录的创建、重命名、删除与路径校验（禁止越出根目录）。

### 10.6 SQLite 派生表（知识库相关）

`documents`、`chunks`、`fts5_docs`、`fts5_wiki_raw`、`llmwiki_docs`、`graph_nodes`、`graph_edges`、`index_manifest`、`index_meta`、`rebuild_logs`、`domains`、`domain_members`、`domain_edges`、`tags`、`entry_tags`、`links`、`domain_discovery_runs`（另含用户/评论/音乐等业务表）。

重建策略：`rebuild_on_startup=True`（默认）在启动后台增量重建；`index_manifest` 按 hash 判断增量；`rebuild_logs` 记录批次结果。数据库可整体删除后由 md 重建。

### 10.7 API 契约（作者权限，除公开检索外）

| 组 | 端点 |
| --- | --- |
| 收集 | `GET /api/collect`、`GET/POST/DELETE /api/collect/folders`、`POST /api/collect/folders/rename`、`POST /api/collect/move`、`GET /api/collect/content`、`POST /api/collect/normalize`、`POST /api/collect/upload`、`POST /api/collect/web`、`POST /api/collect/import`、`POST /api/collect/to-wiki`、`GET /api/collect/raw` |
| LLMwiki | `GET /api/llmwiki/schema`、`GET /api/llmwiki/docs`、`GET /api/llmwiki/docs/{id}/detail`、`GET /api/llmwiki/docs/{id}/lineage`、`POST /api/llmwiki/ingest`、`POST /api/llmwiki/ingest-folder`、`POST /api/llmwiki/docs/{id}/compile`、`POST /api/llmwiki/compile-docs`、`POST /api/llmwiki/docs/{id}/reingest`、`POST /api/llmwiki/docs/{id}/move`、`DELETE /api/llmwiki/docs/{id}`、`GET/POST/DELETE /api/llmwiki/folders`、`GET /api/llmwiki/wiki` |
| 检索/图谱/评测 | `GET /api/search`、`GET /api/graph`、`GET /api/graph/domains`、`POST /api/graph/rebuild`、`GET /api/eval/{health,quality,metrics,eval-set}` |
| 域 | `/api/domains`（域发现与成员查询） |

`/api/search` 与博客读接口对匿名开放（仅公开内容）；知识库浏览、摄入、编译均要求作者。

### 10.8 前端信息架构

```
KbView（域切换器）
├─ KbLeft      文件夹/域导航：记录（已发布 / 未发布 / 未归类）、收集、LLMwiki
├─ KbMid       中区
│   ├─ KbTopBar（52px 顶栏：面包屑 + 命令左置）
│   ├─ KbExplorer（浏览态：列表 / 网格 / 时间线）
│   └─ 二级详情（KbDetailBar）：记录编辑/阅读、收集双页签、词条阅读、图谱
└─ KbRight     上下文面板：目录 / 同文件夹 / 正文 / AI 对话（按场景条件出现）
```

- 三种视图信息密度不同：列表重元信息、网格重体积与名称、时间线重日期与发布态。
- 文件夹操作全走右键；中栏条目可拖入左栏同类文件夹（跨组拒绝）。
- 收集详情：`原始预览 / Markdown` 双页签，Markdown 页签懒转换并显示状态；记录阅读页与收集详情都有「摄入 LLMwiki」。
- 图谱：`KnowledgeMap` 懒加载，LLMwiki 域常驻入口。

### 10.9 评测体系（`knowledge/evaluator/`）

| 维度 | 含义 |
| --- | --- |
| `D1_coverage` | 索引覆盖率（文档/分块是否齐全） |
| `D2_freshness` | 陈旧度（md 变更到索引更新的滞后） |
| `D3_connectivity` | 图谱连通度 |
| `D4_retrieval` | 评估集上的检索指标（BM25 / 向量 / 混合） |
| `D5_cohesion` | 域内聚度 |
| `D6_separation` | 域间分离度 |

全部只读、零 LLM；数据不足时该维度 `value=None`，不抛异常。另有 `health.py` 报告存储后端、分块参数与索引健康。

### 10.10 已知限制与演进项

1. **记录无语义检索**：个人层仅 FTS5；向量只覆盖 LLMwiki。
2. **`sqlite_vec` 未落地**：配置可选项但运行时回退 `bruteforce`，大数据量下检索为 O(n)。
3. **Hash embedding 兜底**：无 Key 时为字符哈希向量，只能做近似相似，不宜作为效果评估依据。
4. **远程 embedding 维度固定 128**：与真实模型维度不一致时只比较重叠维度。
5. **扫描件/图片不 OCR**：PDF 空文本直接判失败；图片与音视频 `unsupported`。
6. **网页抓取尽力而为**：6s 超时、2MB 上限，失败只保留元数据。
7. **归一化镜像不进索引**：`collect_md` 仅作转存/摄入来源，不单独可检索。
8. **列表状态是快照**：`md_status` 来自清单接口，转换后需重拉列表刷新。
9. **收集与记录的血缘按 stem**：同名不同目录会歧义，后续应改为显式 source_id。
