---
title: 知识库演进计划 · v1.0
type: 设计文档
status: 现行草案（P1 记忆 v1 已实施；P0 部分；P2–P4 暂缓——用户 2026-11-27 确认，待试点语料 / golden set / MCP 契约具备后重启）
date: 2026-11-20
related: [knowledge-system-blueprint_v1.0.md, knowledge-base-design_v1.1.md, ai-agent-design_v1.0.md]
---

# 知识库演进计划（v1.0）

> 这份文档回答三个问题：
> 1）知识库到底为什么存在；2）为了「外置专家 + 更懂我 + 换模型也能用」，架构要怎么改；3）怎么评估它真的变好了。
>
> 结论先行：**知识库不是「给大模型查资料的文档堆」，而是三层资产——可验证的专家知识、可演化的个人模型、可移植的上下文层。**
> 检索只是读取方式之一；真正的价值在「编译后的结构化知识 + 带来源与时间的记忆 + 与模型无关的接口」。

---

## 1. 定位：知识库的三个产品职责

| 职责 | 回答的问题 | 典型使用 | 成功标准 |
| --- | --- | --- | --- |
| **A. 外置专家知识** | 「关于心理学/推理模型，可靠的结论是什么？」 | 写文章、做判断、学习新领域 | 引用可核验、结论不过时、跨来源一致 |
| **B. 个人模型** | 「我是谁、我做过什么决定、我偏好什么？」 | 写作风格、决策复盘、项目延续 | 换会话/换模型仍「记得我」，且能说清依据 |
| **C. 可移植上下文层** | 「换一个模型，怎么让它立刻适应我？」 | 切模型、接 MCP 客户端、导出 | 同一套检索/记忆/编译产物，跨模型效果稳定 |

三者共享一条底座：**事实源（Markdown）→ 归一化 → 原子知识 → 编译词条 → 记忆/图谱 → 接口**。
区别只在「写入策略、时效要求、评估口径」。

### 1.1 不做什么

- 不做「把所有文档塞进向量库再相似度搜索」的单层 RAG：它无法表达冲突、时效、个人偏好与推理链。
- 不做全量 GraphRAG 社区摘要：索引成本约为向量 RAG 的千倍量级，当前收益不匹配。
- 不做多租户/多人协作记忆：单用户本地优先，复杂度不值。
- 不把「微调」当第一选择：先用检索 + 编译 + 记忆解决适配；微调是最后手段。

---

## 2. 参考项目与借鉴点

### 2.1 Agent 记忆系统

| 项目 | 核心机制 | 借鉴到本项目 |
| --- | --- | --- |
| **Letta / MemGPT** | core（常驻块）/ recall（消息史）/ archival（归档）；sleep-time 后台重整 | 「个人档案块」常驻提示；夜间巩固任务 |
| **Mem0** | 抽取 → LLM 判 `ADD/UPDATE/DELETE/NOOP`；hash 去重；history 审计 | 记忆写入四动作；删除只失效不物理删 |
| **Zep / Graphiti** | 时序知识图谱；事实带 `valid_at/invalid_at` 与系统时间 | 记忆条目双时间轴，支持「当时是什么」 |
| **Cognee** | ECL：抽取→认知化→加载；`remember/recall/forget/improve` | 统一记忆 API 四动词；provenance 落库 |
| **A-MEM** | 原子笔记 + 关键词/标签/上下文/双向链接；新记忆可改写旧记忆 | 原子笔记与链接；「记忆演化」而不是只追加 |
| **HippoRAG 2** | 实体图 + Personalized PageRank 做联想检索 | 复用现有图谱做 PPR 扩散，补「多跳联想」 |
| **LlamaIndex / LangGraph / Claude Memory** | 短期 thread + 长期 namespace/文件；token 阈值 flush | 会话摘要 + 文件式记忆（贴合 Markdown 事实源） |

参考：<https://github.com/letta-ai/letta>、<https://github.com/mem0ai/mem0>、<https://github.com/getzep/graphiti>、<https://github.com/topoteretes/cognee>、<https://github.com/agiresearch/A-mem>、<https://github.com/OSU-NLP-Group/HippoRAG>。

### 2.2 知识库与检索

| 项目 | 核心机制 | 借鉴到本项目 |
| --- | --- | --- |
| **RAGFlow** | DeepDoc 解析、可人工干预 chunk、引用可回跳 | 编译词条可编辑、引用定位到段落 |
| **Khoj** | 个人第二大脑、增量同步、本地/在线模型切换 | 增量索引、模型可切换 |
| **AnythingLLM** | 工作区隔离、文件级向量缓存 | 专家域隔离、按文件 hash 复用向量 |
| **LightRAG** | 图增量合并、双层检索、查询成本低 | 图谱增量更新，不做全量重建 |
| **MS GraphRAG** | 社区摘要 + global 查询 | 仅在「全局主题」需求明确时再做 |
| **RAGAS / TruLens / Phoenix** | context precision/recall、faithfulness、逐句归因 | 离线评估集 + 端到端指标 + trace |
| **MCP / Context Pack** | 把知识暴露为工具，客户端按需取用 | 模型无关接口的第一落点 |

参考：<https://github.com/infiniflow/ragflow>、<https://github.com/khoj-ai/khoj>、<https://github.com/Mintplex-Labs/anything-llm>、<https://github.com/HKUDS/LightRAG>、<https://github.com/microsoft/graphrag>、<https://docs.ragas.io/>。

---

## 3. 目标架构

```
L4 接口层    Boke Agent · MCP Server · Context Pack · 导出/备份
             ▲
L3 记忆层    personal profile · semantic facts · episodic events · procedural how-to
             temporal validity · confidence · provenance · consolidation
             ▲
L2 编译层    Wiki 词条（claims/evidence/links）· 域（domain）· 图谱
             ▲
L1 原子层    notes / claims / questions（可链接、可追溯、可过期）
             ▲
L0 源头层    记录 · 收集（原始+归一化）· 网页 · 对话 · 代码/项目事实
```

### 3.1 分层职责

| 层 | 输入 | 输出 | 关键约束 |
| --- | --- | --- | --- |
| L0 源头 | 用户写作、外部文档、网页 | 原始文件 + 归一化 md | 原始只读；归一化可重建 |
| L1 原子 | 归一化 md | 原子笔记/断言（claim） | 每条带 anchor（doc_id + 段落/页码） |
| L2 编译 | 原子 + 领域 schema | Wiki 词条、实体、关系 | 可重编译；保留证据链 |
| L3 记忆 | 原子 + 对话 + 行为 | 个人事实/偏好/决策/流程 | 有作用域、时效、置信度、审批 |
| L4 接口 | L2/L3 | 检索、问答、MCP、上下文包 | 模型无关、预算可控、可引用 |

### 3.2 为什么要有 L1「原子层」

现有管线是「文档 → 直切块 → 编译词条」，跳过了「断言」这一层。后果是：
- 无法表达「这句话来自哪一段、是否仍然有效」；
- 无法做冲突检测（两个来源说法不同）；
- 记忆系统没有可复用的最小单元。

原子层不需要新数据库：在 `chunks` 上增加 `kind='claim'` 与 `claim_json` 即可，或者由编译阶段产出 `claims` 表。**先做轻量版**：编译时抽取 3–8 条 claim，带 `source_anchor` 与 `confidence`，不单独建编辑器。

---

## 4. 记忆系统设计（个人模型）

### 4.1 数据模型

```sql
memory_item(
  id TEXT PRIMARY KEY,
  scope TEXT,            -- personal | expert:<domain> | project:<id> | session:<id>
  type TEXT,             -- fact | preference | decision | procedure | insight | question
  statement TEXT,        -- 一句话事实/偏好（可独立成立）
  detail TEXT,           -- 展开说明（可选）
  confidence REAL,       -- 0~1，推断类必须 < 事实类
  source_ref TEXT,       -- doc_id#anchor / conversation_id#msg / manual
  valid_from TEXT, valid_to TEXT,   -- 事实有效期（NULL=至今）
  created_at TEXT, updated_at TEXT,
  last_used_at TEXT, use_count INTEGER DEFAULT 0,
  status TEXT,           -- active | invalidated | archived
  hash TEXT,             -- 去重
  tags TEXT, domain TEXT
)

memory_edge(src_id, dst_id, relation, weight, valid_from, valid_to)
memory_history(id, memory_id, op, before_json, after_json, actor, ts)
memory_block(id, label, value, token_limit, read_only)  -- 常驻档案块
```

- **事实与推断分离**：`type=fact` 才可作为强结论；`insight/inference` 必须带 `confidence<0.8`，提示词中标注「推断」。
- **双时间轴**：`valid_from/to` 是事实时间，`created_at/updated_at` 是系统时间；冲突时关闭旧条目有效期，不删除。
- **作用域强制**：检索必须带 `scope`，专家域与个人域不得混检（除非显式 `scope=all`）。

### 4.2 写入流水线（四动作）

```
候选记忆（来自记录保存/对话/手动）
  → 规范化（一句话、去代词、保留 anchor）
  → 查重（hash + 向量 top-k + 实体）
  → LLM 判定：ADD / UPDATE / INVALIDATE / NOOP
  → 写 memory_history（append-only）
  → 更新 Markdown（memory/<scope>/<slug>.md 的 frontmatter + 正文）
  → 刷新 SQLite 派生索引
```

- **审批门**：`personal` 中 `type=fact/preference` 默认需作者确认（批量周审）；`session` 自动写入但 30 天归档；`expert` 只能由 pack 构建写入。
- **禁止自动删除**：只允许 `INVALIDATE` 或 `ARCHIVED`；物理删除仅由作者显式执行。
- **Markdown 仍是事实源**：每条记忆一个 md（frontmatter 存字段），SQLite 可重建；这样换模型/换工具都能直接读。

### 4.3 巩固、遗忘与检索

- **巩固（夜间/空闲）**：去重合并、近重复压缩、把多次同类事件归纳为偏好、标记过期。参考 Letta sleep-time。
- **遗忘**：不删除，按 `score = similarity × importance × exp(-λ·days_since_use)` 降权；`λ=0.001`（半衰期约 29 天）起步，重要事实 `importance=1` 不衰减。
- **检索**：FTS5 + 向量 + 图谱 PPR，RRF 融合后乘 recency/importance；个人档案块（`memory_block`）直接注入系统提示，token 上限 1200。
- **可解释**：回答里引用记忆时，展示「来自哪篇记录/哪次对话 + 何时 + 置信度」。

### 4.4 与现有 LLMwiki 的关系

| 现有 | 演进后 |
| --- | --- |
| `llmwiki_docs`（文档级状态） | 保留，作为 L2 编译产物 |
| `chunks`（直切/编译块） | 增加 `claim` 类型与 `anchor` |
| `graph_nodes/edges` | 增加 `valid_from/to` 与 `memory_edge` |
| 无个人模型 | 新增 `memory_*` 五张表 |
| 整理日志 ledger | 扩展为「记忆变更日志」 |

---

## 5. 外置专家层（Expert Packs）

### 5.1 Pack 是什么

一个可安装/可评估/可版本化的知识包：

```
packs/psychology/
  pack.json          # 名称、版本、领域、许可、依赖、评估阈值
  sources/           # 原始资料（只读）
  compiled/          # 编译词条（md）
  eval/qa.jsonl      # 领域评估集（问题 + gold 来源 + 要点）
  README.md          # 适用范围与免责声明
```

`pack.json` 关键字段：`id/version/domain/description/license/source_count/entry_count/eval.thresholds/min_model_capability`。

### 5.2 构建流水线

```
sources → 归一化 → 原子 claim 抽取 → 按领域 schema 编译 → 去重/冲突 → 评估集跑分 → 版本发布
```

- 领域 schema 在通用 schema 上扩展：心理学加 `theory/symptom/evidence_level`；推理模型加 `model/capability/benchmark/limitation`。
- 质量门：评估集 `recall@10 ≥ 0.75`、`faithfulness ≥ 0.85`、孤儿词条率 `< 5%` 才允许发布。
- 许可：pack 记录来源许可；不允许整本受版权保护的书进入可分发 pack（个人本地使用另论）。

### 5.3 使用方式

- 启用某 pack 后，检索默认 `scope=expert:<domain>` 或与 personal 合并（可配权重）。
- Agent 系统提示注入该域的「领域约定 + 关键术语表」。
- 评估按 pack 独立统计，避免不同领域互相稀释。

---

## 6. 模型无关：换模型也能适应

### 6.1 适配发生在哪

| 层 | 是否随模型变化 | 做法 |
| --- | --- | --- |
| 知识（L0–L3） | 不变 | 编译词条、记忆、图谱与模型解耦 |
| 检索 | 基本不变 | 同一套混合检索；embedding 模型可替换并重建索引 |
| 提示词 | 需要适配 | 模板按「模型族」版本化（DeepSeek/GPT/Claude/本地） |
| 输出格式 | 需要适配 | 结构化输出用 JSON schema；弱模型降级为「先检索后总结」 |
| 评估 | 必须分模型 | 同一评估集跑模型矩阵，记录差异 |

### 6.2 可移植接口

1. **MCP Server（首选）**：`kb_search / kb_read / wiki_read / memory_recall / memory_write(需审批) / ledger_status`。任何 MCP 客户端（Claude、Cursor、dsh）都能用。
2. **Context Pack（离线）**：给定 query + scope + token 预算，输出一个 JSON/Markdown 包（检索结果 + 记忆 + 引用），可直接粘进任意模型。
3. **导出**：`memory/` 与 `compiled/` 本身是 md，天然可迁移；提供 `export --scope --format jsonl|md`。
4. **模型能力登记**：`model_capabilities(model) → {context, json_mode, tool_calling, vision}`，用于自动降级。

### 6.3 不做微调的理由

微调解决「风格与格式」，不解决「事实与时效」；知识更新仍需检索/记忆。只有当一个模型在固定任务上长期表现不足，且评估证明是「能力」而非「知识」问题时，才考虑 LoRA。

---

## 7. 全流程与性能

### 7.1 流程与预算

| 阶段 | 触发 | 目标耗时 | 说明 |
| --- | --- | --- | --- |
| 归一化 | 首次打开收集详情 | < 2s/文件 | 已有；大文件后台化 |
| 直切/索引 | 摄入 LLMwiki | < 2s/文档 | chunk 级 hash 增量 |
| 编译 | 用户确认 | 5–20s/文档 | 1–3 次 LLM 调用；可后台队列 |
| 记忆抽取 | 保存记录/对话结束 | 异步 < 5s | 不阻塞写作 |
| 巩固 | 夜间 | 无感 | 批处理 + 限流 |
| 检索 | 每次提问 | P50 < 50ms，P95 < 200ms | 混合检索 + RRF |
| 重排（可选） | quality 模式 | +150–250ms CPU | 小 cross-encoder |
| 生成 | 每次提问 | 模型决定 | 流式 |

### 7.2 性能优化清单（按收益/成本）

1. **FTS5 + 向量 + RRF**：混合检索通常显著优于单路；RRF 的 `k` 与候选深度需用自家评估集调，不照搬默认 60。
2. **chunk ≈ 400 tokens**：避免 cross-encoder 512 截断静默丢分；编译块可更短。
3. **chunk 级内容 hash 增量**：只重嵌变化块；文件级向量缓存（AnythingLLM 做法）。
4. **候选深度 40 左右**：再加深收益很小、延迟线性上升。
5. **分层缓存**：embedding 缓存、query→结果缓存、语义缓存（相似问题命中）、提示词前缀缓存。
6. **向量后端**：10 万块以内 SQLite 暴力余弦可接受；超过再上 `sqlite-vec`/HNSW。
7. **图只做增量关系扩展**：LightRAG 式并图；全量社区摘要暂不做。
8. **后台队列**：编译、记忆抽取、巩固不占用请求线程。

### 7.3 失效与降级

- 模型不可用 → 检索仍可用，返回「有来源的摘录」而不是空白。
- embedding 不可用 → 降级 BM25 + 图谱，标记 `degraded`。
- 编译失败 → 保留 raw_cut，可检索但标注「未编译」。
- 索引落后 → 健康页显示滞后文档数，可手动重建。

---

## 8. 评估体系

### 8.1 离线评估集

- 规模：120–300 条真实 query（先 120 条起步），每条标 `gold_chunk_ids` 与 `must_have_points`。
- 分层：概念型 / 标识符型（错误码、API、版本号）/ 多跳型 / 个人型（关于我）/ 时效型（旧结论是否过期）。
- 构造：从真实使用中采样；LLM 合成只用于扩充，必须人工校准。

### 8.2 指标

| 类别 | 指标 | 目标（首版） |
| --- | --- | --- |
| 检索 | recall@10 / nDCG@10 / MRR | recall ≥ 0.80，nDCG ≥ 0.70 |
| 标识符子集 | recall@10 单独统计 | ≥ 0.85（关键词必须保留） |
| 生成 | faithfulness / citation accuracy | ≥ 0.85 / ≥ 0.90 |
| 编译 | 词条覆盖率 / 与原文一致率 / 孤儿率 / 过期率 | 覆盖 ≥ 0.80，孤儿 < 5% |
| 记忆 | 命中率 / 错误记忆率 / 过期未失效数 | 命中 ≥ 0.75，错误 < 3% |
| 个人化 | 「是否符合我的偏好/历史决策」人工评分 | ≥ 4/5 |
| 在线 | 零结果率 / 引用展开率 / 追问率 | 零结果 < 5% |
| 性能 | P50/P95 检索、增量索引耗时、单问成本 | 见 §7.1 |

### 8.3 模型矩阵

同一评估集对 DeepSeek / GPT / Claude / 本地模型各跑一遍，记录：检索无关（同一索引）、生成差异、工具调用成功率、JSON 稳定性。**换模型时看矩阵，不看单次体感。**

### 8.4 评估节奏

- 每次改检索/分块/编译 schema：跑离线集，回归门槛不通过不合并。
- 每周：抽样 20 条线上问题人工复盘。
- 每月：更新评估集（新增真实问题），淘汰过时题。

---

## 9. 实施路线

| 阶段 | 目标 | 关键产出 | 验收 |
| --- | --- | --- | --- |
| **P0 基线与仪表** | 先能度量 | 120 条评估集；检索/生成 trace；`/api/eval` 扩展；状态真实化 | 能回答「现在 recall 是多少、P95 多少」 |
| **P1 记忆 v1** | 更懂我 | `memory_*` 表、抽取管线、审批 UI、个人档案块、夜间巩固 | 连续追问能引用历史决策；错误记忆 < 3% |
| **P2 专家 Pack v1** | 外置专家 | pack 规范、构建流水线、一个试点域（心理学或推理模型）、领域评估 | 试点域 recall ≥ 0.75、faithfulness ≥ 0.85 |
| **P3 模型无关层** | 换模型可用 | MCP server（只读）、context pack 导出、模型能力登记、模型矩阵 | Claude/Cursor/dsh 可检索并引用；换模型效果可对比 |
| **P4 深化** | 质量与规模 | 小重排器、PPR 多跳、时序图谱、语义缓存、增量图 | P95 达标；多跳问题明显改善 |

依赖关系：P0 → P1/P2 可并行 → P3 → P4。

---

## 10. 风险与边界

| 风险 | 说明 | 缓解 |
| --- | --- | --- |
| 记忆污染 | 错误推断被当事实 | 事实/推断分离；审批；置信度；可追溯 |
| 提示注入 | 文档内容诱导 Agent 写记忆/写回 | 工具白名单；写回审批；内容与指令隔离标记 |
| 过期知识 | 旧结论仍被引用 | 双时间轴；过期检测；回答标注时间 |
| 成本失控 | 编译/巩固调用过多 | 增量、批处理、缓存、预算上限 |
| 评估自嗨 | 只测自己造的题 | 真实 query 采样；分层；人工校准；模型矩阵 |
| 版权 | 专家 pack 分发受版权资料 | 记录许可；只分发笔记/引用；个人本地使用例外 |
| 过度设计 | 一次上 GraphRAG/多 Agent | 按路线图，先度量再升级 |

---

## 11. 已拍板的决策（2026-11-20）

| 决策 | 结论 | 影响 |
| --- | --- | --- |
| 实施顺序 | **P0 评估基线 + P1 记忆 v1 优先** | 先有度量与个人模型，再扩专家 Pack 与接口 |
| 记忆审批强度 | **仅事实需审批**：`type=fact` 需作者确认；`preference/insight` 自动写入但带置信度与来源 | 写入管线按 type 分流；审批 UI 只处理事实队列 |
| 专家 Pack 首发 | **推理模型**（模型/能力/基准/局限） | Pack schema 优先支持 `model/capability/benchmark/limitation` 与时效字段 |
| dsh 路线 | **原生插件优先**（`dsh-kb-adapter`）；MCP 作为后续可选复用 | 需锁定 dsh 0.1.x、薄适配层隔离破坏性变更 |

### 11.1 对路线图的修订

- P2 专家 Pack 的试点领域固定为「推理模型」，评估集围绕「模型能力对比、版本差异、局限与适用场景」构造。
- P3 的接口顺序改为「原生插件 →（可选）MCP」，插件只暴露只读工具 + 写回审批，不直接操作数据库。
- 记忆管线增加 type 分流：`fact` 入审批队列；`preference/insight` 自动写入并标 `confidence`；`decision/procedure` 自动写入且必须带 `source_ref`。


---

## 12. 参考来源

- Letta / MemGPT：<https://github.com/letta-ai/letta>、<https://arxiv.org/abs/2310.08560>
- Mem0：<https://github.com/mem0ai/mem0>、<https://arxiv.org/abs/2504.19413>
- Zep / Graphiti：<https://github.com/getzep/graphiti>、<https://arxiv.org/abs/2501.13956>
- Cognee：<https://github.com/topoteretes/cognee>
- A-MEM：<https://arxiv.org/abs/2502.12110>
- HippoRAG：<https://github.com/OSU-NLP-Group/HippoRAG>、<https://arxiv.org/abs/2502.14802>
- LlamaIndex Memory：<https://developers.llamaindex.ai/python/framework/module_guides/deploying/agents/memory/>
- LangGraph Memory：<https://docs.langchain.com/oss/python/langgraph/memory>
- Claude Memory Tool：<https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool>
- RAGFlow：<https://github.com/infiniflow/ragflow>
- Khoj：<https://github.com/khoj-ai/khoj>
- AnythingLLM：<https://github.com/Mintplex-Labs/anything-llm>
- LightRAG：<https://github.com/HKUDS/LightRAG>、<https://arxiv.org/abs/2410.05779>
- MS GraphRAG：<https://github.com/microsoft/graphrag>
- RAGAS：<https://docs.ragas.io/>
- TruLens RAG Triad：<https://www.trulens.org/getting_started/core_concepts/rag_triad/>
