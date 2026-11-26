# 探讨稿：知识库框架化 + OKF/Git 存储 + 可观测评估（v0.2 重审版）

> 状态：**v0.2 部分实施**（M1 / M2 / M3 / M5 已完成，M4 `sqlite_vec` 未落地）。本项目在《knowledge-dual-track-pipeline_v0.1》（精选双轨，已归档至 `docs/archive/design/`）之上，新增「文件即事实源 OKF bundle / 核心接口化可替换框架 / 数据化可观测」三种能力。
> **v0.1 → v0.2 为批判性重审**：用户否决后追加两轮深度调研（向量存储选型、文件源一致性/并发/性能/安全），推翻了原方案两处并补齐设置/文件结构/系统架构/交互与数据流/安全/性能。**重审结论见 §2，需要你重新拍板的见 §16。**
> ⚠️ **实施状态（2026-11-27）**：M4 `sqlite_vec` 尚未落地，运行时默认 `bruteforce`；选择 `sqlite_vec` 会告警并回退。实际行为以 `server/app/config.py`、`knowledge/storage/base.py` 与 `system-architecture_v2.0.md` §6.3 为准。

---

## 1. 目标与原则（用户确认版）

| 决策点 | 结论 | 备注 |
| --- | --- | --- |
| OKF 落地 | OKF 存储 + Git 正式化 | 文件为单一事实源，SQLite 降级为派生索引 |
| 框架力度 | 核心接口化（Protocol） | 只抽 6 个，克制、不过度 |
| 评估深度 | 轻量健康度 + 检索指标 | 零 LLM 成本；trace/LLM-judge(如 RAGAS) 为 P2 |
| 依赖自由度 | 自由引入 | 但重审后收敛为「最贴合的依赖」，见 §2.1 |
| 文件→索引一致性 | **manifest 增量 + 全量兜底**（原「纯全量」升级） | 见 §2.2 |
| Git 范围 | 整库一仓，索引/缓存/凭据排除 | 符合 OKF 可 clone 哲学 |
| 向量存储 | **sqlite-vec**（原 LanceDB 被推翻） | 见 §2.1 |

**非目标（首版不做）**：trace/span、LLM-judge 评估（RAGAS/DeepEval）、语义/Agentic 切分、复杂 GraphRAG、多租户。

---

## 2. 批判性重审结论（v0.1 → v0.2）

### 2.1 向量存储：LanceDB → **sqlite-vec**（推翻原决策）

用户原选 LanceDB；深度调研后推翻。核心约束是「**索引必须可由文件全量重建 + 与 SQLite 事务一致 + 零运维单文件**」，在此约束下：

| 维度 | sqlite-vec | LanceDB |
| --- | --- | --- |
| 存储形态 | 扩展进**现有 boke.db** 同一文件 | 独立目录（.lance/manifest/_versions/_droppings） |
| 事务一致性 | 与 chunks/FTS5 同一事务，无半一致 | 与 SQLite 独立，需自行协调 |
| 重建原子性 | `DROP+CREATE+重建`，SQLite 原生 | 需 `rm -rf` 目录 + 处理缓存残留（issue#3626）、版本敏感（0.3→0.4 需重建） |
| 备份/迁移 | 单文件，复用现有备份 | 多文件、顺序敏感 |
| 依赖 | 一个扩展文件（.dll，Windows 需带） | Rust+Python 二进制、包体积大 |
| 运维 | 零 | 中 |

**结论**：sqlite-vec 同时在「可重建」「事务」「单文件」「由文件重建」四项上胜出，且能**复用你现有 boke.db 的全部迁移/备份机制**，比引入重量级独立目录更贴切。为保住「可替换」验证，仍保留 `VectorStorage` Protocol + 第二实现插槽（LanceDB/FAISS 列为可选，非默认）。
> 参考：sqlite-vec（asg017）/ 其优化 fork（mceachen）——删除后 `VACUUM`/`optimize` 回收空间；全量重建用事务安全。

### 2.2 一致性：纯全量 → **manifest hash 增量 + 全量兜底**（升级原决策）

原「启动/手动纯全量」在规模增大后启动变慢。重审后采用业界共识：

```text
影子表 index_manifest: path → sha256 → 写入时间 → 索引位置
每次文件操作（导入/编译/编辑/删除）：写文件 → 更新 manifest → 立即增量重建该 doc
启动 / 手动「重建索引」：扫描事实源 → 与 manifest 比对 → 增量(变更集) 
                                        → manifest 与磁盘不一致/索引损坏 → 全量兜底
重建：分页(50–500/批) + checkpoint 断点续建 + 后台低优先级线程(不阻塞 UI)
```

- **增量是优化，全量是兜底**，索引必须始终能从文件完整重建；
- **不要依赖文件系统监听（watchdog）为主路径**（Windows/WSL 不可靠、事件丢失、重入），改用「主动触发 + 启动比对 + 手动兜底」；
- 重建/导入与检索并发用 **单写者 + SQLite WAL + `index_version` 快照**（检索读同一版本的索引，防脏读半更新）。

### 2.3 一个被验证的共识（方向对了）

`config.py` 已证明本项目「把 Markdown 当单一事实源、SQLite 当轻索引」是既有哲学（`kb/`、`account.md`、`about.md`）。本方案只是把它**一致地延伸到 llmwiki 与框架层**，不是引入异类架构。

---

## 3. 目标系统架构

```
┌─ 应用层 (Vue3)：检索问答 / 编辑器(改词条md) / 看板(健康度+评估) / 设置·索引与版本管理/Git/评估
                   │ FastAPI routers（search/llmwiki/graph/new: kb-meta/rebuild/git/eval）
───────────────────┼──────────────────────────────
知识库框架 (server/app/knowledge) —— 核心接口化 (Protocol)
   Parser  | markdown_util/table_util/inline 解析
   Chunker | 固定 | 结构感知 (语义预留)
   Embedder| ApiEmbedder(默认) | 本地预留
   VectorStorage Protocol ┬→ SqliteVecStorage(默认, 于 boke.db)
                          └→ (第二实现插槽: lancedb/faiss 可选非默认)
   Retriever
     ├ Bm25Retriever(FTS5) / VectorRetriever / GraphRetriever
     └ HybridRRF 组合器 (现有 search_service 为重排入口) + Reranker(预留)
   Evaluator | health() + metrics(固定评估集)
   Rebuild   | manifest 增量 + 全量兜底 + 分页 checkpoint + 后台线程
   OkfIO     | 扫描/清单/路径安全/OKF frontmatter/索引.log.md
   GitService| commit/status/log（GitPython≥3.1.53）
───────────────────┼──────────────────────────────
单一事实源(Souce of Truth)：OKF bundle 目录（raw/ + wiki/ + index.md + log.md）
   └── Git 版本化（clone/回滚/diff/传输）
派生索引(Derived, 可重建, 全进 .gitignore)：boke.db(SQLite+FTS5+sqlite-vec+graph) 
```

---

## 4. 目标文件结构

### 4.1 数据根（`BOKE_DATA_ROOT`，事实源 + 派生索引 + 版本库）

```
<data-root>/
├─ llmwiki/                 OKF bundle（改造起点；另有 kb/ collect/ account.md 已是事实源）
│   ├─ raw/                 原始文档（导入即落盘，非 git 内则可选）
│   ├─ wiki/                编译词条（OKF 概念文件 {safe-title}-{id前6}.md）
│   ├─ index.md             渐进披露清单（生成）
│   └─ log.md               变更历史（可复用 git 历史，二选一）
├─ eval/set.json            固定评估集（Git 版本化）
├─ boke.db                  SQLite：chunks/FTS5/sqlite-vec/graph/manifest/index_version（gitignore）
├─ settings.json            运行时设置（gitignore，含密钥）
├─ .gitignore               见 §6
└─ .git/                    版本库
```

### 4.2 后端模块（server/app/knowledge 目标结构，新增用 ★）

```
knowledge/
  protocols.py ★          Parser/Chunker/Embedder/VectorStorage/Retriever/Evaluator + Chunk/Hit
  okf_io.py ★             OKF bundle 扫描/清单/路径安全/索引与log生成
  manifest.py ★           path→sha256 影子表读写
  rebuild.py ★            重建编排：增量/全量/分页/checkpoint/后台线程/状态机
  storage/
    base.py ★             VectorStorage Protocol
    sqlite_vec.py ★       默认向量实现(sqlite-vec，于 boke.db)
    sqlite_bruteforce.py★ 现有全量余弦保留为 fallback/零依赖档
  retriever/
    bm25.py vector.py graph.py hybrid.py ★  各检索实现 + RRF 组合
  git_service.py ★        GitPython 封装（commit/status/log）
  evaluator/
    health.py metrics.py ★ 健康度 + 检索指标
  llmwiki_service.py      保留（编译/词条渲染→写 OKF 文件；落盘后触发增量重建）
  search_service.py       改造为调用 HybridRRF + 暴露 source_file 溯源
  graph_service.py        提升为 GraphRetriever 实现
  chunker.py embedder.py table_util.py markdown_util.py  保留为默认实现
 db/database.py           迁移：chunks 加 sqlite-vec 列? 新增 manifest/index_meta/rebuild_logs 表
```

---

## 5. OKF 单一事实源 + 一致性

- **目录契约**：`raw/` + `wiki/`（两者皆 OKF 概念文件），补 `index.md`（渐进披露）+ `log.md`；
- **词条 OKF 化**：frontmatter 已含 `type/title/summary/aliases/confidence`（`type` 为 OKF 唯一必需字段），补齐 `resource`（指向 `raw/{原文件}` 相对路径）增强溯源；
- **一致性模型**：见 §2.2（manifest 增量 + 全量兜底 + index_version 快照 + 单写者 WAL）；
- **`llmwiki_docs` 状态改文件推导**（最大谨慎点，ADR-3）：`wiki` 下是否存在同名 compiled 词条 ⇔ status；若推导判定不可靠则回退「文件为主、元数据为辅双写」。

---

## 6. Git 版本化

- 数据根 `git init`；纳入 `llmwiki/`、`eval/`、`account.md`、`about.md`、`kb/`（个人层）等**事实源文件**；
- `.gitignore` 排除：`boke.db`、`settings.json`、`images/`、`avatars/`、缓存、`__pycache__`；
- 提交策略：手动「提交版本」按钮默认；可选「每次导入/编译后自动提交」（GitPython 或系统 git CLI，`--message` 用中文 + 动作 + 词条数）；
- **安全**：用 `GitPython >= 3.1.53`（旧版有 git-config 注入/`core.sshCommand` RCE 风险），不拼 shell；**不要把远程凭据写入库内/配置文件**；个人机走系统凭据管理器或 SSH key。

---

## 7. 分层 Protocol（可替换，含默认实现）

统一 `Chunk{text,doc_id,kind,seq,meta,source_path,position}`（现 `VectorHit` 为雏形）。6 个 Protocol 顶层定义于 `protocols.py`，默认实现不改现有行为（M3 验收线 = 行为不变）：

```python
class Parser(Protocol):      parse(raw:bytes|Path, fmt:str)->str|dict
class Chunker(Protocol):     chunk(text:str, **kw)->list[Chunk]
class Embedder(Protocol):    embed(s)->vec; embed_batch(ss)->list[vec]
class VectorStorage(Protocol): add/delete/search/mark_superseded/count
class Retriever(Protocol):   retrieve(q, top_k)->list[Hit]
class Evaluator(Protocol):   health()->dict; metrics(eval_set)->dict
```

- `VectorStorage` 默认 `SqliteVecStorage`；`sqlite_bruteforce` 保留为无扩展依赖档位；
- `Retriever` 组合器 `HybridRRF`（BM25+Vector+可选 Graph，RRF 融合 + superseded 去重，现行 search_service 逻辑迁入）；Reranker 预留插槽；
- **克制**：仅 6 个 Protocol + Chunk，不引入注册表/工厂/插件。

---

## 8. 设置层增添（映射现有设置体系）

现有三层：`config.py`（环境默认）+ `runtime_settings.py`（settings.json 可持久化覆盖，白名单 `_KEYS`）+ 前端「设置中心（AI设置/检索与生成/知识编译）」。增添项：

**新增「索引与版本管理」分区（对应 runtime_settings）
| 设置 | 键 | 作用 |
| --- | --- | --- |
| 向量索引介质 | `vector_backend` | `sqlite_vec`(默认) / `bruteforce` / 预留 lancedb |
| 启动自动重建 | `rebuild_on_startup` | bool，默认开；关则手动按钮 |
| 重建批次大小 | `rebuild_batch` | 分页大小（50–500） |
| Embedding 并发/批量 | `embed_batch_size` | 4096 节流用 |

**「版本管理(Git)」分区**
| Git 开关 | `git_enabled` | 默认关？ |
| 自动提交 | `git_auto_commit` | 手动默认 |
| 提交忽略规则 | `git_ignore` | 追加于 .gitignore |

**「评估」分区**
| 评估集路径 | `eval_set_path` | 相对数据根 |
| 健康度/检索看板 | `eval_dashboard` | 开关 |

> 检索与生成分区沿用 `retrieval_mode/top_k/min_score/chunk_size/embedding_model`；知识编译沿用 `schema`。新增项统一进 `runtime_settings._KEYS`，前端 `SettingsTab` 增加子标签。

---

## 9. 交互流程（sequence）

**A. 导入**：选择文件 → `upload`(校验/magic/git-scrub) → 落盘 `raw/{id}.ext`(事实源) → `manifest`+立即增量切片·向量化 → 文字类置 `pending_compile`(前端徽标) → (可选 Git 提交)

**B. 编译**：用户确认(单条/批量) → LLM 按 Schema 编译 → 写 `wiki/{title}-{id}.md`(OKF) → 增量更新 compiled 块 + superseded 原 raw_cut → (可选 Git 提交)

**C. 查询**：query → (query 改写) → 三路召回(BM25/Vector/Graph) → RRF 融合(去 superseded) → (可选 rerank) → 组 sources(带 source_file 链接) → LLM 生成 → 返回

**D. 删除**：删 raw/ 或 wiki/ 文件 → 增量清索引 + graph + FTS → manifest 更新 → (可选 Git 提交删除)

**E. 编辑器改词条**：Vditor 保存 → 写 wiki/*.md(事实源) → 立即增量重建该 doc 的向量/FTS

**F. 重建**：启动/手动「重建索引」→ 扫描事实源 → manifest 比对(增量) / 不一致则全量 → 分页+checkpoint → 后台线程跑(前端进度) → 完成状态

**G. Git**：提交按钮/自动 → commit → status/log 展示；clone 可整库恢复

**H. 评估**：设置评估集 → 「运行评估」→ 对 BM25/Vector/Hybrid 三路跑 Hit@K/MRR/NDCG → 看板对比；健康度随每次重建/检索实时聚合

---

## 10. 数据流程（files ⇄ db ⇄ api ⇄ 前端）

- **写路径**：任何接入 → OKF 文件(唯一权威) → `manifest` 更新 → `rebuild` 增量 → boke.db(chunks+FTS+sqlite-vec+graph) → 前端实时刷新状态；
- **读路径**：前端 query → `/api/search` → Retriever 装配 → 派生索引只读 → 溯源指向事实源文件；
- **一致性**：派生索引可随时从事实源重建；`index_version` 保证读写并发下检索读到单一版本快照；
- **单一事实源铁律**：前端/API/Agent 的任何写，最终都落到 OKF 文件，索引只是它的投影（现状 `kb`/`about`/`account` 已如此）。

---

## 11. 安全设计（把 OKF 当不可信输入）

| 威胁 | 对策 |
| --- | --- |
| frontmatter 注入/恶意 md | 用 `safe_load`(YAML) 解析，**禁用 JS frontmatter 执行**（参考 gray-matter CVE-2025-65108 RCE）；不信任 type/path/url/link 字段 |
| 路径穿越/越权 | 所有引用路径 `resolve()` 后校验在库根内（`relative_to`）；扫描跳过 symlink/隐藏文件/非常规扩展名白名单 |
| 超大文件/递归/zip 炸弹 | 单文件≤50MB、最大深度/块数限制、不自动解压可疑附件 |
| Git 命令注入 | GitPython≥3.1.53 替代 subprocess 拼 shell；不接受不可信 clone URL/submodule |
| 凭据泄露 | 凭据走系统凭据管理器/SSH；**禁止写入库内或 settings.json 入 git** |
| 上传已有防线 | 保留并复用：magic number 内容嗅探、SVG sanitize、分块流读、8MB 截断、登录限流 |
| 重建/导入并发 | 单写者 + WAL + index_version；避免半一致索引被检索到 |

---

## 12. 性能设计

| 维度 | 对策 |
| --- | --- |
| 启动耗时 | manifest 增量为主：只处理 hash 变更的文件，无变动则秒级 |
| Embedding API 节流 | 批量 ≤batch_size；遇 429 自动减半批次/退避；文本 MD5 缓存复用，重启不重算（借鉴 ratelimited-embedder） |
| 重建不卡 UI | 后台低优先级线程 + 分页 checkpoint，前端显示进度、可中断/续建 |
| 检索延迟 | RRF 融合代价低；Reranker 默认关，开启可设只 rerank 小候选(topN) |
| 存储 | sqlite-vec 复用事务/备份；重建用 DROP+CREATE 原子、失败 ROLLBACK |

---

## 13. 迁移路径（里程碑，可独立回滚）

| 里程碑 | 内容 | 产出 | 回滚 |
| --- | --- | --- | --- |
| M1 事实源+一致性 | OKF 目录契约 + manifest + 增量/全量重建 + 状态文件推导 | `okf_io`/`manifest`/`rebuild` + db 迁移 | 保留旧表可切回 |
| M2 Git | 数据根 init + .gitignore + 提交 | `git_service` + 前端按钮 | Git 即回滚 |
| M3 框架抽象 | 6 Protocol + Chunk；现有模块包成默认实现（行为不变） | `protocols`/`storage`/`retriever` | 行为不变 |
| M4 sqlite-vec | `SqliteVecStorage` + 手动切换 + 全量重建回填 | 替换全量余弦（bruteforce 保留） | 切换回 bruteforce |
| M5 设置+评估 | 索引/版本/Git/评估分区 + 健康度/检索指标 + 看板 | `evaluator` + 前端 | 只读新增 |

> 每阶段 `pytest` 全绿；M3 特别要求默认实现行为不变，绝不破坏已完成的精选双轨流水线。

---

## 14. 关键决策记录（ADR，更新到 v0.2）

- **ADR-1 文件为单一事实源 + 索引可重建**：与项目既有 `kb`/`about`/`account` 哲学一致；增量是优化、全量是兜底。
- **ADR-2(改) 向量存储选 sqlite-vec 而非 LanceDB**：见 §2.1——可重建/事务/单文件三项胜出，复用 boke.db 全部机制；LanceDB 降级为可选第二实现。
- **ADR-3 `llmwiki_docs` 状态改文件推导**：最大谨慎点，判定规则先压实，不可靠则「文件为主」双写回退。
- **ADR-4 Git 整库一仓、派生/凭据排除**：符合 OKF 可 clone 传输；用 GitPython≥3.1.53。
- **ADR-5 只抽 6 个 Protocol + Chunk，禁框架化**：避免抽象泄漏/配置爆炸；M3 行为不变作验收。
- **ADR-6 评估用固定集 + 零 LLM 指标先做**；trace/LLM-judge 留 P2。

---

## 15. 风险与开放问题

1. **`raw/` 是否纳入 Git**：原始大文件撑大仓库。默认整库一仓含 raw；超大可 P2 走 Git LFS 或排除——**需你拍板**。
2. **Git 粒度**：手动按钮 vs 每次导入/编译自动提交（可写为 `git_auto_commit` 开关，默认手动）。
3. **状态推导可靠度**：`wiki 存在 compiled 词条 ⇔ status` 的判定在「待编译/失败降级」共存时是否足够，需一个真机样本验证后再落地 ADR-3。
4. **sqlite-vec 工程**：Windows 需带扩展文件 + `VACUUM/optimize` 策略；是否接受该 C 扩展依赖（否则回退 bruteforce 档）。
5. **重审推翻了你原选的 LanceDB**——请确认接受改用 sqlite-vec（§2.1 + 问题4）。

---

## 16. 需要你重新拍板（相对 v0.1 的重审变化）

| # | 变化 | 我的建议 |
| --- | --- | --- |
| 1 | 向量存储 LanceDB → **sqlite-vec** | 接受（§2.1 证据充分） |
| 2 | 一致性「纯全量」→ **manifest 增量 + 全量兜底** | 接受（§2.2 更优：启动快、增量为主） |
| 3 | 新增「索引与版本管理 / Git / 评估」三个设置分区 | 按 §8 落地 |
| 4 | 首版范围 | 建议先做 M1+M2（事实源+Git）与 M5（评估看板里最简健康度），M3/M4 抽象与 sqlite-vec 视接受度后置 |

---

## 17. 参考来源

- Open Knowledge Format：https://github.com/GoogleCloudPlatform/knowledge-catalog ；awesome-okf http://github.com/linyiru/awesome-okf ；hermes-okf(PyPI)
- sqlite-vec：https://github.com/asg017/sqlite-vec ；优化 fork https://github.com/mceachen/sqlite-vec ；
- LanceDB 局限：存储 https://lancedb.github.io/lancedb/concepts/storage/ ；drop 缓存残留 https://github.com/lancedb/lancedb/issues/3626
- 文件源一致性/安全（watchdog 局限、gray-matter RCE、GitPython 注入）：见 v0.1 §11 + 上文链接；
- llama/检索(RAG 五阶段/Retriever 接口)：https://developers.llamaindex.ai/ https://blog.langchain.dev/retrieval/
- RAGAS/DeepEval 评估(P2)：https://docs.ragas.io/ https://docs.confident-ai.com/