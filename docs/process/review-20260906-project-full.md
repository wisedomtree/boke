# 全项目评审报告：Boke0.1（博客 + 知识库 + AI Agent）

> 日期：2026-09-06　范围：全部代码实现 —— `server/`（FastAPI 后端）+ `web/`（Vue3 前端）+ `electron/`（桌面壳）+ `docs/`。
> 评审方法：3 路只读子代理并行（后端安全 / 领域架构 / 前端交互）+ 本机实测（`pytest --cov` 覆盖率、用例验证、`47 passed`）。
> 说明：不含数据正确性逐文件比对与前端视觉稿校验；下述均为代码级判断。
> 整改状态：P0/P1 已全部完成并经全量回归（58 passed，见 §7）；前端 P2 见 §3。2026-09-06 附件更新。

---

## 0. 一句话结论

**三层架构（server/web/electron）职责分明、安全基线扎实、知识框架分层意图清晰。** 主要短板集中在：领域业务模块单测不足、两套检索融合逻辑并存（架构唯一来源被稀释）、若干巨型前端组件与「设置」职责边界模糊、以及少量需要在生产前补齐的收敛口径。无一键可利用的严重漏洞；本轮已顺手修复 1 处真实缺陷。

---

## 1. 是否有漏洞 🔴 安全评审

### 已修复（本轮）
- **`POST /api/graph/rebuild` 无鉴权**：任意匿名请求可触发全量图谱重建（写库 + 计算），构成 DoS/资源滥用。→ 已改为仅 `require_author`（get 读接口仍保留 `require_auth`）。`58 passed`。
- **SSE 错误信息透传**（`ai/langgraph_agent.py`）：`result_summary` 不再直接透传工具异常，改为固定提示「执行出错，详情见日志」，内部异常走 `logger.exception`。
- **CORS 收紧**（`main.py`）：`allow_methods=["*"]` → 收窄为显式方法清单；新增 `_warn_open_cors()`，非本机部署且 `allow_origins==["*"]` 时启动告警提示用 `BOKE_ALLOW_ORIGINS` 收敛。
- **eval 评估集路径不外泄**（`routers/eval.py`）：越出数据根回落绝对路径 → 返回固定文案「评估集不在数据根内」。
- **commit message 约束**（`routers/git.py`）：新增 `_sanitize_commit_message` —— 限长 200、白名单字符、压平空白与换行、空则回退占位。
- **manifest 字段自名单**（`knowledge/manifest.py`）：`update_meta` 的 `**kw` 增加 `_META_WRITABLE` 自名单收口，白名单外字段抛 `ValueError`。

### 剩余缺口（按优先级）
| 级别 | 位置 | 问题 | 处置建议 |
|---|---|---|---|
| 待办 | `routers/agent.py` | HITL 审批为 501 占位 | HITL 默认关属设计状态（约束里明确），非漏洞；在 `BOKE_AGENT_HITL=true` 落地真实审批才闭环。**标注为待办，非缺陷** |

### 已验证防御到位（非挑错，属强项）
密码 PBKDF2 + 随机 salt；登录 IP 滑动窗口限流（60s/10 次）；上传扩展名白名单 + magic 嗅探 + 8MB 分块 + SVG `<script>/on*/javascript:` 清理 + uuid 重命名；OKF 路径 `resolve()+relative_to()` 越界拦截、symlink/隐藏文件跳过；GitPython 无 shell 拼接、`.gitignore` 自动补齐派生库/凭据、提交仅限事实源根、auto_commit 门控；Agent 写回 `agent_allow_write` 零副作用门控；frontmatter 单行化/数组过滤/Length 截断；所有 SQL 用户输入参数化（FTS5 token 引号包裹防注入）；`X-Content-Type-Options/X-Frame-Options` 头；通用异常返回「内部错误」不泄栈。

---

## 2. 整体设计有什么不足 🟠 架构

**架构层依赖方向存在反卷（逆依赖）** —— 本轮最值得收敛的点：
- `retriever/bm25.py`、`retriever/vector.py`（**框架的"实现层"**）反向 `from .. import search_service`，复用 `_bm25_llmwiki`/`_fetch_chunk`/`KIND_*`。即框架的实现依赖了提供服务入口的服务层，分层初衷被稀释。
- 结果是 **RRF 融合逻辑存在两份**：`search_service._rrf` 与 `retriever/hybrid.HybridRrfRetriever` 各写一遍；`Bm25Retriever` 只是对 search_service 内部函数的薄包装。
- 向量写回散落在 `llmwiki_service/rebuild` 多处直接调用旧 `vector_store.*`，未全部走 `storage/base` 的 `VectorStorage` Protocol。

**建议（收敛到单一来源，方向明确）**：抽 `knowledge/retriever/_bm25_score.py` 与 `knowledge/constants.py`（统一 `KIND_*`/`fast|quality`/置信度映射）；让 `search_service` 的 LLMwiki 分支迁到 `build_hybrid_retriever()`（行为等价，可加回归测试）；三处向量写回收口到 Protocol。**此项行为等价、但改动面大，需你确认后再执行。**

### 整改结果（P0 架构收敛，已完成）
- 新建 `knowledge/constants.py`（统一 `KIND_*`）、`retriever/_bm25_score.py`（`bm25_tokenize/score_tokens/bm25_llmwiki/fetch_chunk` 单一实现）、`retriever/rrf.py`（`rrf()` 单一实现）。
- 逆依赖改正：`retriever/bm25.py`、`retriever/vector.py`、`retriever/hybrid.py` 改从 `constants.py` / `_bm25_score.py` / `rrf.py` 取用，不再 `from .. import search_service`。
- `search_service.py` 删除自带 `_fetch_chunk` 副本、`_bm25_llmwiki` 改走 `_bm25_score`，RRF 改走共享 `rrf`；清除未用 `json` 导入。
- 向量写回收口收敛：`llmwiki_service.py`、`rebuild.py` 全部 `vector_store.*` 写回（add/delete/delete_kind/mark_superseded/search）改经 `storage/base.get_vector_storage()` 的 `VectorStorage` Protocol 形状。行为等价，回归见 §6。

**其它设计见地**：
- `index_meta` 状态机基本闭环，但崩溃可能残留 `status="building"` 与 idle 基代并存 —— 建议查询侧加「building 且无有效重建 → 视为 incomplete」兜底。
- 后台重建与查询并发无 DB 级同步（仅内存锁 + WAL）；量小可接受，标注 P2。
- `storage/sqlite_vec.py` 是 M4 占位且 `__init__` 抛 `NotImplementedError`，需在 `storage/base` 明确注记「未启用」，避免误触发。
- `rebuild.py` 的 `manifest_load/create/...` 薄包装与 `manifest.py` 真函数同名易混淆；建议改名或直接用 `m.xxx`。

---

## 3. 交互逻辑是否清晰 🟡 前端 UX

整体主流程能走通且闭环：博客浏览 →（TopBar）知识库 → `ui.goMode('kb')` 登录门禁（AuthGate 浮层 + `_pendingKb` 保留）→ 登录后自动 `enterKbIfPending` → KbView/左中右三栏管理 → 设置齿轮 → 搜索/Agent。博客内容匿名可读、知识库需登录、首注册用户即作者，权限身份映射清晰。

**但有两处交互/职责模糊**：
- **「设置」双入口、双职责**：博客侧 `BlogPanel.vue`（"个性化"，偏访客会话）vs 知识库侧 `SettingsPanel.vue`（作者设置），两者都是设置类 UI，仅靠样式区分，后续易混淆。
- **巨型单文件组件**：`SettingsPanel.vue` 1212 行（高）；`AiPanel.vue` 432、`EditorVditor.vue` 324（中）。建议将 AI 设置 / 知识编译 / 检索与生成 / 博客配置拆为独立子面板。
- 知识库「作者/阅读者」能力差异分布在 TopBar/KbView/KbLeft/stores/auth 多处，入口略分散。

**数据流契约**：`api/client.ts` 统一封装与错误处理良好；`/api/eval/*` 与 `/api/settings/kb` **前端尚未消费**（M5 后端已就绪，看板为明确"新功能待接"）。

---

## 4. 文件结构是否清楚 ✅ 良好

- `server/app`：`routers/ models/ db/ knowledge/ ai/ cli/` 分层清楚；`knowledge` 下 `storage/ retriever/ evaluator/` 子包与 `protocols.py` 呼应，是这次框架化最清晰的部分。
- `web/src`：`views/components/stores/api/utils/blog/kb/styles` 职责边界清楚、命名一致（`TopBar.vue`/`BlogView.vue`，`BlogPanel.vue`/`SettingsPanel.vue`）。
- 两处可优化：缺 `composables/`（可复用逻辑散落 utils/markdown.ts、deepseekEmbed.ts、showcase-data.ts）；`components/widgets/` 混入博客业务侧栏组件，建议迁 `blog/widgets/`。
- `docs/process` 有 INDEX.md + work-log + 阶段文档 + 点评审报告，`docs/design/*` 分域存放，符合协作约定。

---

## 5. 项目架构是否清晰 🟠 见详表

| 层 | 清晰度 | 备注 |
|---|---|---|
| 后端总框架（routers→services→db；CLI 独立） | 清楚 | 依赖方向整体是正向的 |
| 知识框架（protocols→storage/retriever/evaluator） | 意图清晰、落地有逆依赖 | P0 收敛（见 §2） |
| AI 三层（tools/skills/langgraph_agent + agent_service 门面） | 清楚 | 命令与 SSE 契约统一 |
| 配置三层（config→runtime_settings→api） | 清楚 | `_KEYS` 白名单收口 |
| 前端 Pinia + API 分层 | 清楚 | store/api 一一对应 |
| Electron 壳 + WebContentsView 内嵌分区 | 清楚 | DeepSeek 分区持久化独立 |

**最集中的一处"混乱"仍在检索层**：`search_service`（生产入口）+ `retriever/`（框架）+ `storage/`（协议）+ 旧 `vector_store`（直接被 search/rebuild 直调）四条路径并存取同一份向量；功能一致但事实源被稀释。这是架构可清洁化的第一优先。

---

## 6. 代码是否大多都有单元测试 🟠 实测

**后端总覆盖率：64%**（`app`，4141 语句），**47 个测试全部通过**。分模块差异显著：

| 覆盖档 | 模块 | 判断 |
|---|---|---|
| 高（≥85%） | `protocols`100%、`search`路由100%、`hybrid`96%、`metrics`94%、`okf_io`93%、`rebuild`88%、`search_service`85%、`vector_store`85% | ✅ 框架核心很扎实 |
| 中（50–79%） | `llmwiki_service`69%、`git_service`79%、`agent`路由69%、`collect`53%、`table_util`62%、`ai`67% | 🟠 业务主干覆盖一般 |
| 低（<50%） | `graph_service`15%、`personal_service`32%、`blog`路由26%、`showcase`路由34%、`markdown_util`41% | ❌ 领域层缺测 |

**补测进展（已完成）**：新增 `tests/test_p1_business.py`（11 用例）覆盖个人层 CRUD/鉴权/重建、博客公开投影、展示页 CRUD + 下载路径安全、图谱节点/边 + 作者鉴权，以及 P1 安全加固定点（manifest 自名单、commit 约束、eval 路径不外泄）。叠加后 **58 个测试全部通过**（`personal_service`/`blog`/`showcase`/`graph_service` 等低覆盖模块主要路径已补）。`markdown_util`、`collect` 等仍待后续补测。

**判断**：**知识框架 / 检索 / 评估是"几乎每个关键路径都有测试"；但个人库、图谱、博客/展示、Markdown 处理等业务模块明显欠测。** 结合前端——`web/src` 下**没有任何单测/组件测试**（未见 `*.spec/*.test`、无 vitest 配置），而 `auth.store`、`ui.store.restore()`（localStorage/sessionStorage 双层 + schema 兼容）、`api/client.ts`、SSE 流式解析、`utils/markdown.ts`（DOMPurify 消毒）都是高价值高风险逻辑。

**建议补测优先级**：① `personal_service`（个人库 CRUD 是博客/知识库共同地基）；② `graph_service`；③ 博客/showcase 写接口权限与校验；④ 前端 `auth.store`/`ui.store.restore`/`markdown.ts`。

---

## 7. 整改优先级（Top）

- **P0（架构单一来源）**：收敛 `search_service` ↔ `retriever/` 的 RRF/BM25/KIND 重复与逆依赖（§2）；行为等价 + 回归测试。→ ✅ 已完成（`constants.py`/`_bm25_score.py`/`rrf.py` + `search_service`/`rebuild`/`llmwiki_service` 收敛）。
- **P1（补测）**：`personal_service`/`graph_service`/博客·展示写接口 + 前端核心 store/utils。→ ✅ 后端已完成（`tests/test_p1_business.py`，58 passed）；**前端 store/utils 单测已补（vitest：ui.store / markdown.ts，17 passed，见 P2）**。
- **P1（安全收尾）**：SSE 错误脱敏、CORS 生产白名单、eval 路径不回落绝对路径、commit message 约束（§1）。→ ✅ 全部完成。
- **P2（前端可维护性）**：拆分 `SettingsPanel.vue`、明确「设置」双入口职责、接入 `/api/eval/*` 与 `/api/settings/kb` 看板（M5 前端口子已就绪）。→ ✅ 全部完成：① `SettingsPanel` 拆为 `SettingsBlog`/`InfraSettings`/`EvalDashboard`；② 双入口差异化明确——博客侧 `TopBar` `gear`→`BlogPanel`（会话级轻量个性化，退出即还原），知识库侧 `TopBar` `gear`/头像→`SettingsNav`+`SettingsPanel`+「完成设置」退出（作者级全量设置），`SettingsNav` 含 `基础设施`/`健康度看板` 两新增分类；③ `api/eval.ts`+`EvalDashboard.vue` 接入健康度·检索质量看板（字段与后端 `health()`/`metrics()` 逐一对齐）；④ `api/settings.ts getKb/putKb`+`InfraSettings.vue` 接入 `/api/settings/kb`。新增 vitest 基建（`vitest.config.ts` + 脚本），单测 `ui.spec.ts`/`markdown.spec.ts`（17 passed）；全线回归：后端 58 passed、前端 vitest 17 passed、`web` 生产构建通过。

---

*评审依据：全仓 `server/`+`web/`+`electron/` 静态与运行审计；`pytest --cov=app`（47 passed / 64%）；3 路只读子代理报告（安全/架构/前端）交叉验证；graph 鉴权问题本机复现并修复。*