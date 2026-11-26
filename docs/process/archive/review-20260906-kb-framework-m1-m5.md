# 评审报告：知识库框架化 M1–M5（OKF + Git + 可替换框架 + 可观测评估）

> 日期：2026-09-06　范围：`docs/design/2-architecture/kb-framework-okf-git_v0.1.md` 批准方案对应的 M1–M5 全部已实施代码与测试。
> 验收基准：全量 `pytest` **47 passed**（既有 20 + M1 10 + M2 6 + M3 4 + M5 7）；`app.main`/`app.*` 导入无异常。

---

## 0. 总体结论

**方案落地度：高，与设计文档逐条对齐，架构分层、安全、一致性、性能四类非功能要求落实到位。** 未发现阻断性问题或数据正确性缺陷。存在 **2 个中等问题**（双重融合事实源、README/大纲页残留导出）与 **若干 P2 待办**（说明书原文标注），评审期间已顺手修复 4 处承接代码的遗漏/死代码。整体可进入后续阶段（M4 sqlite-vec 待用户拍板、前端看板 UI 待建）。

---

## 1. 按里程碑逐项验收

### M1 事实源 + 一致性 — ✅ 通过

| 设计要点（§2.2/§5） | 落地 | 判定 |
|----------------------|------|------|
| OKF bundle 目录契约（raw/ + wiki/ + index.md + log.md） | `okf_io.py` 扫描 + 渐进披露/Cin历史生成；index.md/log.md 被扫描排除不参与索引 | ✅ |
| manifest 影子表（path→sha256）+ 索引代状态机 | `manifest.py`：`index_manifest` / `index_meta` 事务读写 | ✅ |
| 增量为主、全量兜底 | `rebuild.py`：hash 比对增量；`full` 时清空 llmwiki 派生索引从文件重建，**不依赖原索引** | ✅ |
| 断点续建 + 分页 checkpoint | 每文件独立事务 + `rebuild_batch` 分页 + 后台 daemon 线程 | ✅ |
| 增量对账键一致性 | `f.rel`（scan）与 `safe_rel(data_root,path)`（set_manifest）同一 `as_posix()` 归一化基准，可跨库迁移、不冲突 | ✅ |
| 状态文件推导（ADR-3） | raw 复用 `ingest_item`（body_hash 增量跳过）；wiki 从文件确定性重建（免 LLM） | ✅（真机样本核对仍为开放项） |
| 把文件当不可信输入 | frontmatter 纯文本正则解析，无 YAML 执行；路径 `resolve()+relative_to` 越界即拒；跳过 symlink/隐藏/扩展名白名单；大文件流式 sha256 | ✅ |

### M2 Git 版本化 — ✅ 通过

| 设计要点（§6） | 落地 | 判定 |
|----------------|------|------|
| 整库一仓、派生/凭据 excluded | `git_service._IGNORE_LINES` 排除 `boke.db/*-wal/settings.json/images/avatars/__pycache__`；`factsource_roots()` 仅纳入事实源 | ✅ |
| 手动提交 + 可选自动提交 | `POST /api/git/commit`（require_author）；导入/编译/删除接入 `auto_commit`（`git_auto_commit` 门控） | ✅ |
| GitPython≥3.1.53、无 shell 拼接 | 已装 3.1.61；纯 API，不接受不可信 URL/submodule | ✅ |
| 未启用/依赖缺失安全降级 | 全程空操作不抛异常；`status` 返回 `enabled=false` | ✅ |
| 用户忽略规则 | `git_ignore` 运行时键并入 `_ensure_gitignore`，幂等补齐 | ✅ |
| 提交健壮性 | 无改动不空提交；本地补 user.name/email 防无全局配置失败 | ✅ |

### M3 框架抽象 — ✅ 通过（行为不变验收成立）

| 设计要点（§7，ADR-5 克制） | 落地 | 判定 |
|---------------------------|------|------|
| 恰好 6 个 Protocol + Chunk/Hit，无注册表/工厂 | `protocols.py`；`storage/` 与 `retriever/` 均为直装 | ✅ |
| 默认实现不改现有行为 | `SqliteBruteforceStorage` 包 `vector_store.*`；`Bm25Retriever`/`VectorRetriever`/`GraphRetriever` + `HybridRrfRetriever` | ✅ |
| superseded 剔除 + compiled 优先 | hybrid 内 `meta.superseded` 剔除、compiled 优先排序 | ✅ |
| 相对导入/参数遮蔽等承接 bug | 评审中发现并修正（见 §3） | ✅ 顺带修复 |

### M5 设置分区 + 评估 — ✅ 通过（本阶段完成）

| 设计要点（§8/§13/H 流程） | 落地 | 判定 |
|---------------------------|------|------|
| 索引与版本管理分区 | `GET/PUT /api/settings/kb`（`vector_backend/rebuild_on_startup/rebuild_batch/embed_batch_size`） | ✅ |
| Git 分区 | `git_enabled/git_auto_commit/git_ignore`；启用时立即 `ensure_repo()` 物化 `.gitignore` | ✅ |
| 评估分区 | `eval_set_path/eval_dashboard`；`_KEYS` 白名单收口 | ✅ |
| 健康度快照（零 LLM） | `evaluator/health.py`：索引代/向量分块/事实源覆盖率/FTS/图谱/Git/重建失败日志 | ✅ |
| 检索指标 Hit@K/MRR/NDCG | `evaluator/metrics.py`：BM25/向量/混合三路 + 固定评估集 `EvalSet`；缺失优雅降级 | ✅ |
| 评估 API | `GET /api/eval/{health,metrics,eval-set}`，require_auth 只读，路径不泄露绝对地址 | ✅ |

> M5 **前端“健康度/检索看板 UI”尚未建**（设计 §13 M5 含前端），为下一待办；后端评估能力已完整可用（API 已能支撑看板数据）。

---

## 2. 非功能评审

- **一致性**：manifest+index_meta 状态机 + 单写者 WAL + `index_version` 快照理念正确；每文件独立事务杜绝半一致索引被读到。✅
- **安全性**：上游上传沿用 magic 嗅探/SVD sanitize/流式读/8MB 截断/登录限流；Git 无 shell、不落凭据；路径穿越在 okf_io 强制拦截。✅
- **性能**：增量为主秒级启动；流式哈希；分页 checkpoint；embed 批量节流。✅
- **可维护性**：`evaluator` 暴露 `get_evaluator()` 实现 `Evaluator` Protocol，三路可观测可复用。✅
- **API 权限**：写接口（settings/git）require_author，读接口（search/health）require_auth，符合既有分层。✅

---

## 3. 评审发现与建议（按优先级）

### 中（建议本里程碑内处理）
1. **双重“检索融合”事实源（M3 遗留）**：`search_service.unified_search` 自带的 `_rrf` + 双类召回逻辑，与框架 `retriever.HybridRrfRetriever` 并存，两者都用 `_bm25_llmwiki` 与 `vector_store.search`（行为等价但各写一份）。违反项目「写回/整理日志单一来源」的硬约束精神。**建议**：`unified_search` 迁入 `build_hybrid_retriever()` + min_score/兜底编排，删除私有 `_rrf`，方向同 `ledger/wiki_ops` 下沉。行为不变可作回归验收。
2. **Manifest 键空间口径标注**：`index_manifest` 以数据根 rel 为主键，`M1` 迁移后旧数据若以其他口径写入会失配导致“全量重索引”。建议在 `okf_io.safe_rel` 处留一句口径注释 + 单测断言 `f.rel == safe_rel(data_root, f.path)`（当前实现一致，仅补文档性保障）。

### 低 / 提示
3. `health.py` 的 `get_evaluator()` 导入了并未使用的 `Evaluator`（仅装饰性），可改为在门面上 `isinstance`/`runtime_checkable` 断言，或删除未用导入，避免死代码。
4. `eval_set_info` 对“数据根内”路径仅存 `..config` 相对展示；若 `.gitignore` 未含 `eval/`，评估集会被 Git 纳入（评估集元数据量小，可接受，但建议默认加入 `.gitignore` 排除以防含敏感相关标注）。**提醒**：`eval/set.json` 属事实源/配置类，是否入库请按 §15 拍板。
5. `GraphRetriever` 当前遍历全部 `graph_nodes` 做子串匹配，数据量大时是 O(N)；个人库量小可接受，标注为 P2 优化位（构造倒排或前缀索引）。

### 评审期间顺手修复（承接代码缺陷）
- `evaluator/health.py`：残留死 import（`from ..git_service import git_service if False else None`）清理；`get_evaluator` 的 `...protocols`→`..protocols` 相对导入层级修正。
- `routers/eval.py`：`from ...config`→`from ..config`（越层级 ImportError）修正。
- `routers/settings.py`/`git_service.py`：启用 git 后 `PUT /api/settings/kb` 立即 `ensure_repo()` 物化 `.gitignore`（原先只改运行时键，git_ignore 不落盘）。
- `routers/main.py`：`eval as eval_router` 引入依赖——最终采用显式独立导入规避 `eval` 内置名在复合 from-import 中的解析歧义。

---

## 4. 遗留 / 下一步建议

| 项 | 类型 | 建议 |
|----|------|------|
| M4 sqlite-vec | 需用户拍板 | §16 Q4：是否接受 C 扩展依赖；接受则落地 `SqliteVecStorage` + 手动切换 + 全量回填 |
| 前端健康度/检索看板 UI | M5 未做到前端 | 新建看板页消费 `/api/eval/*`，展示健康度卡 + 三路指标对比 |
| search_service 迁入 HybridRRF | 中风险重构 | 按 §3-1 收敛融合单一来源 |
| `raw/` 是否纳入 Git 与评估集是否入库 | §15 开放问题 | 由你拍板默认策略 |
| ADR-3 状态文件推导真机核对 | 开放 | 用真实编译样本验证后再固化 |

---

*评审依据：设计文档 v0.2 + `server/app/knowledge/{okf_io,manifest,rebuild,git_service,protocols,storage/,retriever/,evaluator/}.py` + `server/app/routers/{eval,settings,git}.py` + `tests/test_m{1,2,3,5}*.py`。全量 `pytest` 47 passed。*