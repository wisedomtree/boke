# Boke 知识系统蓝图 v1.0（总纲）

> 状态：**评审稿**（含「实现方案两方案对比」与「动态域技术选型矩阵」，**待你拍板方向后再实施**，本文不含代码改动）。
> 覆盖本轮 5 项诉求：①动态域管理 ②知识库框架前沿化 ③评价体系完善并融入框架 ④综合设计文档（架构/理念/技术/两方案/框架/演进/性能/安全）⑤创新且脚踏实地。
> 关联分册：`2-architecture/knowledge-base-ia-design_v0.2.md`（信息架构细节）、`2-architecture/kb-framework-okf-git_v0.1.md`（事实源/一致性/框架抽象）、`../../archive/design/knowledge-dual-track-pipeline_v0.1.md`（精选摄入，已归档）、`deployment-and-performance-roadmap_v1.0.md`（部署与性能）。性能取舍以 `system-architecture_v2.0.md` §7 为准。
>
> **修订记录 r1（2026-10-12 评审后）**：新增 §15「事实源边界：用户意图 vs 机器推断」、§16「落地清单与验收」；修正 ——①域实体须有文件事实源 ②域与 `category` 目录解耦 ③条目归属改 chunk 级投票 ④域代际匹配与「id 不变量」 ⑤域发现与 rebuild 解耦、不进启动路径 ⑥冷启动门槛 ⑦中文分词与新依赖 ⑧检索过滤含从属域及档位交互 ⑨链接按标题解析（改名不改文） ⑩血缘只由 `superseded` 派生 ⑪域可见性 ⑫D4 弱监督的诚实标注 ⑬评估自省加冷却防振荡。
>
> **标注约定**：全文对每一项能力标注 `【复用】`（沿用现有实现）、`【新增】`（本轮全新）、`【替换】`（替换现有实现，需迁移）。

---

## 0. 为什么写这份文档（问题陈述）

现有知识库把内容按**来源**粗分三块：记录（`mine`）/ 收集（`collect`）/ LLM Wiki（`wiki`），在数据层用目录 + `documents.kind` 区分，在 UI 层用左栏分组切换（`web/src/kb/KbLeft.vue`）。这套组织方式回答的是「**谁写的**」，没有回答「**讲的是什么**」：

1. **主题不可见**：同一主题的知识散落在三个来源里，彼此不可见；
2. **无关联**：条目之间没有边，检索只能命中单条，无法「顺藤摸瓜」；
3. **硬隔离**：分区是「三选一」，不是「可归属、可交叉」的软组织；
4. **域是死的**：任何预设的内置域（如「我的知识/收件箱/编译知识」）都会随内容增长迅速失真——**域应是内容的「相变」，不是容器**。

本文给出可落地的完整设计，核心一句：**域为纲、关系为脉、动态涌现（Domain-partitioned, Relation-linked, Emergent）**。

---

## 1. 第一性原理：从目标出发

### 1.1 系统目标（不变的北极星）

> 一个**本地优先**的个人知识系统：Markdown 是唯一事实源，AI 是知识的一等消费者。

### 1.2 四条设计公理（继承项目既有哲学，不推翻）

| 公理 | 内容 | 现状印证 |
| :--- | :--- | :--- |
| **A1 事实源唯一** | 一切**需持久保留的意图**都落到磁盘文件（MD + frontmatter）；SQLite 是可重建的**派生索引** | `kb/`、`account.md`、`about.md`；`index_manifest` 是其工程化 |
| **A1′ 意图不可丢** | **域实体、人工归属、人工标签/链接、pin** 都是**用户意图**，必须落事实源；只有**机器推断**（`source=auto`）才是可重建派生（详见 §15） | 本轮新增，修正 r1 最关键一条 |
| **A2 零 token 可观测** | 健康度/评估默认不花 LLM 成本，随时可算 | `evaluator/health.py`、`metrics.py`【复用】 |
| **A3 渐进披露** | 复杂度随使用按需展开，不一次抛给用户 | 现有 `index.md` 清单、域折叠 |

### 1.3 要避免的三种失败模式

- **F1 僵化目录**：Johnny.Decimal 式手工编号 → 人肉维护、随内容失真；
- **F2 平铺混沌**：纯标签/纯图谱 → 无主轴、找不到「我关心的那块」；
- **F3 全自动黑箱**：LLM 自动归类但用户不知道为什么 → 不可信、不敢用。

设计目标即：**主轴稳定（域）+ 边界可控（人工闸门）+ 关系丰富（三张网）**。

---

## 2. 系统架构总览

### 2.1 分层架构（目标态）

```
┌───────────────────────────────────────────────────────────────┐
│ L1 应用层  Vue3 + TS + Pinia                                   │
│   博客前台(public 投影) │ 知识库后台(域视图/编辑器/图谱) │ AI 助手 │
├───────────────────────────────────────────────────────────────┤
│ L2 接口层  FastAPI routers（search/llmwiki/personal/graph/...） │
│    + 新增 domains 路由【新增】                                   │
├───────────────────────────────────────────────────────────────┤
│ L3 知识框架层  server/app/knowledge（Protocol 化，可替换）        │
│   Parser│Chunker│Embedder│VectorStorage│Retriever│Evaluator      │
│   ★ DomainDiscovery（新，独立触发）  ★ GraphStore（新）           │
│   Rebuild│Manifest│OkfIO│GitService                             │
├───────────────────────────────────────────────────────────────┤
│ L4 事实源层  Markdown 文件（kb/ collect/ llmwiki/raw+wiki/       │
│              account.md about.md eval/set.json                  │
│              ★ domains/*.md ← 域实体事实源（新））                 │
├───────────────────────────────────────────────────────────────┤
│ L5 派生索引层  boke.db：SQLite + FTS5 + sqlite-vec/bruteforce     │
│              + graph + domain_members(仅 auto)/tags/links(派生)  │
└───────────────────────────────────────────────────────────────┘
```

### 2.2 现状 → 目标：能力映射表

| 能力 | 现状 | 本轮定位 |
| :--- | :--- | :--- |
| 文档元数据/全文 | `documents` + `fts5_docs` + `fts5_wiki_raw` | 【复用】 |
| 分块与向量 | `chunks`(personal/compiled/raw_cut) + `embedder` + `vector_store` | 【复用】 |
| 检索 | `search_service.unified_search`（BM25+向量+RRF+原文兜底+`min_score`） | 【复用】并**扩展** scope/域过滤/图谱扩散 |
| 检索抽象 | `retriever/{bm25,vector,hybrid,rrf,graph}.py` | 【复用】，`graph.py` 升级为结构召回 |
| 框架抽象 | `protocols.py` 6 个 Protocol | 【复用】+【新增】2 个（DomainDiscovery/GraphStore） |
| 图谱 | `graph_service`（tag/category/topic/concept，共现边）、`graph_nodes/graph_edges` | 【复用】骨架，【替换】边生成逻辑 |
| 摄入编译 | `llmwiki_service` 两阶段、`superseded` | 【复用】 |
| 事实源一致性 | `manifest.py` + `rebuild.py` + `index_meta` + `rebuild_logs` | 【复用】 |
| 版本 | `git_service`（整库一仓） | 【复用】 |
| 评估 | `evaluator/health.py` + `metrics.py` | 【复用】+【新增】六维模型 |
| **域** | 无（仅 `kind` + `category` + 目录） | **【新增】核心**（含域实体事实源 `domains/*.md`） |
| **标签** | `documents.tags`（JSON 列） | 【替换】为派生表，前装置仍是 frontmatter |
| **双向链接** | 无 | **【新增】** |

---

## 3. 知识库理念：域为纲 · 关系为脉 · 动态涌现

### 3.1 三条主张

1. **以域为纲（Partition by Domain）**——按「讲的是什么」分区；**来源退化为条目属性**。
2. **关系为脉（Link across Domains）**——分区之间用**显式链接 + 标签 + 语义近邻 + 来源血缘**连通；分区是抽屉，链接是线。
3. **动态涌现（Emergence）**——**域不是预设容器，而是内容生长到一定密度后浮现的「相变」**；随内容变化而**生长/合并/分裂/衰减**，边界由「多信号共识 + 人工闸门」把控。

### 3.2 什么是「域」：定义与六个生命周期操作

**定义**：域 = 一组在**语义空间密集聚集、且被赋予可读名称**的条目集合。域有五个属性：

| 属性 | 说明 |
| :--- | :--- |
| **名称 name** | 可读标签（LLM 归纳或 c-TF-IDF + 用户可改） |
| **成员 members** | 条目列表，**带归属置信度**（非二元） |
| **边界可信度 stability** | 该域在当前内容下的稳定程度（0–1），低可信不自动成域 |
| **生命周期 lifecycle** | `candidate` → `active` → `merged/split/deprecated` |
| **谱系 lineage** | `parent_id`/`merged_into`：合并/分裂的来源，**可回溯**（修正 r1 新增） |

**六个生命周期操作**：

| 操作 | 触发 | 表现 |
| :--- | :--- | :--- |
| **涌现 emerge** | 未归属条目在某区域聚集达阈值 | 生成 `candidate`，左栏「建议新域」 |
| **生长 grow** | 已有域吸收近邻条目 | 成员增加，置信度重估 |
| **合并 merge** | 两域中心语义距离 < 阈值且成员高度重叠 | 建议「A+B 合并为 C」（记 `merged_into`） |
| **分裂 split** | 域内出现双峰（子簇分离度足够） | 建议「A 分裂为 A1/A2」（记 `parent_id`） |
| **衰减 decay** | 域长期无新增、成员被迁移 | 降为 `candidate` 或归档 |
| **消亡 deprecate** | 成员清空 / 用户删除 | 移除（**成员回落未归类，不删条目**） |

> **关键不变量（修正 r1）**：**域 id 是用户资产，绝不因重算而变**。全量重算只做「代际匹配」（§4.4），匹配不上的旧域标 `deprecated`、新簇标 `candidate`，绝不复用已采纳域的身份。
>
> 另一关键：**一切「涌现/合并/分裂」都是「建议」而非「事实」**——用户一键「采纳 / 忽略 / 稍后」，采纳后才写回事实源（§5.4/§15）。这解决 F3。

### 3.3 域 vs 分类 vs 标签 vs 来源（关键区分）

| 概念 | 回答 | 数量关系 | 归属 | 是否自动 | 事实源载体 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **来源 source** | 谁写的 | 条目 1 个 | 硬属性 | 否 | 目录 + `kind` |
| **域 domain** | 讲的是什么（主轴） | 1 主域 + N 从属域 | 软归属（带置信度） | 是（涌现） | `domains/*.md` + 条目 frontmatter |
| **分类 category** | 域**外**的全局目录层 | 条目 1 个 | 硬属性（**与域解耦**） | 否 | 文件路径 |
| **标签 tag** | 横切维度 | 条目 N 个 | 横切 | 半自动 | 条目 frontmatter |
| **链接 link** | 与谁相关 | N↔N | 双向图 | 半自动 | 条目 frontmatter |

> **修正 r1（重要）**：现有 `category` 是 `kb/{category}/{slug}-{id}.md` 的**全局一层目录**（[personal_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/personal_service.py#L111-L132)），**不是**域内二层。为避免破坏 `rel_path`/重建/检索，本设计**让域与目录彻底解耦**：**域只写 frontmatter，绝不改文件目录**。域内不再建「分类二层」，域内的再细分交给**子域（域谱系）或标签**。

### 3.4 借鉴的成熟范式（取其神，不照搬）

| 范式 | 借鉴点 | 不照搬处 |
| :--- | :--- | :--- |
| **Zettelkasten / Obsidian** | 原子条目 + 双向链接 + 图谱，结构「涌现」 | 不取「扁平无分区」，域提供稳定主轴 |
| **GraphRAG / Leiden 社区检测** | 社区发现切「语义簇」并可摘要 | 不取「全 LLM 抽实体」（成本/噪音），先用向量密度 |
| **BERTopic / HDBSCAN** | 无需预设 k、可发现新主题、AI 命名 | 不取「一次性离线全量」，改增量累积聚类 |
| **OKF（Open Knowledge Format）** | 文件即事实源、frontmatter 自描述、可 clone | 已落地（`kb-framework-okf-git`） |
| **Notion 空间 / 企业知识中台** | 领域空间 + 横切标签 + 血缘 | 不取「权限隔离」（单机个人） |

---

## 4. 动态域的发现机制（技术核心）

### 4.1 问题定义

给定已有向量集合（复用 `chunks`）与新到条目，**增量地**发现「应成为域」的密集区域，给出**可读命名 + 可信度**，并在内容变化时支持合并/分裂。约束：**本地可跑（CPU 优先）、成本可控、结果可解释、边界可控、id 稳定**。

### 4.2 技术选型矩阵（对比 → 推荐组合）

| 技术 | 角色 | 优点 | 缺点 | 本地可行性 | 定位 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **HDBSCAN** | 密度聚类（定边界） | 无需预设 k、抗噪、可变密度、可识别离群 | 参数敏感；全量邻域较贵 | ★★★★（CPU 秒～分钟级） | **主力**：定域边界 |
| **UMAP** | 降维（聚类前） | 保局部结构、提速 | 随机性（需固定 seed） | ★★★★ | **前置**：降到 5–10 维 |
| **BERTopic** | 主题建模框架 | 串起「向量→降维→聚类→c-TF-IDF→命名」 | 依赖链较重 | ★★★☆ | **参考架构**，自研轻量版 |
| **c-TF-IDF** | 簇表征 | 零 token 关键词、可复现 | 中文需分词 | ★★★★★ | **主力**：零 token 命名兜底 |
| **LLM-taxonomy** | 命名/归纳 | 命名自然、可归纳层级 | 有 token、可能漂移 | ★★★★ | **增强**：给簇起名（可选、可缓存） |
| **社区检测（Leiden）** | 图聚类 | 适合链接/共现图，与 GraphRAG 一致 | 需先有边；对孤立点无力 | ★★★★ | **补充**：链接网成熟后启用 |
| **累积聚类** | 增量发现 | 新样本并入旧簇、离群点孵化新簇 | 阈值需调；需维护簇中心 | ★★★★ | **主力**：增量与新域涌现 |

> **推荐组合（分层管线）**：`chunk 向量 → 按 chunk 投放（非质心）→ UMAP 降维 → HDBSCAN 定边界 → c-TF-IDF 关键词 → LLM 命名（可选）→ 用户确认`；增量侧用**累积聚类**：新 chunk 先按低阈值并入最近域，落在所有域外且局部密度够高的**离群点作为新域种子**（对应文献思想）。

### 4.3 推荐管线（两步式，**修正 r1**）

```
【离线/后台，低频，独立触发】——不与 rebuild/启动耦合
 全量重算（触发：变化条目占比 > 阈值 ‖ 用户手动「重新发现」）
   ① 取每个条目的【多个 chunk 向量】——不合并为质心（修正 r1）
   ② 每个 chunk → UMAP(5-10d, seed 固定) → HDBSCAN
   ③ chunk 归属 → 按 doc 投票：条目主域 = chunk 归属占比最高者；
      从属域 = 占比/均值相似度达阈值的次近簇；置信度 = 投票占比 × 均值相似度
   ④ 每簇 c-TF-IDF 关键词 → LLM 命名（可选）
   ⑤ 代际匹配（§4.4）→ 沿袭 id / 新 candidate

【在线/每次新增，高频】
 新条目 chunks → 与现存域中心比较：
   命中（相似度 ≥ τ_in）        → 建议归属（membership, source=auto）
   未命中但局部近邻密度 ≥ τ_new → 生成 candidate 新域
   否则                        → 未归类池
```

> **修正 r1 说明**：①**不用单质心**——一篇长文含多主题，单质心会把主题糊在一起；而「软归属」恰恰要求条目能落多个域。故改为**chunk 级投放 + 条目级投票**，天然产出「主域 + 从属域 + 置信度」。②**域发现独立触发**——`config.rebuild_on_startup=True` 默认开（[config.py:93](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L93)），启动会跑增量重建；**域发现绝不挂在启动/rebuild 上**（否则违背「近零待机」）。③**冷启动门槛**：条目 < `min_docs_for_discovery`（默认 50）时**关闭自动发现**，纯手工建域 + 单「全部」视图。

### 4.4 域的边界可控性（含代际匹配，**修正 r1**）

四道闸门 + 一条不变量：

1. **多信号共识**：域升 `active` 需同时满足 ①密度聚类命中 ②规模 ≥ `min_cluster_size` ③内聚度 ≥ τ_coh ④簇内语义方差 ≤ τ_var；否则停在 `candidate`。
2. **离群保护**：HDBSCAN 的 `-1` 离群点**绝不强行归类**，进「未归类」池等待自然聚集。
3. **置信度可见**：归属带 `confidence`，UI 以虚点/浅色区分「确定/待定」；低置信不参与域统计。
4. **人工闸门（pin/lock）**：可**钉住**域（不再自动合并/分裂）或**修正**成员（标 `source=manual`，自动重算不得覆盖）。

**代际匹配（r1 新增，保证 id 稳定）**：

```
全量重算不直接覆盖，而是与「上一代域」做匹配：
  ① 计算 新簇 × 旧域 的 成员杰卡德重叠矩阵
  ② 匈牙利算法求最大权一对一匹配（重叠 ≥ τ_match 才算匹配成功）
  ③ 匹配成功 → 沿袭旧域 id/name/pin（只更新 members 与 stability）
  ④ 未匹配的旧域 → 标 deprecated（其 manual 成员保留意图）
  ⑤ 未匹配的新簇 → 标 candidate（需用户重新采纳）
  ⑥ split 场景：旧 id 给重叠更高的一支，另一支为新 candidate
```

**防振荡（r1）**：合并/分裂建议**不内环驱动**（§7），且对同一域加**冷却期**（`cooldown`，如 7 天或 N 次重算内不重复提同类建议）。

### 4.5 域之间「不是隔离」：三张网 + 软归属

- **软归属**：1 个主域（左栏归属）+ N 个从属域（次近簇达阈值），解决「跨领域笔记」两难。
- **域间边 `domain_edges`**：连接强度 = 跨域链接数 + 跨域标签共现 + 成员间语义桥（跨域近邻对数）。得到「域地图」，用于发现强相关域/孤岛域。
- **跨域召回**：检索命中某域后，可沿域间边扩散 1-hop（§6.2）。

### 4.6 成本、依赖与本地可行性

| 环节 | 成本 | 说明 |
| :--- | :--- | :--- |
| 条目/chunk 向量 | **0 额外** | 复用 `chunks` 已有向量，按 chunk 投放（无需重算） |
| 中文分词 | 依赖 | c-TF-IDF 与关键词需分词：优先复用现有正则 `[\u4e00-\u9fa5]|[a-z0-9_]+`（[search_service.py:96](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/search_service.py#L96)）；若质量不足再评估 `jieba`（新依赖，见 §12） |
| UMAP+HDBSCAN | CPU 秒～分钟级（千级） | 后台低优先级线程，不阻塞 UI |
| c-TF-IDF | 0 token | 纯统计 |
| LLM 命名 | 少量 token（仅簇级） | 每域一次、可缓存；离线降级为「关键词拼接名」 |

> 结论：**个人知识库规模（千级条目）本地完全可跑，且默认路径零 token**；LLM 仅用于「给簇起个好名字」。依赖（`scikit-learn/hdbscan/umap-learn/jieba`）**惰性导入 + 软依赖**：未装则 `has_discovery()=False`，降级为「关键词聚类 + 手工建域」，**绝不抛异常**（与 `has_llm()` 门控同哲学）。

---

## 5. 信息架构（IA）摘要

> 详细交互见分册 `2-architecture/knowledge-base-ia-design_v0.2.md`。此处只给骨架与**修正后的事实源边界**。

### 5.1 三层容器 + 三张网

```
域 Domain（涌现；1 主 + N 从属，带置信度；**实体存 domains/*.md**）
  └─ （域内不再建目录二层；再细分用 子域/标签）
       └─ 条目 Entry（= 一篇 MD / 一个 wiki 词条）
网：链接网 [[...]] · 标签网 #tag · 语义网（向量近邻）+ 血缘网（collect→wiki）
```

### 5.2 交互隐喻

- **左栏顶部 = 域切换器**（`全部 | 未归类 | 各域 | ＋建议新域`），域内为条目列表；底部「记录/收集/LLMwiki」三按钮保留，语义变为「**在当前域内新增对应来源的条目**」。
- **中栏编辑区右侧 = 关联面板**：出链 / 入链(backlinks) / 相关 / 来源血缘 / 标签 / 域归属。
- **全局视图**：图谱视图、标签云、时间线。

### 5.3 数据模型（**修正后的「事实源 / 派生」两分**）

**事实源 A：域实体**（r1 新增）——`data/domains/{slug}.md`，frontmatter 存用户资产：

```yaml
# data/domains/数据结构.md
id: dom_7f3a              # 稳定域 id（创建即固定，不因重算变）
name: 数据结构
summary: 线性表/树/图等基础结构的笔记与题解
color: "#5B8DEF"
icon: "🧩"
pinned: true              # 钉住：禁止自动合并/分裂
parent_id: null           # 谱系（分裂来源）
merged_into: null         # 谱系（合并去向）
created_at: 2026-10-12
```

**事实源 B：条目 frontmatter**（域/标签/链接的**用户意图**）：

```yaml
domain: 数据结构            # 主域（软归属，可空 = 未归类）
domains: [算法, 面试]        # 从属域（可选；应与 auto 建议区分——见下）
tags: [图, 最短路]           # 已有
related: ["[[Dijkstra]]"]    # 已有；**按标题存，不按 id**（r1）
sources: ["collect/xxx.md"]  # 已有（血缘，只读投影）
```

**派生索引**（可从事实源重建；**只有 auto 部分可丢**）：

```sql
CREATE TABLE domains(                 -- 域实体（缓存自 domains/*.md）
  id TEXT PRIMARY KEY, slug TEXT UNIQUE, name TEXT, summary TEXT,
  color TEXT, icon TEXT, pinned INTEGER DEFAULT 0,
  parent_id TEXT, merged_into TEXT,   -- 谱系（r1）
  lifecycle TEXT DEFAULT 'candidate', -- candidate|active|deprecated（merge/split 用谱系表达）
  stability REAL DEFAULT 0,
  sort INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT
);
CREATE TABLE domain_members(          -- 归属：manual 是事实源镜像，auto 可重建
  doc_id TEXT, domain_id TEXT,
  role TEXT DEFAULT 'primary',        -- primary|secondary
  confidence REAL DEFAULT 0,
  source TEXT DEFAULT 'auto',         -- auto（可重建）| manual（事实源镜像，重算不覆盖）
  PRIMARY KEY(doc_id, domain_id)
);
CREATE TABLE domain_edges(            -- 域间关系（派生，可重建）
  from_domain TEXT, to_domain TEXT, weight REAL DEFAULT 0, reason TEXT,
  PRIMARY KEY(from_domain, to_domain)
);
CREATE TABLE tags(id TEXT PRIMARY KEY, name TEXT UNIQUE, color TEXT, count INTEGER DEFAULT 0);
CREATE TABLE entry_tags(doc_id TEXT, tag_id TEXT, PRIMARY KEY(doc_id, tag_id));  -- 派生自 frontmatter
CREATE TABLE links(                   -- 双向链接（派生；目标按标题解析）
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  from_doc TEXT, to_title TEXT,       -- 存标题而非 id（r1），查询时解析
  to_doc TEXT,                        -- 解析命中则回填；悬空为 NULL
  anchor TEXT, type TEXT DEFAULT 'ref',
  created_at TEXT
);
CREATE INDEX idx_links_from ON links(from_doc);
CREATE INDEX idx_links_title ON links(to_title);
```

关系图：

```
domain（domains/*.md）1─* domain_members *─1 documents *─* tags（经 entry_tags）
documents *─* documents（links，按标题）
documents 1─* chunks *─ 向量
collect doc ──编译──> wiki doc（血缘，由 superseded 派生，不独立写）
domain *─* domain（domain_edges）
```

### 5.4 唯一写路径（**修正 r1**）

```
用户动作（采纳新域 / 建域 / 改归属 / 加标签 / 加链接 / 钉住）
  → 写【事实源】：域实体写 domains/*.md；条目相关写条目 frontmatter
  → 更新 manifest → 增量重建派生行（domain_members.manual 等）
  → 前端刷新

自动发现（候选域 / auto 归属 / 链接建议 / 标签建议）
  → 只写【派生候选区】（lifecycle=candidate + membership.source=auto）
  → 用户采纳后才写回事实源（事实源里 manual 优先于 auto，重算不覆盖）
```

> 铁律：**自动机制永不直接写事实源**；事实源只能由用户动作写入。既保证一致性（A1），又保证可控可信（§3.2）。

---

## 6. 框架设计（六层，每层可独立替换）

| 层 | 职责 | 现有实现 | 本轮 |
| :--- | :--- | :--- | :--- |
| **L0 数据层** | 事实源↔派生索引读写一致性 | `okf_io`/`manifest`/`rebuild`/`git_service`/`db` | 【复用】+ 新增 `domains*.md` 与 frontmatter 读写 |
| **L1 索引层** | 全文(FTS5)+向量(+ANN)+图谱 | `fts5_*`/`chunks`/`vector_store`/`storage/*`/`graph_service` | 【复用】；向量随规模升 `sqlite_vec`【替换】 |
| **L2 语义层（新）** | 域发现/标签推荐/链接抽取/语义近邻 | 无 | **【新增】核心**：`domain_discovery.py` |
| **L3 交互层** | 域切换/关联面板/图谱/标签云 | `KbLeft`/`KbMid`/`graph` 页 | 【复用】骨架 +【新增】域视图/关联面板 |
| **L4 评估层** | 健康度 + 检索指标 + 六维质量 | `evaluator/health.py`/`metrics.py` | 【复用】+【新增】六维模型（§7） |
| **L5 演进层** | 迁移/版本/兼容/回滚 | `index_meta` 索引代 + Git | 【复用】+ 迁移脚本 |

### 6.1 框架的「克制」原则（继承 ADR-5）

只在 `protocols.py` 增 **2 个** Protocol，不引入注册表/工厂/插件：

```python
class DomainDiscovery(Protocol):
    def discover(self, incremental: bool = True) -> dict: ...   # 全量/增量发现，产出候选
    def assign(self, doc_id: str) -> list[dict]: ...            # 单条目归属建议（chunk 投票）
    def merge(self, a: str, b: str) -> str: ...                 # 合并（用户确认后，记谱系）
    def split(self, domain_id: str) -> list[str]: ...           # 分裂（用户确认后，记谱系）

class GraphStore(Protocol):
    def neighbors(self, node_id: str, hops: int = 1) -> list[str]: ...  # 供检索结构扩散
    def rebuild(self) -> dict: ...
```

- 默认实现 `VectorDensityDiscovery`（复用 chunk 向量 + UMAP/HDBSCAN + c-TF-IDF）【新增】；
- 依赖**惰性导入 + 软依赖**，未装时降级手工，**绝不抛异常**。

### 6.2 检索升级（复用为主，**修正档位交互**）

现有 `unified_search(query, scope, top_k, mode)`【复用】，扩展（**r1 明确规则**）：

1. **域/标签过滤**：`scope` 扩展 `domain:<id>` / `tag:<name>`；**过滤含 primary 成员 + secondary 成员(conf ≥ τ)=**；auto 低置信归属**不参与**过滤。
2. **图谱扩散**：命中条目的 1-hop 邻居（`links` + `domain_edges`）并入候选（`GraphRetriever`【新增】）；**仅 `balanced/quality` 档启用，`fast` 档跳过**（保延迟）。
3. **结果标注**：返回加 `domain`/`tags`/`hit_via`（keyword|vector|graph）。

### 6.3 与前端的契约

- 新路由：`GET/POST /api/domains`（列表/建/采纳/合并/分裂/钉住）、`GET /api/domains/suggest`、`POST /api/links`；**写接口走 `require_author`**。
- 所有响应沿用现有 `SourceRef`，以支持 MCP/DSH 复用（`system-architecture §11`）。

---

## 7. 评价体系：六维质量模型（**修正 r1：明确自省非内环**）

现有评估只有「检索精度」+「健康度」。本轮补齐为**六维**，全部**零 LLM 成本、可随时聚合**，作为 L4 只读面板。

| 维度 | 定义 | 计算（示意） | 数据来源 |
| :--- | :--- | :--- | :--- |
| **D1 覆盖度** | 事实源被编译/索引比例 | `wiki_entries/raw_files`（现有 `health.coverage`） | `index_manifest` |
| **D2 新鲜度** | 索引相对事实源时延 | `stale = updated_at > manifest.indexed_at` 的条目数 | `documents`/`manifest` |
| **D3 连通度** | 是否成网 | 平均度 `2E/V`；**孤岛率** | `links`/`graph_edges` |
| **D4 检索精度** | 找到相关的能力 | Hit@K/MRR/NDCG（现有） | `metrics.py` + `eval/set.json`（**弱监督，见下**） |
| **D5 域内聚度** | 域内是否同质 | 域内成员两两余弦均值 η | `chunks` 向量 + members |
| **D6 域分离度** | 域间是否可区分 | 1 − 域中心最大余弦 | 域中心向量 |

**修正 r1（三条硬约束）**：

1. **D5/D6 是「事后诊断」，不是发现算法的内环输入**。发现阈值取自聚类自身（HDBSCAN cluster persistence / silhouette），**避免「评估↔域划分」循环依赖与振荡**（§4.4 冷却期）。D5 低 → 看板给「可考虑 split」**标记**；D6 低 → 「可考虑 merge」**标记**；采纳仍由用户拍板。
2. **D4 是弱监督、可选的**：`eval/set.json` 默认路径（[config.py:102](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L102)）多半未配置，此时应显示「**未配置**」而非假分数（现有 `metrics()` 已 `evaluated=False`）。「域内自动抽样相关对」只是**待人工确认候选**，未确认前不计入分数。
3. 新增 `quality.py`【新增】聚合 D3–D6，统一出口 `evaluator.quality()`；D5/D6 由 `chunks` 向量 + members 现算，零成本。

---

## 8. 实现方案对比（**需要你拍板的核心**）

### 方案 A：增量演进（Semantic Layer on Top）
> 在现有 `kind`/`category`/`tags` 之上**叠加语义层**；域是**建议**非强制；不强制条目必有域。

- **优点**：迁移成本极低（零数据迁移）；与现有检索/UI 兼容；可随时关闭回退。
- **缺点**：域是「外挂」，谱系/域级能力表达力弱；天花板较低。

### 方案 B：范式跃迁（Domain as First-Class）
> 域升为**一等公民**：新条目**强制/强推荐**归属；重建流水线**以域为先**；需一次性迁移为存量生成初始域。

- **优点**：能力上限高（域级视图/统计/模板/发布分区）；数据模型干净。
- **缺点**：迁移成本与风险高（备份+校验+回滚）；对聚类质量要求高（错误归属污染主轴）。

### 对比表

| 维度 | 方案 A 增量演进 | 方案 B 范式跃迁 |
| :--- | :--- | :--- |
| 迁移成本 | **极低**（零迁移） | 高（全量发现+迁移脚本+回滚） |
| 能力上限 | 中（域为外挂） | **高**（域为一等公民） |
| 本地可行性 | **高**（随时可关） | 中（依赖聚类质量） |
| 复杂度 | 低 | 中高 |
| 与现有 RAG 兼容 | **完全兼容** | 需改造 scope/检索/UI |
| 风险 | 低 | 中（错误归属污染主轴） |
| 交付速度 | 快 | 慢 |
| 适合阶段 | **现在** | 内容量大、愿重构时 |

> **推荐：渐进混合**——按方案 A 起步（零迁移、可回退），但**数据模型按 B 设计**（`domain_members` 已支持主/从/置信/manual，且域实体已有独立事实源，将来「升 B」只是加个「默认视图=域」与「新条目推荐必选」的交互，**无需重构**）。

---

## 9. 性能优化方向

（性能基线与取舍见 `system-architecture_v2.0.md` §7；此处只补知识库相关。）

| 方向 | 具体 | 分层 |
| :--- | :--- | :--- |
| **高/低频分层** | `KbView` 作者态常驻 → 进 kb 才挂载（keep-alive）；低频弹窗异步组件 | 前端高频 |
| **首屏减负** | hljs 主题 CSS 异步、`manualChunks` 分包、preload | 前端高频 |
| **全局重算收敛** | 拆分 `applyCssVars` 大 watch，按主题/布局/图层分组 | 前端高频 |
| **向量索引** | bruteforce → `sqlite_vec`（ANN），规模 >2w 触发 | 索引层 |
| **重建** | manifest 增量为主、分页 checkpoint、后台低优先级线程 | 数据层 |
| **域发现（新）** | **独立触发、与 rebuild/启动解耦**（r1）；全量重算离线低优先级 + 变化占比阈值触发；在线归属只做「域中心比较」（O(域数)，非 O(条目)） | 语义层 |
| **嵌入节流** | 批量 ≤batch_size、429 退避、MD5 缓存复用 | 索引层 |
| **图谱渲染** | 节点数上限 + 域折叠（先聚合成域节点，点击展开） | 交互层 |
| **SQLite** | 补二级索引、消灭 N+1/全表扫描、`EXPLAIN QUERY PLAN` 校验 | 数据层 |
| **成本** | 域/标签/链接默认路径**零 token**；LLM 仅命名与抽取候选，可缓存可关 | 全局 |

---

## 10. 安全排查清单（本地优先特有威胁模型）

> 复用现有防线（`security.py` 环回守卫 + `resolve_allowed`、上传 magic 嗅探/SVG sanitize/流读、登录限流、CSP/安全头、`agent_allow_write` 门控）；本轮**新增能力引入的新面**必须覆盖。

| # | 威胁面 | 风险 | 对策 |
| :--- | :--- | :--- | :--- |
| S1 | **frontmatter 解析** | 恶意 `domain/tags/related` 字段：YAML 注入、超长、穿越 | `safe_load` + 字段白名单 + 长度/格式校验；slug 强制 slugify |
| S2 | **文件系统边界** | 域/链接写回用 `../` 逃逸数据根 | 所有写路径 `resolve()` 后 `relative_to(data_root)` 校验（复用 `resolve_allowed`） |
| S3 | **链接解析** | 悬空链/自引用/环导致死循环膨胀 | 最大出度/解析深度限制；悬空链只存占位不建文件；**backlinks 查询加深度上限 + 索引**（r1） |
| S4 | **SQLite 完整性** | 并发重建写坏、半一致索引被读到 | 单写者 + WAL + `index_version` 快照（复用）；重建事务化，失败 ROLLBACK |
| S5 | **LLM 凭证与成本** | 命名/抽取外发内容泄露；API 被刷 | 只发**关键词与摘要**（不含全文）；结果缓存；`discovery_allow_llm` 默认关；计入 `ai_call_logs` |
| S6 | **Markdown XSS** | 域描述/LLM 生成名/摘要含 HTML | DOMPurify（复用）；域名字段二次转义；公开博客禁内联 HTML |
| S7 | **Electron 沙箱** | 内嵌 DeepSeek 官网页越权 | 独立 `persist:deepseek` 分区（复用）；不注入 Node 能力 |
| S8 | **Git 注入** | 提交被注入恶意 config/submodule | GitPython ≥3.1.53，不拼 shell，不接受不可信 clone URL（复用） |
| S9 | **自动机制滥用** | 聚类/命名被反复触发 → CPU 打满 | 触发节流（最小间隔 + 变化占比阈值）+ 后台低优先级 + 可中断 |
| S10 | **权限** | reader 触发写域/写回 | 写接口走 `require_author`（复用路由级拦截） |
| S11 | **可见性（r1 新增）** | 域/关联面板对读者或访客暴露作者私人整理 | 域是**作者的整理视图**，默认**不对 reader/访客暴露**；public 投影仍只看 `documents.public`，域**不改投影规则** |
| S12 | **CORS** | 局域网暴露时 `*` 过宽 | 补 `BOKE_ALLOW_ORIGINS` 白名单（已知豁免） |

---

## 11. 后续演进路线（每阶段独立可回滚）

| 阶段 | 内容 | 产出 | 回滚 |
| :--- | :--- | :--- | :--- |
| **P0 数据层** | `domains/*.md` 事实源 + 派生表 + frontmatter 读写扩展 + 重建兼容 | db 迁移 + kb 读写 | 保留旧表可切回 |
| **P1 组织层** | `KbLeft` 域切换（含未归类/建议新域）+ 新建条目选域 | 前端域视图 | 关闭开关回来源视图 |
| **P2 关系层** | `[[链接]]` 解析入库（按标题）+ backlinks/标签面板 | `links` + 关联面板 | 只读新增 |
| **P3 语义层** | `domain_discovery.py`（chunk 投票 + UMAP/HDBSCAN/c-TF-IDF + 代际匹配 + 可选 LLM 命名）+ 候选/采纳/钉住 | `DomainDiscovery` | `has_discovery=false` 降级手工 |
| **P4 评估与检索** | 六维质量 + 域/标签过滤 + 图谱扩散召回 + 向量 ANN（按规模） | `quality.py` + 检索扩展 | 只读/开关 |
| **P5 血缘与图谱** | collect→wiki 血缘可视化、图谱视图、时间线 | 前端 | 路由懒加载 |

> 每阶段 `pytest` + `vue-tsc` 全绿；P3 要求**默认路径零 token、未装依赖不崩、id 稳定**。

---

## 12. 待你拍板的决策点

| # | 决策 | 选项 | 建议 |
| :--- | :--- | :--- | :--- |
| **1** | 实现路线 | A / B / 渐进混合 | **渐进混合**（§8） |
| **2** | 域实体事实源形态 | 一域一 MD（`domains/*.md`）/ 单 `domains.json` | 一域一 MD（可 clone、可 diff、与 OKF 一致） |
| **3** | 域发现触发 | 仅手动 / 自动（阈值触发） | 自动但节流、**与启动解耦**、可关 |
| **4** | LLM 命名 | 用（有成本）/ 纯 c-TF-IDF | 默认纯 c-TF-IDF，LLM 可选增强 |
| **5** | 新依赖（r1） | 接受 `scikit-learn/hdbscan/umap-learn`（+可选 `jieba`）/ 纯标准库降级 | 软依赖惰性导入，不装则降级 |
| **6** | 归属模型 | 单主域 / 主 + 从属 | **主 + 从属（带置信度）** |
| **7** | 分类的去留（r1） | 保留 `category` 作全局目录（与域解耦）/ 废弃 | **保留但解耦**（域不改目录） |
| **8** | 首期范围 | 全做 / 先 P0+P1+P2（不引入聚类） | 先 P0+P1+P2，P3 单独排期 |

---

## 13. 参考来源

- 动态主题发现/离群点孵化新主题：From Noise to Signal: When Outliers Seed New Topics（arXiv 2603.18358）；BERTopic 管线综述（Modern Topic Modeling in Python 2026）；HDBSCAN/OPTICS 累积聚类（Science and Technology Ontology taxonomy）。
- 图检索增强：GraphRAG（Leiden 社区检测）+ RAPTOR 递归摘要树（GraphRAG-Bench, arXiv 2506.02404）；LightRAG/HippoRAG 双层/多跳（arXiv 2605.17072、2602.04926）。
- 个人知识管理范式：Zettelkasten（原子化 + 双向链接 + 结构涌现）；PKM 2026 指南。
- 项目内既有：Open Knowledge Format（`kb-framework-okf-git_v0.1.md`）；sqlite-vec（asg017/sqlite-vec）。

---

## 14. 一页速览（TL;DR）

- **理念**：域为纲、关系为脉、**动态涌现**；来源降级为属性，域是内容的「相变」不是容器。
- **技术**：复用现有 chunk 向量 → **chunk 级投放 + 条目投票 → UMAP+HDBSCAN 定边界 + c-TF-IDF 命名（零 token）+ LLM 命名（可选）+ 累积聚类增量 + 代际匹配稳 id**；四道闸门保证边界可控。
- **不隔离**：域间有 `domain_edges`，条目软归属（1 主 + N 从属 + 置信度），三张网（链接/标签/语义）+ 血缘。
- **事实源边界（最关键）**：域实体（`domains/*.md`）、人工归属、标签/链接是**用户意图**；只有 `source=auto` 是**可重建派生**。
- **框架**：六层可替换；`protocols.py` 仅 +2 Protocol（DomainDiscovery/GraphStore），软依赖。
- **评估**：六维质量（覆盖/新鲜/连通/精度/内聚/分离），零 token，**事后诊断不内环**，反哺域操作建议（带冷却）。
- **落地**：推荐**渐进混合**——按 A 的低风险起步，模型对齐 B 的演进路径。
- **底线**：MD 是唯一事实源；**自动机制只产候选，永不直接写事实源**。

---

## 15. 事实源边界：用户意图 vs 机器推断（r1 新增，最关键）

> 本节是为了堵住「重建即丢失用户成果」这一致命矛盾。**判断方法：问「这条数据丢了，用户会不会心痛？」会 → 事实源；不会 → 派生。**

| 数据 | 性质 | 事实源载体 | 重建行为 |
| :--- | :--- | :--- | :--- |
| 域实体（name/summary/color/icon/**pinned**/parent_id） | **用户意图** | `data/domains/{slug}.md` | 保留（重算只更新成员） |
| 域 id | **用户意图** | 同上（`id` 字段） | **永不因重算改变** |
| 归属 `source=manual` | **用户意图** | 条目 frontmatter `domain/domains` | 保留，重算**不覆盖** |
| 归属 `source=auto` | 机器推断 | 无（仅派生表） | 重建即丢弃，下次重算 |
| 标签（人工） | **用户意图** | 条目 frontmatter `tags` | 保留 |
| 链接（人工） | **用户意图** | 条目 frontmatter `related` | 保留 |
| `domain_edges` | 机器推断 | 无 | 重建重算 |
| `domains`/`domain_members`/`tags`/`entry_tags`/`links` 表 | **派生索引** | — | 全部可由上述事实源 + 内容重建 |
| chunks/向量/FTS | 机器推断 | 无 | 重建重算 |

**一致性铁律**：
1. 事实源只能由**用户动作**写入；自动机制只写 `source=auto` 的候选区。
2. 「删库可重建」的完整表述应是：**删库后，重建 = 事实源（含用户意图）+ 内容 全量重算**；派生不参与同步（多端场景下各机重算可不同，以事实源为准）。
3. 域与目录**解耦**：域只映射到 frontmatter 与 `domains/*.md`，**不改文件路径**（保护 `rel_path`/重建/检索）。

---

## 16. 落地清单与验收（r1 新增）

> 决策方向确定后，以此为 P0 的施工与验收依据。

### P0（数据层，零迁移、可回退）

| # | 任务 | 涉及文件（新建 ★） | 验收 |
| :--- | :--- | :--- | :--- |
| 1 | `domains/*.md` 读写（OKF frontmatter） | `server/app/knowledge/domain_service.py ★`、复用 `okf_io.py` | 建/改/删域落盘，重启后域仍在 |
| 2 | 派生表建表与幂等迁移 | `server/app/db/database.py`（`_migrate`） | 新库/旧库均可建；旧库数据不丢 |
| 3 | 条目 frontmatter 读写扩展（`domain/domains`） | `personal_service.py`（`_DOC_FIELDS`） | 读写往返一致；未知字段不崩 |
| 4 | 派生重建：`domains/domain_members(auto)/tags/entry_tags/links` | `rebuild.py`/`manifest.py` | 「删库可重建」= 事实源全量重算后与重建前一致 |
| 5 | `domains` 只读路由 | `routers/domains.py ★` | `require_author` 拦截；reader 只读不到私有域 |

**P0 验收统一口径**：`pytest` 全绿；`vue-tsc` 全绿；手工验证「建域→删库→重建→域与人工归属完好」。

### P1（组织层）
`KbLeft` 域切换器（全部/未归类/各域/建议新域）+ 新建条目选域；关闭开关即回来源视图。

### P2（关系层）
`[[标题]]` 解析入库（改名不改文）、backlinks 面板、标签面板；只读新增，可关。

### P3（语义层）
`domain_discovery.py`：chunk 投票 → UMAP/HDBSCAN → c-TF-IDF → 代际匹配 → 候选/采纳/钉住；**默认零 token、未装依赖降级、id 稳定**。

### P4（评估与检索）
`quality.py` 六维；域/标签过滤 + 图谱扩散（档位规则）+ 向量 ANN（按规模）。

### P5（血缘与图谱）
collect→wiki 血缘可视化、图谱视图（域折叠）、时间线；路由懒加载。