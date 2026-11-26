# 工作日志（流水）

按日期追加条目：阶段目标、关键决策、产出物链接、完成摘要。

## 2026-11-20 —— 第68轮：P0 评估基线 + P1 记忆 v1（落地实施）

**触发源**：第67轮设计完成后，用户拍板「优先 P0 评估基线 + 记忆 v1」；同时确认「仅事实需审批」「首个 Expert Pack 做推理模型」「dsh 走原生插件」。

**A. P0 评估基线（后端）**
- `knowledge/evaluator/metrics.py` 重写：评估集 v2（`layer/scope/gold_chunk_ids/must_have_points`）；新增 Recall@K（chunk 优先）、P50/P95/P99 延迟、逐层指标、可选 trace；新增 `ProductionRetriever` 直接评估 `unified_search`（覆盖个人层）；旧 `hit@K/mrr/ndcg@K` 与 `metrics(None)` 契约保留。
- 新增 `knowledge/evaluator/eval_set_builder.py`：从真实语料生成分层候选集（标题/小节标题/标识符/标签组合），零 LLM；语料不足返回 `gap_to_target`，不虚构。
- `routers/eval.py` 增 `POST /run`、`POST /eval-set/bootstrap`；`GET /eval-set` 增分层/目标/缺口字段。
- `ai/agent_service.py` 的 `capabilities()` 状态真实化：读 `runtime_settings.llm_config()`，输出 retrieval/agent 运行时配置。
- 实际生成 `~/BokeData/eval/set.json`：当前语料仅 6 文档 / 1 个可检索块，产出 10 条候选（目标 120，缺口 110，如实展示）。

**B. P1 记忆 v1（后端）**
- `db/database.py` 新增 `memory_item / memory_edge / memory_history / memory_block`（双时间轴、软失效、append-only 历史、指纹唯一索引）。
- 新增 `knowledge/memory_service.py`：Markdown 事实源 `memory/<scope>/<id>.md`；ADD/INVALIDATE/NOOP 写入；type 分流审批（fact 进 pending，其余自动 active 且置信度 ≤0.79）；`recall`（相关×重要×时间衰减）；档案块生成；规则抽取；巩固/状态/从 Markdown 重建。
- 新增 `routers/memory.py`（全部作者权限）；`langgraph_agent` 每次请求注入档案块（额外 SystemMessage）；`routers/agent.py` 在 ask/stream 时把用户输入落记忆候选。

**C. 前端**
- `web/src/api/eval.ts` + `EvalDashboard.vue`：四路指标（含生产链路）、Recall@10/nDCG@10/MRR、P50/P95、分层表、评估集缺口、重跑与两段式生成候选集。

**D. 验证**
- 新增 `tests/test_m5_eval.py::test_eval_bootstrap_then_run` 与 `tests/test_memory.py`；全量后端测试 **195 passed**；`vue-tsc --noEmit` 通过。
- 后端已重启加载新路由（`/api/memory/*` 返回 401 而非 404）；前端继续运行于 `http://localhost:5173`。
- 设计文档与记忆库已同步：`project-memory/02-代码结构.md §4`、`01-功能设计.md §6.4`、`03-决策记录.md ADR-61`、`INDEX.md`。


## 2026-11-20 —— 第67轮：AI 三通道 / 组件详情态 / 知识库演进方案（调研 + 设计）

**触发源**：用户三点要求——① 三种 AI 对话目前都未真正实现，需实现路径与计划；② 侧边栏组件放大后要有真实详情内容，组件态 ≠ 窗口态；③ 知识库要重新思考定位（外置专家 + 更懂我 + 换模型可用），并参考 GitHub 项目与 Agent 记忆系统设计，补齐流程与性能评估。

**A. 调研（WebSearch/GitHub）**
- Agent 记忆：Letta/MemGPT 分层与 sleep-time、Mem0 四动作与 history、Zep/Graphiti 双时间轴、Cognee ECL、A-MEM 原子笔记、HippoRAG PPR、LlamaIndex/LangGraph/Claude 文件式记忆。
- 知识库/RAG：RAGFlow、Khoj、AnythingLLM、LightRAG、MS GraphRAG、RAGAS/TruLens/Phoenix；混合检索、重排、增量索引与评估的公开数据。
- 结论：单层向量 RAG 不够；需要「原子 claim → 编译词条 → 记忆/图谱 → 模型无关接口」四层；评估必须先有真实 query 的离线集。

**B. 设计文档**
- `docs/design/5-backend/ai-agent-design_v1.0.md` 增 §11「三通道实现路径与计划」：boke（配置闭环、会话持久化、步数预算、技能选择、HITL 审批）、dsh（MCP 优先、插件后置、探活/鉴权/Electron 承载）、deepseek-web（边界：不读知识库、剪贴板桥接）；P0–P4 计划与验收。
- `docs/design/4-frontend/sidebar-widget-framework_v1.0.md` 增 §11「放大面板设计」：inline/window/fullscreen/minimized 四态；`WidgetDef.detail` 元数据与 `mode` prop；Activity/Recent/Stats/Visit/Cats/Tags/Types/Toc 的详情内容清单；数据缺口（content_events、uptime、实时）与 P0–P4。
- 新增 `docs/design/2-architecture/knowledge-evolution-plan_v1.0.md`：知识库三职责（外置专家 / 个人模型 / 可移植上下文层）、参考项目与借鉴表、L0–L4 目标架构、记忆数据模型与四动作写入/巩固/遗忘、Expert Pack 规范与质量门、模型无关接口（MCP/context pack/模型能力登记）、全流程性能预算与优化清单、八类评估指标、P0–P4 路线、风险与 4 个待拍板决策。

**C. 现状校准**
- `boke` 已具备真实链路与 SSE，但当前 `llm=demo`（未配 Key）；dsh 为占位；deepseek-web 在 Electron 走 `WebContentsView`，浏览器下引导打开。
- 统计后端已有 `overview/trend/top-posts/sources/devices/activity`，足够支撑详情态；「每日编辑字数、站点运行时长」需新增事件表与 uptime 字段。

**D. 验证**
- 本轮仅文档与调研，无代码改动；服务保持运行（后端 8765 / 前端 localhost:5173）。


## 2026-11-19 —— 第66轮：设计文档补全（Agent / 知识库框架 / 侧边栏组件）+ Agent 写回技能修复

**触发源**：用户要求「启动服务」并「详细梳理 Agent 功能、知识库功能与框架、侧边栏组件框架，更新到设计文档」。

**A. 服务启动**
- 后端 `uvicorn app.main:app --host 127.0.0.1 --port 8765`（数据根 `C:\Users\adminT\BokeData`，当前 `llm=demo`）。
- 前端 `npm run dev` → `http://localhost:5173`（Vite 仅监听 IPv6 回环，用 localhost 访问；127.0.0.1 探测会失败）。
- 健康检查：`/api/health` 200、前端首页 200。

**B. Agent 修复（`server/app/ai/langgraph_agent.py`）**
- 补 `from ..config import settings`：原缺失导致 `wiki_maintain`（可写技能）构建时 `NameError`，被 `run/stream` 静默回落 demo，写回能力实际不可用。
- `InMemorySaver` 导入路径修正为 `langgraph.checkpoint.memory`（原 `langgraph.checkpoint` 路径在 HITL 开启时会失败）。
- 冒烟：`from app.ai import langgraph_agent` → `AVAILABLE=True`；已重启后端生效。

**C. 设计文档更新**
- `docs/design/5-backend/ai-agent-design_v1.0.md` 升 V1.2：新增 §10「现状全景」——入口、real/demo 降级、LangGraph 编排与 SSE 事件、8 个工具与 4 个技能、模型配置/重试/熔断、会话与 ledger 的真实含义、API 契约、前端交互、安全边界、9 条已知限制。
- `docs/design/4-frontend/knowledge-base-design_v1.1.md` 升 v1.2：改写 §4.2 收集（原始文件 + `collect_md` 派生双产物、状态机、格式矩阵、懒转换）、§5 数据与索引（磁盘/SQLite 对应关系），新增 §10「系统框架全景」——三主线、归一化、LLMwiki 管线、分块/向量/BM25/RRF/图谱、目录模型与迁移、派生表与重建、API 契约、前端三栏 IA、六维评测、9 条限制。
- 新增 `docs/design/4-frontend/sidebar-widget-framework_v1.0.md`：注册表（WidgetDef / 9 个系统组件 / 默认布局 / 扩展步骤）、数据流、WidgetItem 与三套页面方案、本地持久化、配置草稿、WidgetStage 弹窗能力、9 个组件数据来源、音乐子系统耦合、样式图层规则、8 条限制。

**D. 关键结论（文档中已固化的现状）**
- 记录层当前只有 FTS5 关键词检索，向量召回仅覆盖 LLMwiki；`sqlite_vec` 未落地，运行时回退暴力余弦。
- Agent 后端无会话持久化、无步数/预算上限；HITL 审批接口仍为 501。
- 侧边栏组件配置多为预留字段（仅 `types.config.types` 生效），布局只存本地。

**E. 验证**
- 后端导入冒烟通过；`/api/health` 200；前端 5173 可访问。
- 未跑全量前端单测（本轮无前端代码改动）。


## 2026-09-09 —— 编辑器迁移设计：Vditor → Milkdown（Crepe）方案定稿（待确认）

**触发源**：用户反馈 Vditor 难用，要求选型调研（isle-editor+turndown / tiptap / milkdown），随后确认采用 Milkdown 并要求输出设计与开发方案。流模式（无新 spec），按流水记录。

**需求摘要（已对齐）**：知识库编辑器替换为 Milkdown Crepe；Markdown round-trip 无损为硬约束（MD 文件为事实源）；现有编辑能力等价或明确降级；不改读取端 markdown-it 渲染栈；不做协同/公式/mermaid。

**关键决策（ADR，详见方案 §二）**：D-1 用 Crepe 不用 Kit 自拼；D-2 关闭 Latex 不装 katex；D-3 行号 gutter v1 砍掉（P3 可选）；D-4 AI 栏 UI 复用 + 数据层换 ProseMirror parserCtx 事务；D-5 引擎切换=KbMid 一行常量，EditorVditor 保留至 P3 回退；D-6 主题走 --crepe-* 变量映射 tokens。

**产出物**：`docs/design/4-frontend/editor-milkdown-migration_v0.9.md`（v0.9 草稿，含组件契约/数据流/功能对照 13 项/round-trip 用例 10 条/P0-P3 计划/风险 6 条/体积预算）。

**状态**：设计阶段完成，**等待用户确认后进入 P0 PoC**；确认后文档升 V1.0。

## 2026-09-08 —— 第29轮：组件统一弹窗体系 + 注册表化组件架构（GalaxyDisc 抽取 / 8 widget 拆分 / MusicStage 播放器面板）

**修改触发源**：用户三项需求——①音乐组件 5×5 显示面积扩展（上部柱子高了会顶出）+ 25 柱频谱映射重排（中心应为低频，当前外围一圈效果不佳）②歌曲选择弹窗太突兀，要有播放器效果；每个组件都可弹出统一窗口，增强组件体验 ③优化组件架构做隔离，保留扩展能力与代码清晰，提供接口获取数据。流模式（无新 spec），按流水记录。

**A. 需求①：5×5 面积扩展 + 频谱低频居中（`GalaxyDisc.vue`）**
- 5×5 栅格容器扩大显示面积（`galaxy-disc.vue` `.gp-grid` 尺寸/间距调整），高频柱顶出裁剪消除。
- 频谱映射反转：25 柱按「中心=低频、外环=高频」重排（频率 bin 从外环分配改为中心分配），视觉重心与音频低频一致。

**B. 组件架构注册表化（需求③）**
- `stores/player.ts`（新建）：Pinia setup store 单例——`ensureEl()` 懒创建唯一 Audio 实例，持有 tracks/cur/current/loaded/t/duration/playing/needClick/vol/mode/angle/angle2 全部状态与 pick/seek/togglePlay/toggleMode 等动作；多组件共享同一播放实例，互斥播放权天然成立。
- `components/widgets/GalaxyDisc.vue`（新建）：从 GalaxyPlayer 抽取星系圆盘可视化（自转双环/25 柱律动），纯展示组件、props 入 state 出。
- `GalaxyPlayer.vue` 重构：改消费 player store，圆盘渲染委托 GalaxyDisc，自身保留歌词/控件/曲目列表。
- **8 widget 拆分独立 .vue**（`components/widgets/` 新建 CatsWidget / TagsWidget / TypesWidget / StatsWidget / RecentWidget / ActivityWidget / TocWidget / VisitWidget）：原 WidgetBox 280 行 8 分支模板+逻辑逐个迁移；stats/totalWords 自足计算、activity 月历热力格、visit localStorage 演示数据均随迁，scoped 样式同步搬运。
- **统一组件接口**：所有 9 个 widget 一律 `defineProps<{ wid: WidgetItem }>()`，数据经 stores（blog/player/ui）获取，组件与容器解耦。
- `registry.ts` 加 `WidgetDef.component?: Component` 字段，SYSTEM_WIDGETS 9 项全部挂载组件引用——**新增组件 = 新建 .vue + 注册一行，容器零改动**。
- `WidgetBox.vue` 重写为 14 行纯渲染器：`widgetDef(id)?.component` + `<component :is>`。
- 配套：`stores/blog.ts` loadMeta 加 `_metaInflight` Promise 幂等守卫（拆分后多组件并发挂载防重复请求）。

**C. 统一弹窗体系（需求②）**
- `components/widgets/MusicStage.vue`（新建）：播放器效果面板——上部 GalaxyDisc 大圆盘 + 曲目名/进度条/控件（切曲/播放/循环模式/seek），下部曲目列表（当前曲高亮 + 3 柱均衡动画）；`onMounted` 调 `ps.ensureTracks()` 保证曲目未加载时可开窗。
- `components/widgets/WidgetStage.vue`（新建）：统一弹窗容器，挂 Desktop（Toast 同级）。Teleport to body + Transition（卡片上浮缩放进出场）；ESC/遮罩点击/关闭键三退出；music 分支走 MusicStage，其余走 `<component :is="def.component">`；wid 缺席时由 WidgetDef.defaultConfig 兜底构造。
- `MusicWidget.vue` 等所有 widget 标题行加 `.wt-exp` 放大按钮 → `ui.openWidgetPopup(id)`（复用既有 ui store 的 widgetPopup 状态）。
- `styles/app.css`：`.widget-c>div.wt` 直子选择器放宽为 `.widget-c .wt`（拆分后组件根不再是 .wt 直子）；新增 `.wt .wt-exp` 通用放大按钮样式、`.wstage-body .wt` 弹窗内标题同规格样式 + `.wstage-body .wt-exp{display:none}`。

**D. 回归验证（通过）**
- `vue-tsc --noEmit` 0 错误；`vitest run` 4 文件 37 用例全部通过（lrc/markdown/ui/tokens）。
- dev server 启动正常（5173）；HTTP 探活：首页、registry.ts、WidgetStage.vue、MusicStage.vue 全部 200（新组件经 vite 编译无错）。
- 历史日志噪音甄别：旧 vite 日志中 binaryEarth.ts 重复声明 / KbMid.vue v-else 报错均为编辑中间态 HMR 快照，当前磁盘代码已确认无此问题。
- 服务保持运行：后端 8765 / 前端 5173。

## 2026-09-08 —— 第21轮：初始页北纬45°俯视视角 + 初始页音乐精简 + 侧栏音乐组件（播放器+组件内管理）

**修改触发源**：用户四项需求（①初始页视角要俯视（澄清=约北纬45°看地球），更好看引力场与两球作用，当前偏平、远处月球井似脱离 ②初始页只放一首音乐，复用音乐组件但仅显示名字+5×5+歌词，圆盘与下方控件不显示 ③完成音乐组件，需建表存音频与歌词；初始页只选来播，主要内容来自侧边栏音乐组件 ④不懂就问）。流模式（无新 spec），按流水记录。经 AskUserQuestion 澄清三点：音乐组件=「播放器+组件内管理」；视角=「北纬45°看地球（投影层面）」；初始页精简=「保留柱状图」。

**A. 侧栏「音乐」组件完成（`web/src/components/widgets/MusicWidget.vue` 新建）**
- 替换 WidgetBox 中原「增量组件示例」占位（`WidgetBox.vue` music 分支）。
- 结构：GalaxyPlayer(compact) 播放器 + 曲目列表 + 管理面板（作者）。
- 播放器复用 GalaxyPlayer compact：圆盘/歌词或5×5律动/柱状/控件齐全，多实例互斥播放权；列表点击 `select(i)` 切曲并高亮（GalaxyPlayer 新增 `select` 暴露 + `change` 事件）。
- 管理（仅作者，`account.role==='author'`）：上传音频→POST /music/upload 取 filename→POST /music 建曲目；编辑名称/歌手/专辑/歌词(lrc_text)/可见；删除。复用第 19 轮 `music_tracks` 建表 + CRUD API，零后端改动。
- 初始页(hero)播放的正是本库中按 `ui.heroMusic.track` 选定的曲目——「初始页只选来播，内容来自音乐组件」。

**B. 初始页音乐精简（`GalaxyPlayer.vue` 增 `hero` 模式 + `BlogHero.vue` 传 `hero`）**
- `.gp.hero`：隐藏星系圆盘(`.gp-galaxy`)与控件行(`.gp-ctrl`)，仅保留曲目名(`.gp-meta`) + 歌词/5×5(`.gp-lyrics/.gp-grid`) + 响度柱状(`.gp-bars`)。

**C. 北纬45°俯视视角（`web/src/blog/binaryEarth.ts`）**
- 新增相机俯仰常量 `TILT_CAM=π/4`（cT/sT=0.7071），把整个场景绕屏幕 X 轴倾斜：
  - 地球粒子：投影用屏幕向上分量 `y2 = y0·cT − zr·sT`、深度 `z2 = y0·sT + zr·cT`，排序与三段绘制改用 z2（北极朝观察者倾斜、南半球隐背面）。
  - 月球轨道：垂直半轴 `0.46 → cos45°=0.707`，去掉旧「右端微翘0.10」hack（真倾斜替代），前后纵深更可读；近大远小 + 后方 alpha 衰减保留。
  - 月面粒子 drawMoonNow 同样加倾斜投影。
  - 银河阶段沿用同一 z2 排序保证过渡连续；引力场网格保持不变。

**E. 回归验证（通过）**
- `vue-tsc --noEmit` 0 错；`vite build` 成功（3.5s，仅既有 settings.ts 动态导入警告）。
- DOM 断言（playwright-core + msedge，`shot4_tmp.cjs`）：hero 播放器 `class="gp hero"`、无圆盘、无控件行、曲目名/柱状/歌词·5×5 保留、01 canvas 正常渲染、无 JS 错误。
- 视觉截图：`.trae-tmp-data/shots/6-hero-t1.png` `7-hero-t2.png`（间隔 5.2s 观察月球公转，供用户自查北纬45°效果）。
- 服务保持运行：后端 8765 / 前端 5173，用户可直接访问 http://localhost:5173 查看。
- 临时脚本 `shot3_tmp.cjs` `shot4_tmp.cjs` 保留待用户确认后可删。

## 2026-09-08 —— 第20轮：作者账号重置（admin/admin123）+ 音乐元素去白卡 + 月球环绕视角强化 + 地球 01 密度提升

**修改触发源**：用户四项需求（①作者账号重置为 admin/admin123，不影响其他用户数据，验证可登录 ②初始页右侧音乐元素移除白色背景直接显示 ③引力场视角优化，需能感受到月球环绕地球 ④地球 01 密度太低球体显空）。流模式（无新 spec），本轮按流水记录。

**A. 作者账号重置（`reset_admin_tmp.py`，项目根临时脚本）**
- 三段分支安全边界：admin 已存在且为 author → 仅重置密码（role 保持 author）；author 存在但用户名非 admin 且 'admin' 名被他人占用 → 冲突中止 return 2（绝不动他人数据）；'admin' 名可用 → author 改名 + 重置密码；空库 → INSERT 直接创建 admin（role=author）。
- 密码哈希复用 `app.auth._hash_password`（PBKDF2-SHA256，120k 迭代，`salt$iter$hash` 格式）。
- 沙箱验证（`BOKE_DATA_ROOT=.trae-tmp-data` 隔离库）：重置成功 → `POST /api/auth/login` admin/admin123 返回 200 + token；错误密码 401。**真实库（`C:\Users\adminT\BokeData`）被沙箱禁写拦截，需用户在自己终端执行 `.\server\.venv\Scripts\python.exe reset_admin_tmp.py`（无 BOKE_DATA_ROOT 环境变量）**。

**B. 音乐元素去白卡（`web/src/blog/BlogHero.vue`）**
- `.bh-player` 由毛玻璃白卡（rgba 背景 + border + box-shadow）改为 `background:transparent;border:none;box-shadow:none`，播放器组件直接悬浮于画面。

**C. 月球环绕视角强化（`web/src/blog/binaryEarth.ts`）**
- 轨道垂直半轴 0.30→0.46（前后纵深更可读）；长轴右端微翘 0.10（轨道面轻微倾斜，伪 3D 环绕感）。
- 月球近大远小：半径按公转深度 `lerp(0.76, 1.18, moonDepthK)` 缩放；后方 alpha 衰减 `lerp(0.62, 1, moonDepthK)`；前后判定改 `frontMix = smoothstep(-0.18, 0.18, sin(mAngle))` 连续混算（消除切点跳变）。
- `moonDepthK` 定义提前至月球块，井块复用同一深度值（删除重复定义）。

**D. 地球 01 密度提升（`web/src/blog/BlogHero.vue`）**
- 球面粒子 `n = Math.round((600 + ui.heroFx * 15) * 2.0)`（×1.44→×2.0，起步约 1200 粒），球体中空感消除。

**E. 回归验证（全绿）**
- `vue-tsc --noEmit` 0 错。
- 后端（隔离库）uvicorn 8765 + vite 5173 重启后：登录 API 200/401 双验证通过。
- playwright-core + Edge headless 两帧截图（`shot2_tmp.cjs`，间隔 5.2s）：`.trae-tmp-data/shots/4-hero-t1.png`（月球在右侧轨道上翘处、白卡已移除、密度饱满）→ `5-hero-t2.png`（月球公转至左下前方、近大更亮），环绕透视成立。
- 收尾：后台 uvicorn / vite dev 进程已停止；`reset_admin_tmp.py` / `shot_tmp.cjs` / `shot2_tmp.cjs` 保留待用户执行真实库重置后可删。

## 2026-09-08 —— 第19轮：引力场深度着色 + GalaxyPlayer 可视化（歌词/律动/柱状）+ 音乐 CRUD 全链路

**修改触发源**：用户三项需求（①引力场低区域颜色随深度加深 + 视角凸显两球空间关系 ②歌词去背景垂直固定 3 行 / 纯音乐 5×5 律动网格缓慢旋转 / 音频响应柱状上升动画，均置于图层 3 ③音乐信息表 + CRUD + 组件集成到初始页）。流模式（无新 spec），本轮按流水记录。

**A. 引力场视觉增强（`web/src/blog/binaryEarth.ts`）**
- 颜色随深度加深：地面横线 alpha 渐变由固定深雾改为「深度加权」——按行归一化深度 `d` 二次方衰减，近处 alpha 高、远处趋近 0；井壁/井底网格颜色随井深加深（井底最浓），形成从浅蓝到深色的层次感。
- 视角调整：地面网格整体抬升 + 两井（星球井/月球井）收腰参数微调，星球与月球的空间投影对比更清晰，凸显双球相互作用（月球井随公转移动的扫掠更醒目）。

**B. GalaxyPlayer 可视化五连（`web/src/components/widgets/GalaxyPlayer.vue`）**
- B1 歌词去背景 + 3 行窗口：移除歌词面板背景（纯文字展示），垂直布局固定显示 3 行（`lyricRows` 计算属性取当前行及后 2 行），当前行高亮。
- B2 Web Audio 接入：`ensureAudioGraph()`（AudioContext + createMediaElementSource + AnalyserNode fftSize=256/smoothing 0.8，在 play() 用户手势内激活，回连 destination 出声）；`bandAvg()` 分频段取均值。
- B3 纯音乐 5×5 律动网格：lrc 为空时渲染 5×5 立体网格（CSS 3D transform），中心区域映射高音、外围映射低音，网格整体 `rotateZ` 缓慢旋转动画。
- B4 响度柱状上升动画：检测到音频信号时柱状图随响度升高（高度 ∝ 频段能量），rAF 驱动 `updateVis()`/`visIdle()`。
- B5 图层管理：歌词/律动网格/柱状图统一 `.gp-l3{z-index:3}` 组件顶层渲染。
- TS 细节：`freqData: Uint8Array<ArrayBuffer>`（TS 5.7+ 泛型），否则 getByteFrequencyData 报 TS2345。

**C. 音乐信息表 + CRUD API（后端）**
- C1 建表（`server/app/db/database.py`）：`music_tracks`（id uuid hex / name / audio_path / lrc_text NULL=纯音乐 / artist / album / sort / visible / created_at / updated_at）+ `idx_music_sort`；`CREATE TABLE IF NOT EXISTS` 幂等，旧库自动补建。
- C2 路由重写（`server/app/routers/music.py`，241 行）：
  - `GET /api/music`（公开，默认 visible=1；表空回退旧文件扫描协议只读兼容；`?all=1` 需 author）
  - `POST /api/music` / `PUT /api/music/{id}`（作者；exclude_unset 部分更新，显式 `lrc_text:null` 切纯音乐）
  - `DELETE /api/music/{id}`（作者；仅删记录保留音频）
  - `POST /api/music/upload`（作者；50MB 上限 + 扩展名白名单 + 文件名清洗 + 同名自增 + 分块流式）
  - `GET /api/music/file/{fn}`（公开；`_safe_music_path()` 黑名单 + resolve/relative_to 双校验防穿越）
- 冒烟 10 步全过（`server\.venv` python + `BOKE_DATA_ROOT` 隔离）：回退扫描 / 401 / POST / DB 优先 / PUT 切纯音乐 / visible 隐藏 / DELETE 回退 / 上传清洗 / 非音频拒 / 路径穿越拒。

**D. 前端与 CRUD 集成（`web/src/components/widgets/GalaxyPlayer.vue`）**
- `MusicTrack` 增加 `lrc` 全文字段，清单一次返回歌词，删除 lrcCache/fetch 二次请求；watch(current) 直接 `parseLrc(tr.lrc)`。
- DB 化后初始页播放清单来自 `GET /api/music`（DB 优先，空表回退文件扫描），WidgetBox music 分支占位不动（本轮仅初始页应用）。

**E. 回归 + 截图验证**
- `vue-tsc --noEmit` 0 错 / vitest **37 passed** / `vite build` ✓。
- uvicorn + vite（`BOKE_DATA_ROOT=.trae-tmp-data` 隔离）+ playwright-core Edge headless 三连截图：`1-hero-galaxy.png`（初始页引力场整体）、`2-pure-grid.png`（纯音乐 5×5 律动网格）、`3-lyrics.png`（demo-song 纯文字歌词固定 3 行、无背景框）全部符合预期。
- 测试数据：`.trae-tmp-data/music/`（demo-song.wav+lrc / demo-pure.wav 纯音）；截图保留在 `.trae-tmp-data/shots/`。
- 收尾：后台 uvicorn / vite dev 进程已停止。

**补记（用户反馈「无变化」排查 + 强制重启验证）**
- 根因：5173 被陈旧 vite 进程（9/6 启动，PID 4640）占用——页面停留在两天前旧 bundle（HMR 断链不自动刷新）；8765 后端上轮已停，`/api` 全失败；`DATA_ROOT/web_dist` 不存在，无生产托管兜底。用户看到的一直是陈旧前端。
- 重启流程：`Stop-Process 4640` → uvicorn 8765 → vite 5173 → API 冒烟（`/api/music` 返回 DB 化清单）→ playwright 三截图复验，全部符合预期。
- 沙箱限制：AI 终端禁写 `C:\Users\adminT\BokeData\boke.db-shm`（默认数据根无法启动），故沙箱验证使用 `BOKE_DATA_ROOT=.trae-tmp-data` 隔离根；**用户正式使用需在自己终端以默认数据根重启**（无沙箱限制）。

## 2026-09-08 —— 第18轮：初始页引力场重构（参照相对论可视化图）+ 移除月球轨道

用户需求：引力场参照参考图做出立体感、网格相对较密；去除月球轨道。

**① 引力场网格重构（`web/src/blog/binaryEarth.ts` T8.3 块重写）**
- 平面正交网格 → **伪 3D 透视地面**：横线按 `v^2.5` 非均匀分布（近疏远密，透视压缩），纵线向消失点（星球中心）汇聚（远处横向收缩至 42%），行 alpha 随远近渐变形成深度雾（远处融入背景）。
- 引力井升级为**漏斗形**：洛伦兹核同时产生「向井轴水平收缩（收腰，井壁网格自然变密）」与「向下位移（井深 0.62R）」；距离纵向 ×1.35 → 井口呈透视扁椭圆；井轴落点在星球正下方地面（v=0.30 行）。
- 月球井随公转实时移动（x 跟随 mx，y 固定于地面行）；整体透明度仍与月球同步淡出（moonA），SettingsPreview 缩略卡不受影响。

**② 移除月球轨道（T8.2 块删除）**
- 删除主轨道实线 + 外圈虚线绘制块；月球保留公转与前后遮挡，仅不再绘制轨道线。

**③ 验证（全绿）**
- `vue-tsc --noEmit` 0 错 / vitest **37 passed** / `vite build` ✓ / playwright + Edge headless 截图 2 张（间隔 5s）：PAGE_ERRORS=0，透视地面、漏斗井收腰、深度雾清晰成立，月球井随公转移动，轨道已消失。
- 清理：dev server 已停止；`.shot.cjs` 与截图已删除；checklist T8.2/T8.3 注记已更新（轨道移除、网格重构）。

## 2026-09-08 —— 第17轮：读者设置入口（T10）+ TDZ 缺陷修复收尾

Spec：`.trae/specs/redesign-multiuser-music-hero/`（第 16 轮 ④ 实测缺口的修复轮）。

**① SettingsPanel 读者可达性修复（第 16 轮 ④ 闭环）**
- 新建 `ReaderSettingsDialog.vue`（Teleport z480，Esc/遮罩/按钮三路关闭），挂载于 `App.vue`。
- `TopBar.vue` openAccount 角色分流：reader → `ui.openReaderSettings()` 打开弹窗；author → 原 `kb.openSettings()`；头像 title 按角色区分。
- `SettingsNav.vue` visibleNavs 按角色过滤（读者仅 personal/account 两 tab）；`SettingsPanel.vue` AUTHOR_ONLY_TABS 矫正 + 读者资料表单 / 用户管理 UI / 初始页音乐配置组。

**② 冒烟实测（playwright + Edge headless，隔离 :8124/:5175，`BOKE_DATA_ROOT=server/.tmp-smoke`）**
- R1 注册登录 reader ✓ / R2 头像入口 ✓ / R3 弹窗可见 ✓ / R4 仅 2 tab ✓ / R5 读者资料表单 ✓ / R6 初始页音乐配置 ✓ / R7 Esc 关闭 ✓ / **R8 pageerror=0**（修复后）。
- R8 初跑捕获真实缺陷：`ReferenceError: Cannot access 'rp' before initialization`。

**③ TDZ 缺陷修复（`SettingsPanel.vue`）**
- 根因：`watch(tab, …, { immediate: true })` 首次回调在 setup 同步阶段执行，访问下方才声明的 `rp`/`managedUsers`（TDZ）。
- 修复：回调统一 `queueMicrotask(() => runTabInit(t))` 推迟到微任务——弹窗首帧仍完成初始化，且不打破 setup 完整求值；附带清理 SearchReplace 残留的旧 watch 闭包尾巴（语法错误）并补 `type SettingsTab` 导入。

**④ 回归与清理（全绿）**
- `vue-tsc --noEmit` 0 错 / vitest **37 passed** / `vite build` ✓ / 冒烟 R1-R8 全过。
- 清理：两个 dev server 已停止；`server/.tmp-smoke/`、`server/.smoke_prep.py`、`web/.smoke_test.cjs` 已删除。

## 2026-09-08 —— 第16轮：多用户架构 + 初始页音乐 + 视觉重设计 —— T9 最终回归验证与收尾

Spec：`.trae/specs/redesign-multiuser-music-hero/`（T9 收尾轮：ui.ts 补丁 + 三项自动化回归 + 浏览器实测 + 文档勾选）。

**① settings 同步小补丁（`web/src/stores/ui.ts` + `stores/auth.ts`）**
- `setHeroMusic(patch)`：登录态下 fire-and-forget 同步 `authApi.updateSettings`（PUT /api/auth/me/settings 合并写入，失败静默不阻塞 UI）。
- auth store `init()` / `afterLogin()` 后经 `applyServerHeroMusic` 以服务端 settings 恢复偏好，恢复路径不反向触发网络写，避免登录竞态；vitest 37 用例零回退。

**② 自动化回归（三项全绿）**
- 后端 `pytest -q`：**85 passed**（`.venv`）；前端 vitest：**37 passed**；`npm run build` 通过。

**③ 浏览器实测（隔离环境，playwright-core 替代 MCP）**
- 环境：`BOKE_DATA_ROOT=server/.tmp-e2e-data`（严禁触碰 `C:\Users\adminT\BokeData`）；后端 uvicorn :8123、前端 vite :5174（proxy→8123）。工具偏差：TRAE-browseruse MCP 不可用，改用 playwright-core@1.63.0 + 系统 Edge headless（channel msedge，回退 executablePath；`--mute-audio --autoplay-policy=no-user-gesture-required`）。
- 结果：**32/32 通过、pageerror=0**（e1「读者 UI 配初始页音乐」、g「作者用户管理 UI」两项如实 SKIPPED）。要点：
  - a/b/c：欢迎语与「星萤的知识博客」标题；暗色星系 cx=864 / w=792（≈55vw）+ 小行星带 56 粒；曲目「星河」进度推进与星系随播放旋转（44.08°→50.71°）；歌词当前行高亮（激活行=1）。
  - d：滚轮推进后音频 paused / 播放器随 hero 卸载移除（修复 v2 断言窗口竞态：改为轮询 paused 或 detached 双判据），暗隐收敛 --app-bg 无跳变。
  - f：注册 test-visual-980hms 成功且 role=reader；reader 开知识库被拦截（.layer-kb 未出现）；头像账号入口可点但设置面板不打开（.sp-title=0）；API 补偿：PUT /api/auth/me/profile 200 且刷新持久化、reader 调 GET /api/auth/users → 403。
  - e：PUT /api/auth/me/settings `{"settings":{"heroMusic":{"enabled":true,"volume":42,"track":"","loop":"all"}}}` 200 → GET me 合并读回一致 → reload 后播放器 audio.volume≈0.42（audio 优先 / localStorage 分桶回退双通道成立）。
  - v2→v3 修复：f2 注册后 hero 重挂载致顶栏移出视口（改 page.reload() 重建干净状态 + 头像 title 前缀选择器 `[title^="账号设置"]`）。

**④ T9 实测发现（待后续修复）**
- **SettingsPanel 读者可达性缺口**：SettingsPanel 仅挂载作者层 `KbMid.vue`（KbView 仅 `auth.isAuthor` 渲染），reader 登录后 UI 无设置面板入口——读者资料表单与「初始页音乐」配置在界面上不可达（BlogPanel 亦无 heroMusic 控件）。本轮相关验证走 API 补偿；建议后续将 SettingsPanel 提升到博客层挂载。

**⑤ 文档与清理**
- tasks.md T1-T9、checklist.md s1-s8+回归逐项勾选（含 API 补偿/SKIPPED 注记）；本条即第 16 轮流水。
- 清理：两个 dev server 已停止；`server/.tmp-e2e-data` 已删除（Test-Path=False 复核）。

## 2026-09-08 —— 第15轮：前端多用户 / 重命名余量 / 个性化音乐配置（T4b / T3.1-T3.3 / T5.5）

Spec：`.trae/specs/redesign-multiuser-music-hero/`。约束：不改 BlogHero.vue / binaryEarth.ts；GalaxyPlayer 仅加配置消费逻辑。

**① T4b 重命名余量（6 处）**：src 内「知识花园」→「知识博客」全部清零；构建后 `web/dist` 与 `.trae`/docs 外零残留。

**② T3.1 多用户前端适配（`web/src/api/auth.ts` + `web/src/stores/auth.ts`）**
- 新增 `UserProfile`、`ManagedUser` 类型；`AuthUser` 扩展可选 `display_name/profile/settings`。
- authApi 新增：`updateProfile`(PUT /auth/me/profile)、`updateSettings`、`listUsers`(GET /auth/users)、`resetUserPassword`、`deleteUser`。
- auth store：`init()`/`afterLogin()`/`logout()` 挂点 `ui.reloadForUser()` 切偏好桶；新增 `updateProfile` action（返回完整用户视图整体替换）。

**③ T3.3 ui store 分桶 + heroMusic（`web/src/stores/ui.ts`）**
- 持久化分桶：访客 `boke-ui`、登录用户 `boke-ui.<username>`（键以 `auth.user?.username` 存在性为准，ui.spec 兼容）；会话覆盖仅对访客生效；author 层白名单含 heroFx/heroMusic。
- 新增导出 `HeroMusic`（`{ enabled:true, volume:60, track:'', loop:'all'|'one' }`）与 `setHeroMusic(patch)`（volume clamp 0~100）；`reloadForUser()` 清会话覆盖并重载当前桶。

**④ T3.2 设置→账号区角色分流（`web/src/components/Ui/SettingsPanel.vue`）**
- author：沿用 account.md 名片表单 + 新增「用户管理」块（GET /auth/users 列表、内联输入重置密码、删除走 ConfirmDialog 二次确认；author 行无删除按钮）。
- reader：个人资料表单（昵称/简介/头像边框/社交链接 → auth.updateProfile；不含头像上传，读者接口 403）+ 修改密码复用。
- 访客：未登录提示。进入 account tab 时拉用户列表并初始化读者表单。

**⑤ T5.5 个性化音乐配置（SettingsPanel + `web/src/components/widgets/GalaxyPlayer.vue`）**
- 设置→个性化→「初始页音乐」块：开关 / 音量滑杆 / 曲目下拉（进 personal tab 时 GET /api/music 拉曲目）/ 循环方式切换；改动即写 ui.heroMusic（分桶自动持久化）。
- GalaxyPlayer 仅非 compact（初始页）消费：onMounted 按偏好初始化音量/循环/曲目（track 按 id 匹配下标）；deep watch heroMusic 实时应用、开关 watch 控制播放；`musicOn` 门控渲染（enabled=false 隐藏不播）；侧栏 compact 保持本地行为。

**验证**
- vitest **37 passed**（4 文件，含 ui.spec 11 用例，分桶改造零回退）；`vue-tsc --noEmit` **零错误**（BlogHero 此前报错已消除）；`vite build` 通过（3.56s）。
- Grep「知识花园」：src/server 零残留；`.trae` specs 与旧 dist 允许，重建后 dist 亦清零。

## 2026-09-08 —— 第14轮：前端音乐播放组件（T5.2 LRC 解析器 / T5.3 GalaxyPlayer 星系播放器 / T5.6 music widget 改造）

Spec：`.trae/specs/redesign-multiuser-music-hero/`（s4/s7 前端部分）。约束：不改 BlogHero.vue / binaryEarth.ts / stores / SettingsPanel（W1 Agent 并行开发中）。

**① LRC 解析器（新建 `web/src/utils/lrc.ts` + `lrc.spec.ts`）**
- `parseLrc`：一行多时间标签（`[mm:ss.xx]`/`[mm:ss]`/`[mm:ss:xx]`）展开为多行，元信息标签与空行忽略，毫秒按位数折算（2 位厘秒 / 3 位毫秒），结果按时间升序。
- `currentIndex`：二分查找「最后一个 time <= t」的行下标，t 早于首行返回 -1。

**② GalaxyPlayer（新建 `web/src/components/widgets/GalaxyPlayer.vue`）**
- Props `compact?`；主题取 `useUiStore().theme`：深色=太阳系 SVG（分层圆替代渐变 defs，规避多实例 SVG id 冲突）、浅色=01 字符环 + 月球核心；rAF 匀速旋转，播放加速 / 暂停指数减速至停止（非 animation-play-state 硬停）。
- 歌词：仅 `has_lrc` 时 fetch `lrc_url`（带 /api 前缀兜底 + Map 缓存 + 过期响应丢弃），当前行高亮并平滑滚动居中；无歌词显示曲目名 + 「暂无歌词 · 星际漫游中」。
- 控件：播放/暂停（Icon 注册表无 pause → CSS 双竖条自绘）、上一/下一曲、音量 0-100（accent-color）、循环模式切换（列表循环 / 单曲循环，audio.loop）；点击星系本体亦可切换播放。
- `GET /api/music` 经 `http.get('/music')` 拉清单；失败/空显示「暂无曲目」；autoplay 被浏览器拦截 → 星系底部「点击播放」提示态。
- 单例 audio（组件内唯一 `<audio>` 复用，切曲不重建）+ 模块级互斥播放权（初始页与侧栏多实例不会同时发声）。
- `defineExpose({ pause, fadeOutAndPause })`——后者 rAF 音量渐变至 0 后暂停并恢复音量，供初始页滚动离场淡出。

**③ WidgetBox / registry**
- `WidgetBox.vue`：music 分支由黑胶占位改为 `<GalaxyPlayer compact />`（复用 music widget id 与启用状态，已保存配置不受影响），删除 `.music-box`/`.m-info` 占位样式。
- `registry.ts`：music 描述改为「星系音乐播放器」，id/标题/默认启用状态不动。

**验证**
- vitest **37 passed**（4 文件，含新增 `lrc.spec.ts` 9 用例）；`npx vite build` 通过（270 modules）。
- `npx vue-tsc --noEmit` 仅报 `BlogHero.vue` 2 处（BELT/fadeStyle，W1 Agent 并行修改中的文件，与本轮产物无关）；本轮 5 个文件零类型错误。

## 2026-09-07 —— 第13轮：初始页动效修复 + 欢迎语改访客向 / 全站显示问题排查修复 / 博客·KB 按钮交互优化

用户需求：「1. 修复初始页面动效显示问题，确保动效能够正常加载和展示。调整欢迎语逻辑，将欢迎对象从作者本人修改为其他访问用户。2. 对系统进行全面的显示问题排查（布局错乱/元素错位/内容截断等），同时优化博客和知识库相关按钮（样式统一/点击反馈/位置布局）。」

**① 初始页动效修复（BlogHero.vue）**
- 根因：App.vue 缺 RADII/DENSITIES import 导致 tokens 链路断裂、动效初始化异常；补齐 import 后恢复。

**② 欢迎语改访客向（BlogHero.vue）**
- PHRASES 打字机文案 3 句全部改为访客向：「这里沉淀着博主的文章、项目、视频与收藏。」「一处沉淀，多形态绽放：欢迎随意浏览。」「愿每一次到访，都有新的启发。」
- badge「欢迎来访」；CTA「开始探索」；bio「精选自博主的公开文章与收藏」。
- 移除 useAuthStore 回退：`sayName = account.data?.name?.trim() || '博主'`（展示博主名而非登录者）。
- 浅色版标题拆两行结构（`.bh-lgreet` 小字 + `.bh-lmain` 大字），新增对应 CSS。

**③ 全站显示问题排查（清单 + 修复）**
- 文章重复：数据库 4 篇 = seed 跑 2 次的数据问题 → `personal_service.py` 新增 `find_doc_by_title(title, kind)`，`cli/main.py` seed 循环改为查重跳过（echo「新写入 X 条、跳过已存在 Y 条」）。
- BlogPanel 三栏宽上限滑块填充错位：track 用 `linear-gradient(... var(--p,50%))` 但从未绑定 `--p` → 新增 `rangeStyle(v,min,max)` 按值换算百分比注入。
- 个性化面板遮挡顶栏：mask `z-index:42` > topbar `z-index:6` → 改 z5 + `cursor:pointer`，并补 Esc 关闭（window keydown 监听，`onBeforeUnmount` 清理）。
- BlogHero 深浅切换 canvas 空白：原 `onMounted` 仅初始浅色构建 → 新增 `watch(isDark)`：转深色断开 ResizeObserver，转浅色 `nextTick` 后 `buildParts()` + 重挂 observer。
- TOC 在右栏尾部需滚动：`registry.ts` detail 方案生成时 TOC `order:-1` 置顶。

**④ 博客/KB 按钮优化（app.css）**
- 尺寸统一：`.vctrl` 32→30px（与 `.icon-btn` 一致）。
- 点击反馈：新增 6 条 `:active` 按压规则——`.nav-item`/`.mt-opt`(scale .97)、`.vctrl`/`.icon-btn`(.92)、`.fs-btn`(.93)、`.btn`(.98)；`.mt-opt` transition 增补 transform 并补 hover 色反馈。
- 布局：TOC 置顶即按钮/组件位置调整项（见③）。

**验证**
- vitest **28 passed**；vite build 通过。
- 浏览器实测（TRAE browseruse，dev 5176）：首页快照确认访客向欢迎语（badge/标题/打字机/CTA）；hero 在线时合成 wheel 推进至 p≈0.5 → 切浅色 canvas 挂载（1725×1225）→ 切回深色 canvas 移除、太阳系 SVG 出现 → 二次浅色幂等重建；BlogPanel 滑块 `--p:67%` 与 blogCap 2000px 精确对应；mask z5 顶栏可点、Esc 关闭生效；详情页右栏 TOC 首位；`:active` 6 条规则注入确认；访客点「知识库」弹 AuthGate（门禁正常，非 bug）；控制台无应用级错误。
- 浏览器实测方法备忘：hero 未滚动时顶栏 `pointer-events:none` 为设计（TopBar `tbHeroStyle` p≤0.001）；`browser_evaluate` 仅支持无 `return` 的单表达式（含 `return` 的一律得 undefined）；滚轮需对 `.blog-hero` 合成 WheelEvent（`target += deltaY*0.0015`，deltaY 350≈推进 0.52，900 会触发 enter 直入）。

## 2026-09-07 —— 第12轮：月球自转+01深度排序 / 去跟随遮罩闪动 / 个性化系统化梳理与 P0-P10 全量修复

用户需求：「1.月球也需要旋转，月球内部的01排序太混乱了 2.月球好像跟随了一块颜色遮罩，这块颜色移动时会闪动 3.个性化中许多的功能不可用（壁纸功能/内容面调节等），编写文档梳理清楚个性化功能，系统性设计并理清逻辑。」

**① 月球：慢速自转 + 01 粒子深度排序（`binaryEarth.ts` L386-411）**
- 月球粒子改为球面投影 + 独立自转（`mRot = t*0.16`，约 40s/圈），01 粒子按自转后的观察深度排序绘制（背面先画、正面后画），消除「01 排序混乱」。
- 明暗按「自转后朝向观察者的程度」连续计算（`q.f` 0=月背..1=月面），无二值跳变。

**② 月球：移除跟随辉光遮罩（`binaryEarth.ts` L391）**
- 根因：跟随月球的辉光色块被地球粒子缝隙透出，随月球移动即「遮罩闪动」来源——整块移除，大气辉光只保留在星球本体。

**③ 个性化系统化：设计文档 + P0-P10 全量修复**
- 设计文档（已批准）：`docs/design/4-frontend/personalization-system_v1.0.md`——现状盘点（入口×持久层/配置项生效状态总表/数据流）、问题清单 P0-P2 三级共 10 项（含代码级证据）、信息架构（双面板分工/personal tab 5 组重排/联动禁用矩阵）、变量映射定案、逐项修复方案。
- **P0 批次**：P2 实底模式通透度滑杆禁用+hint 联动（SettingsPanel）；P3 `--l3-a` 死变量清除、KB 顶栏改消费 `--tb-a`、ui.ts 注释纠偏；P4 heroFx 深色主题去 `!isDark` 跳过（BlogHero）。
- **P1 批次**：P1 壁纸博客初始页不可见（`.blog-hero` z60 实底 vs `.bg-wall` z0）——playwright 实测可见性后修复；P6 l2Opacity 口径统一（store clamp 40~100 与 UI 滑杆一致）；P5 死属性 `data-style-preset` 删除；P7 bgEffect=off hint 文案对齐。
- **P2 批次**：P8 BlogPanel 文案失实（persist 对 BlogPanel 入口强制 session，文案不动）；P9 预览缩略卡与全局令牌同源（**新建 `src/theme/tokens.ts`** 共享 RADII/DENSITIES，App.vue 与 SettingsPreview 同源消费）；P10 壁纸上传失败补 toast 反馈。

**验证**
- vitest **28 passed**（19 旧 + 新增 `src/theme/tokens.spec.ts` 9 个：3 radius × 3 density 全组合断言 `--pv-r`/`--pv-gap` 与 RADII/DENSITIES 一致）；vite build 通过。
- P9 端到端验证方式变更：playwright 截图受 headless rAF 节流（Hero tick 停摆→顶栏隐藏）+ KB 作者门禁 + 网络mock 时序多重障碍，改为 **vitest 组件级断言（3×3 全组合，覆盖优于原 4 组合截图）**并可留作长期回归资产。
- 临时验证脚本（verify-p9.mjs / verify-wall.mjs）与 shots-p13/ 已删除。

**环境备忘（后续 e2e 参考）**：headless Chromium 需防节流 args（`--disable-background-timer-throttling` 等 3 项）；`auth.init()` 仅在有 token 时调 `/auth/me`（mock author 需同时 seed `boke-auth-token`）；未登录点「知识库」走门禁浮层（`.auth-mask`）而非切换。

## 2026-09-07 —— 第11轮：月球公转闪动修复/白底配色增强 + 权限收敛（知识库仅作者）+ 博客侧改头像入口

用户需求：「1.月球会有闪动，颜色也不明显（白背景）2.我是作者但不能修改头像；需明确权限——知识库只有我能进，其他任何用户目前只有 boke 的浏览权。」

**① 月球：公转前后半圈 alpha 跳变消除 + 白底色彩增强（`binaryEarth.ts` L359-421）**
- 根因：公转用二值判断（`sin(mAngle)>0`）切前后半圈，切点处 alpha/亮度突变=闪动。
- 修复：moon 状态新增 `frontMix = smoothstep(-0.18, 0.18, sin(mAngle))`，alpha 与明暗全部改由 frontMix 连续混算（`(0.70+0.30*f)*alpha*(0.74+0.26*frontMix)`）。
- 配色：色基由接近纯白改为 `col.landDeep`（品牌紫），高光混白 `0.06+0.30*f`，暗侧混 ocean 0.40——白背景下轮廓与色彩明显。

**② 权限收敛：知识库（kb scope）仅 author 可进，其余用户仅博客浏览**
- 后端：`routers/` 10 个 kb 路由（personal/llmwiki/collect/settings/agent/git/eval/ai/graph/upload）`require_auth → require_author`；`account.py` 的 PUT /api/account 与 POST /avatar 同升 author；`scope_guard` 增加角色校验（reader 访问 kb scope 返回 403「知识库仅作者可访问」）；`graph.py` GET 同升。
- 前端：门禁判据 `auth.loggedIn → auth.isAuthor`（Desktop/BlogAbout/BlogMain/PostCard/TopBar 共 5 处）；`KbView` 渲染条件改 `auth.isAuthor`；`requestKb()` 重写（author 放行 / 访客弹登录门禁并记 `_pendingKb` / reader toast 拒绝）；`enterKbIfPending()` 加 isAuthor 校验。
- 测试：`test_p1_business.py` reader 读 KB/graph 断言 200 → 403；`ui.spec.ts` goMode mock 用户补 `role:'author'`。

**③ 头像：博客侧作者直达改头像（TopBar.vue）**
- 博客顶栏（登录后）新增头像按钮（复用全局 `.avatar` 样式，无头像时显示用户名首字母）：作者点击 → `setSettingsTab('account') + goMode('kb') + kb.openSettings()` 直达知识库账号设置（上传头像/资料/密码）；reader 点击 toast 拒绝；访客不显示（登录走「知识库」入口，避免顶栏出现博客主名字的误导头像）。

**验证**
- 后端 pytest **11 passed**（权限矩阵更新后全绿）；API 实测：anon kb/docs 401、reader 403、author 200、anon/reader search(kb) 401/403、reader search(blog) 200、reader PUT account 403、author 200。
- 前端 vitest **19 passed**；vite build 通过。
- playwright（Edge headless，`web/shots-p11/`）：月球 12 帧 @400ms 公转连续无跳变、紫色清晰（moon-00/04/08）；访客点知识库弹登录门禁（gate-visitor）；reader 点知识库 toast「知识库仅作者可访问」且不切换（reader-toast）；作者点博客顶栏头像直达 KB 账号设置、激活 tab=「账号」（author-kb-account）。临时脚本已删。

**环境备忘**：本机 dev 后端需 `BOKE_DATA_ROOT=<repo>/server/devdata`（沙箱不可写 `~/BokeData`）；若后端为旧进程，重启命令：
`cd server; $env:BOKE_DATA_ROOT=(pwd).Path + '\devdata'; .venv\Scripts\python.exe -m uvicorn app.main:app --port 8765`

## 2026-09-07 —— 第10轮：刷新即回初始页（heroOnce 改为内存态）

用户需求：「我需要能够访问到初始页」。经确认选定方案：**刷新即回初始页**——F5 / 新开页面重新出现 01 星球封面，同一次访问内切换视图/文章/返回不重复打扰。

**实现（heroOnce 持久化策略调整，三处）**
- `stores/ui.ts`：① `restore()` 删除从 `sessionStorage['boke-hero-once']` 恢复的逻辑（刷新后回到默认 false → 封面重现）；② `setHeroOnce()` 去掉 sessionStorage 读写，仅内存赋值；③ 状态注释同步更新。
- `blog/BlogView.vue`：仅更新 3 处过时注释（原「刷新后 restore 提前隐藏」机制已移除）。行为逻辑零改动——watch if 分支（封面挂载）与 else 分支 `assembled=true` 兜底在新场景下依然正确；`auth.afterLogin` 的 `setHeroOnce(false)` 复位保留，登录后仍会再次呈现。
- `blog.currentPost` 无持久化 → 刷新后必然回到 home，封面必然重现，无边界冲突。

**验证（playwright-core + Edge headless，截图 v1~v5 临时即删）**
- A 首次打开：封面出现 ✓（v1）
- B 滚轮推进进入：三栏组装可见 ✓（v2）
- C 会话内切「关于」→ 回「首页」：封面不重现、内容可见 ✓（v3/v4）
- D `page.reload()`：封面重现（回初始页）✓（v5）

**回归**：前端 vitest **19 passed**；`web` 生产构建（vue-tsc + vite build）通过；临时脚本/截图/Edge profile 已清理。

## 2026-09-07 —— 第9轮：刷新后首页空白修复 / 月球可见度提升 / 银河中心最小间距（playwright 截图验证）

按用户 3 条反馈迭代，全程用 playwright-core + Edge headless 截图实锤与复验（`web/shots/v1~v6`，临时脚本跑完即删）。

**① 刷新后首页内容不显示（回归第8轮③引入）**
- 根因链：`restore()` 恢复 `heroOnce=true` → `heroActive`（含 `!heroOnce`）为 false → `BlogView` watch 走 else 分支，但 `assembled` 保持 false → 三栏 `.bcol` 永远 `opacity:0`（截图 v6 前身 shot-3-reload 全空白实锤）。
- 修复：`BlogView.vue` watch else 分支（封面未激活）补 `assembled.value = true` —— 封面不在场时三栏必须处于已组装态；正常进入流程已先置 true，无副作用。截图 v6 验证：刷新后首页完整可见。

**② 月球可见度 + 有序性**
- `binaryEarth.ts buildMoon`：字号 `7+rand*6` → `8.5+rand*5`（更大、方差更小）。
- `drawMoonNow`：新增月面径向辉光衬底（`lighter` 混合，`col.glow` 0.20*alpha）；01 面色更亮（`0.24+0.50*f`）、暗侧混色减轻（0.34→0.28）、alpha 抬高（`0.62+0.38*f`，背面 0.6→0.72）、字号方差收窄（`0.72+0.28*f`）。
- `BlogHero.vue`：月球粒子 220 → 260（默认 ~340）；轨道虚线 alpha 0.20 → 0.30。
- 截图 v1/v2（两个公转相位）：月球呈饱满 01 球 + 辉光，可辨识度显著提升。

**③ 银河中心最小间距（用户要求「每个01都有最小距离」）**
- `binaryEarth.ts buildBinaryEarth`：亮核粒子改为**最小间距拒绝采样**（Poisson-disk 思路）——在计入旋臂扭转（TWIST）与盘面压扁（0.78）的最终单位坐标上互检，每轮保留离已放置粒子最远的候选（40 次尝试封顶），`minD=0.025`（galR 单位 ≈ 屏幕上 15px+，大于多数 01 字号）；亮核径向铺展 0.18 → 0.23，旋臂起点 0.24 → 0.27 让出核心空隙。
- 复杂度 O(bulge²·tries) ≈ 50 万次比较，一次性构建开销可忽略；`SettingsPreview.vue`（hero=0 静态缩略，银河坐标不参与渲染）不受影响。
- 截图 v3/v4：中心区域每个 01 清晰分离，不再重叠成团。

**回归**：前端 vitest **19 passed**；`web` 生产构建（vue-tsc + vite build）通过；沙箱拦截 Edge/npm 缓存写入导致的非零退出码与源码无关。

## 2026-09-07 —— 第8轮：月球更明显/去闪烁/初始页与首页切换修复

按用户 3 条反馈迭代。

**① 月球更明显、01 密度提高**
- `BlogHero.vue`：`buildMoon(Math.round(220 + ui.heroFx*1.2))`（默认 ~290 粒子，原 ~118）。
- `binaryEarth.ts buildMoon`：字号 `s:7+rand*6`（原 5~10）、`mag` 抬高到 0.85~1.15、明暗梯度更清晰。

**② 01 不闪动**
- 根因：月球每帧按自转 `mrot=t*0.28` 重算明暗 → 01 明暗随帧变化=闪烁。
- 修复：`buildMoon` 用 `ph` 存**静态明暗**（面向观察者 z>0 更亮，不随时间变）；`drawMoonNow` 去掉自转、改用 `mp.ph` 恒定明暗，同时调高亮度下限（`0.55+0.45*f`）与前景对比。
- Earth 侧已确认无 `tw/sin(t)/part.ph` 时间闪烁（第7轮已移除，本轮 grep 复核）。

**③ 初始页↔首页切换：主题一致 + 隔离 + 加载**
- **切换 bug（第7轮引入）**：`BlogHero.enter()` 同步 `setHeroOnce(true)` → `heroActive`（含 `!heroOnce`）立即变 false → 英雄页被**瞬间卸载、1s 退出动画不播**。
- 修复：移除 enter() 里的置位；`BlogView.onEnter` 在退出动画播完（1050ms）后统一 `setHeroOnce(true)`；`heroActive` 保留 `!heroOnce`（刷新后 restore 提前隐藏已看用户），watch 内 `if(ui.heroOnce) return` 兜底 + 离开封面（切走/打开文章）时也标记已看。
- **主题一致**：`BlogHero` 背景/边缘渐变/文字颜色从硬编码（`#0b0d16`/`#FCFCFA`/`#1d1d26` 等）改为跟随主题令牌（`var(--app-bg)`/`var(--paper)`/`var(--ink)`/`var(--ink-2/3)`/`var(--line)`），初始页与首页（预设/强调色）观感一致、过渡无缝；登录后复位 `heroOnce` 逻辑不变。
- 隔离：英雄页 fixed 全屏 z60 覆盖首页，进入动画期间不提前卸载。

**回归**：前端 vitest **19 passed**；`web` 生产构建（vue-tsc + vite build）通过。遗留：审计报告 §三 P0/P1 修复项仍待用户确认后实施。

## 2026-09-07 —— 第7轮：初始页月球重构 / 壁纸与图层2 / 初始页频率 / 主题冲突 / 全项目审计

按用户 4 条反馈逐项落地并输出审计文档（`docs/design/audit-report_v1.0.md`）。

**① 月球 01 化 + 赤道绕行 + 遮挡 + 慢速 + 距离公式**
- `binaryEarth.ts`：新增 `buildMoon()`（01 粒子球面）；月球由 01 组成（球面投影 + 缓慢自转），轨道投影为赤道面扁椭圆，公转 `t*0.30`（约 20s/圈）；按 z 轴三段绘制实现遮挡（背面地球 → 球后月球 → 正面地球 → 球前月球）；月半径=0.4R，球心距=`2R+r`（用户指定公式）。
- 地球 01 去闪烁：移除 `tw=0.78+0.22*sin(t*2.1+ph)` 时间闪烁，改静态 `mag` 方差；新增 `keep`：大陆粒子全保留、洋面抽稀 38%，大陆轮廓更清晰；大陆字号 ×1.3、亮度 ×1.06。
- `BlogHero.vue`：`buildMoon()` 构建并传 `moonParts`（粒子数随 heroFx）。

**② 壁纸不可用（403 根因）+ 图层2边界 + 初始页频率**
- 根因：`/api/upload/*` 用 `require_author`，reader 上传壁纸被 403。放宽为 `require_auth`（与头像一致，`upload.py`）。
- 图层2边界：`App.vue` 有壁纸时 `--l2-a/--tb-a` 封顶 0.88/0.92；`app.css` 有壁纸时 `--glass-filter:blur(16px) saturate(1.5)` + `.widget-c/.blog-main` backdrop-filter 磨砂，让壁纸透出、消除实底矩形硬边界；watch 补 `ui.bgImage`。
- 初始页仅登录后出现：`ui.heroOnce`（sessionStorage `boke-hero-once`）+ `BlogView.heroActive` 加 `!ui.heroOnce` + 进入时 `setHeroOnce(true)` + `auth.afterLogin` 复位 `false`。

**③ 主题冲突（亮色进入后变暗）**
- 根因：博客模式恒为 session 层，登录作者的亮色只写 sessionStorage，刷新/新标签回落作者层（可能残留暗色）。
- 修复：`ui.persist()` 会话分支中，**已登录作者**把核心偏好（theme/fs/accent/accentCustom/blogCap/showCats/showTags）同步进作者默认层 localStorage；访客仍仅会话层，既有 `ui.spec` 会话隔离测试保持绿（19/19）。

**④ 全项目审计（现状·问题·建议文档）**
- 后端逐模块静态审查（子代理）+ 前端人工逐项审查 + 运行验证（vue-tsc / vite build / vitest 19 passed）。
- 产出 `docs/design/audit-report_v1.0.md`：P0×1（GET /api/settings/ai 明文回显 LLM API Key，仅 require_auth）、P1×10+（account 越权/列表摘录空白/上传整读内存/search top_k 无上限/注册开放/SDK 异常不重试/SSRF 复用/embedder 单例不重建/DB 缺索引外键）、P2×10+；含架构、设置面板、性能、后端建表（DDL）与 Roadmap 建议。本轮已修项已在文档 §2 列明，未修项为建议待确认。

**回归**：前端 vitest **19 passed**；`web` 生产构建（vue-tsc + vite build）通过。遗留：审计报告 §三 中 P0/P1 修复项待用户确认后实施。

## 2026-09-06 —— 回访整改：账号可用性 / LLM Key 后端接入 / DeepSeek 路径澄清

按用户四条反馈（①首次引导不需要 ②账号密码·链接未做 ③DeepSeek 官网不可用 ④设置中心重设计 1.0 大部分未实现）逐项落地并回归。

**① 移除首次引导自动弹出（G7）**
- 删除 `WelcomeGuide.vue` 及其在 `Desktop.vue` 的自动弹出引用；保留 `ui.shortcutHelp`「?」手动速查入口。`ui.firstRun` 字段保留（不再自动 pop）。

**② 账号设置补齐（G1）**
- 前端契约迁移：`api/types.ts` 新增 `AccountLink[]`（id/label/url/show）与 `AccountStyle`（none/ring/accent/gradient），`AccountIn/Out` 改用数组 + `avatar_style`；`stores/account.ts` 新增登录用户名/角色（`authApi.me()`）与 `save()/uploadAvatar()` 带 `avatar_style`。
- `api/auth.ts` 新增 `changePassword`；`SettingsPanel.vue` 账号页重构：登录用户名只读展示 + **修改密码表单**（旧/新/确认，即时生效）、**社交链接增删改编辑器**（名称/地址/展示开关）、**头像边框样式选择器**。同步修正 `BlogLeft.vue` 与 `SettingsPreview.vue` 的链接取数组 + show 过滤。

**③ DeepSeek 官网 路径澄清（G2，已接线、受平台约束）**
- 经查：Electron 壳内 WebContentsView 内嵌**已完整实现且上线**（`AiPanel.vue` watch → `deepseekEmbed.ts` → `preload` `bokeEmbed.mount` → IPC `boke:ds:mount/bounds/unmount/clear`）。普通浏览器因 Cloudflare 无法 iframe → 显示「在浏览器打开」引导卡。即：功能在**桌面应用**可用，网页预览为兜底引导。

**④ 设置中心重设计 1.0 未落地项 —— 本轮补 LLM Key 后端接入（G3）**
- `runtime_settings.py`：`_KEYS` 增 `llm_keys` 持久化（`all()` 排除防泄漏），新增 `llm_config()` 统一解析（运行时启用 Key 优先 → 回落环境变量）。
- `llm_adapter.py` / `langgraph_agent.py` / `embedder.py` 全部改用 `llm_config()`；`has_llm()` 反映运行时 Key。UI 配置的 Key 现在真正被 Agent 与向量化使用。
- `routers/settings.py` 新增 **`GET/PUT /api/settings/ai`**（读需登录、写需作者，`_sanitize_llm_keys` 校验 provider/字段）。
- 前端：`api/settings.ts` 新增 `getLlmKeys/putLlmKeys`；`stores/ui.ts` 新增 `pushApiKeys/pullApiKeys`（增删改即推后端，进入 AI 设置页拉取），`llmActive` 展示当前生效连接；`SettingsPanel.vue` ApiKey 保存文案由「本地」改「后端生效」并显示当前 Key 状态卡。存储 hint 同步改为后端 settings.json。
- 向量库统计（G6）确认已在 `EvalDashboard.vue` 展示（backend/total/compiled/raw_cut），架构无需新写。

**回归**：后端 pytest **69 passed**（新增 `tests/test_llmkeys_settings.py` 2 例）；前端 vitest **22 passed**；`web` 生产构建（vue-tsc + vite build）通过。后端已重启（job-c28e4528）加载新 `/api/settings/ai`、前端 dev（job-6e06c020）代理连通（401 门控验证）。

**遗留**：G4 Harness 调用记录（`ai_call_logs` 表 + `/api/ai/logs`）、G5 切分策略框架（chunkers 注册表 + `/api/settings/retrieve` + Schema 高级编辑、当前仅有摘要/标签/关联基础项）为下一轮。

## 2026-09-06 —— 新手视角功能与展示补充（N 系列全部落地 + N19 数据透明化）

按用户「从刚开始使用这个项目的用户方面考虑，功能和展示上是否还有什么可以补充或完善的。完善后开始实施」完成三轮新手体验补充（N1–N28）与设置中心重设计（v1.4）全部实施与回归。

**本轮（第三轮 N25–N28 + N19 收尾）**
- **N25 首次引导**：`WelcomeGuide.vue` 首次启动弹层（三概念卡：记录/收集/LLMwiki + 开始使用），`ui.firstRun` 持久化、TopBar「?」可重开。
- **N26/N27 二次确认与阅读态删除**：`KbMid.vue` 发布/转私密/发布并编译/删除全部接 `ConfirmDialog`（替代 window.confirm）；阅读态顶栏新增删除按钮。
- **N28 博客搜索空态区分**：`BlogMain.vue` 有搜索词 →「未找到 + 清空搜索」；无搜索词 →「去发布第一篇」CTA。
- **N19 数据位置透明化**：后端 `/api/settings/kb` 返回 `data_root`（只读）；`electron/main.cjs`+`preload.cjs` 新增 `boke:open-data-root`（shell.openPath）；`InfraSettings.vue` 新增「数据存储位置」卡（打开目录/拷贝路径，剪贴板 fallback）。
- **前端测试**：`ui.spec.ts` 新增 firstRun/shortcutHelp/aiMinScore/aiAllowWrite 5 例 → **22 passed**（原 17）。
- **修复**：`KbLeft.vue` `try await` 缺花括号语法错误；`deepseekEmbed.ts` 并行编辑覆盖丢失的 `openDataRoot` 定义重新补齐。

**回归**：后端 pytest **67 passed**；前端 vitest **22 passed**；`web` 生产构建（vue-tsc + vite build）通过。设计文档 `settings-center-redesign_v1.4.md` 已含 N1–N28 全章节。

## 2026-09-06 —— 全项目评审（server + web + electron）

按用户要求对整个项目做了安全 / 架构 / 交互 / 文件结构 / 项目架构 / 测试覆盖六维评审，产出 `docs/process/review-20260906-project-full.md`（登记 INDEX.md）。方法：3 路只读子代理 + 本机 `pytest --cov`。

**实测数据**：后端 `app` 覆盖率 **64%**（47 passed）：知识框架核心高覆盖（protocols/hybrid/metrics/okf_io/rebuild/search_service ≥85%），但 `graph_service`15%、`personal_service`32%、`blog`26%、`showcase`34%、`markdown_util`41% 欠测；前端 `web/src` **无任何单测/组件测试**（auth.store / ui.store.restore / api.client SSE / markdown.ts 为高风险缺口）。

**本轮修复（真实缺陷）**
- `routers/graph.py`：`POST /api/graph/rebuild` 原先**无鉴权**（匿名可触发全量写库重建 → DoS），改为 `require_author`；`GET` 保留 `require_auth`。

**评审主要结论 / 待办**
- **P0 架构单一来源**：`search_service` 与 `retriever/` 并存两套 RRF + BM25 + `KIND_*`，且 `retriever/bm25/vector` 反向依赖 `search_service`（逆依赖）；向量写回未全走 `storage/base` Protocol。建议抽 `retriever/_bm25_score.py` + `knowledge/constants.py` 收敛。
- **P1 补测**：`personal_service` / `graph_service` / 博客·展示写接口 + 前端核心 store/utils。
- **P1 安全收尾**：SSE 错误脱敏（langgraph_agent:164）、CORS 生产白名单、eval 路径不回落绝对路径、commit message 约束、`manifest` UPDATE 列名白名单。
- **P2 前端**：拆分 `SettingsPanel.vue`(1212行)、明确「设置」双入口职责、接入 `/api/eval/*` 与 `/api/settings/kb` 前端看板/设置（M5 后端口子已就绪）。

**已确认非缺陷**：`agent/ask/approve` 501 占位属 HITL 默认关闭设计状态（约束明确），非漏洞；`sqlite_vec` 为 M4 占位需注记。

## 2026-09-06 —— 全量评审（M1–M5）

**结论**：方案落地度高、与设计逐条对齐；全量 `pytest` **47 passed**，无阻断问题。评审产出 `docs/process/review-20260906-kb-framework-m1-m5.md`，登记 INDEX.md。

**审中发现并顺手修复（承接代码缺陷）**
- `evaluator/health.py` 残留死 import 清理 + `get_evaluator` 相对导入层级修正（`...protocols`→`..protocols`）；
- `routers/eval.py` 越层级相对导入（`...config`→`..config`）修正；
- `routers/settings.py` + `git_service`：启用 git 时立即 `ensure_repo()` 物化 `.gitignore`（原只改键不落盘，git_ignore 规则不生效）；
- `routers/main.py`：`eval` 为 Python 内置名，复合 from-import 解析歧义 → 显式独立导入 `eval as eval_router` 规避。

**中风险改进建议（未在本轮实施）**
- `search_service.unified_search` 与框架 `HybridRrfRetriever` 并存两套 RRF+双类召回，行为等价但各写一份——违反「单一来源」硬约束精神，建议迁入 `build_hybrid_retriever()` 收敛；
- `index_manifest` 主键口径建议补注释 + 单测断言，防止操作口径漂移引发全量重索引。

**P2 提示**：`health.get_evaluator` 未用导入；`eval/set.json` 是否入库需按 §15 拍板；`GraphRetriever` O(N) 匹配留优化位。

## 2026-09-06 — 知识库框架化 M5（设置分区 + 健康度/检索指标评估）已实施

**修改触发源**：承接 M3（M4 sqlite-vec 需用户拍板 C 扩展依赖，暂缓），用户指定先做 M5 看板并把后端做完整后评审全部工作。M5 = 索引/版本/Git/评估四个设置分区 + 健康度快照 + 检索指标（Hit@K/MRR/NDCG）+ 评估 API。

**实施（新增 2 模块 + 2 路由 + 1 测试**）
- `knowledge/evaluator/health.py`（M5 起点，本阶段修正）：健康度快照（索引代/向量分块/事实源覆盖覆盖率/FTS/图谱/Git/重建失败日志）+ `get_evaluator()` Evaluator Protocol 门面；**清理一处残留死 import**，并修正门面对 `Evaluator` 的相对导入层级（`...protocols`→`..protocols`）。
- `knowledge/evaluator/metrics.py`（本阶段新增）：零 LLM 指标 Hit@K/MRR/NDCG + 固定评估集 `EvalSet`（JSON 解析、过滤空 query/非法 k、文件缺失优雅降级 evaluated=False）；`resolve_eval_set()`（`eval_set_path` 相对数据根解析）；对 BM25/向量/混合三路各跑一遍聚合平均分返回 `per_retriever` 对比。
- `knowledge/evaluator/__init__.py`：导出 `health/metrics/EvalSet`，并暴露 `get_evaluator()` 门面。
- `routers/eval.py`（M5 新增）：`GET /api/eval/health` / `GET /api/eval/metrics` / `GET /api/eval/eval-set`，`require_auth` 只读；评估集路径仅显示相对数据根避免泄露本机路径；修复 `...config`→`..config` 相对导入层级错误。
- `routers/settings.py`：新增 `GET/PUT /api/settings/kb` 基础设施分区（vector_backend/rebuild_on_startup/rebuild_batch/embed_batch_size + git_enabled/git_auto_commit/git_ignore + eval_set_path/eval_dashboard），写需 `require_author`、校验 `vector_backend` 白名单；**启用 git 时立即 `ensure_repo()` 物化仓库写入 .gitignore**（含用户 git_ignore 规则）。
- `config.py`/`runtime_settings.py`：新增 `git_ignore`/`eval_set_path`/`eval_dashboard` 落位运行时 `_KEYS`；`git_service._ensure_gitignore` 并入运行时 `git_ignore` 追加规则。
- `tests/test_m5_eval.py` 7 用例（健康度结构/无评估集降级/评估集解析过滤/MRR·NDCG·Hit@K 手算值/真实检索端到端三路 0..1/api 三端点/设置分区+git_ignore 物化）。

**关键决策（ADR）**
- 评估集为作者维护的固定 JSON（`eval/set.json`），相关标注用 `doc_id`，相关判定基于 `Hit.doc_id ∪ relevant`，零 LLM、零成本，符合 ADR-6。
- 指标只读聚合、评估集缺失时三种 API 全部优雅降级（`evaluated=False`），看板可空态展示，绝不抛异常。
- 设置分区沿用三层配置（config 默认 → runtime_settings 持久化覆盖 → 前端读写），新增项统一锁进 `_KEYS` 白名单。

**测试**：新增 M5 7 用例；期间修复源自「测试函数在 `_fresh_client` 重建环境前导入 app 模块、持旧 settings/data_root」导致的健康度表缺失误报（导入移入客户端上下文块）。全量回归 **47 passed**（既有 20 + M1 10 + M2 6 + M3 4 + M5 7）。

**产出物**：`server/app/knowledge/evaluator/{__init__,health,metrics}.py`、`server/app/routers/{eval,settings}.py`、`server/tests/test_m5_eval.py`。

**遗留/评审结论**：见 work-log 顶部「2026-09-06 —— 全量评审」条目（M1-M5 逐里程碑验收清单 + 差距与改进建议）。前端健康度/检索看板 UI、search_service 迁入 HybridRRF 仍为待办；M4 sqlite-vec 待用户拍板 C 扩展依赖。

## 2026-09-06 — 知识库框架化 M3（框架抽象 / Protocol）已实施

**修改触发源**：承接 M2，继续"M3 框架抽象"。M3 = 6 Protocol + Chunk/Hit + 现有模块包成默认实现（`protocols`/`storage`/`retriever`），**验收线 = 行为不变**（ADR-5 克制，不做注册表/工厂/插件）。

**实施**
- `knowledge/protocols.py`：`Chunk`+`Hit` 数据类 + 6 个结构性 Protocol（Parser/Chunker/Embedder/VectorStorage/Retriever/Evaluator），单一形状来源；
- `knowledge/storage/base.py`：重导出 VectorStorage 形状 + `get_vector_storage()`（按 `vector_backend` 分发；sqlite_vec 未落地时告警回退 bruteforce，绝不抛异常中断业务）；
- `knowledge/storage/sqlite_bruteforce.py`：把现有 `vector_store.*` 全量余弦包成 `SqliteBruteforceStorage`（add/delete/delete_kind/mark_superseded/search/count，命中等价 Hit）；
- `knowledge/storage/sqlite_vec.py`：`SqliteVecStorage` 占位（M4 落地，构造抛出清晰 NotImplementedError 防误用）；
- `knowledge/retriever/`：`VectorRetriever`（向量）/ `Bm25Retriever`（复用 search_service._bm25_llmwiki 同源评分）/ `GraphRetriever`（概念图扩邻）/ `HybridRrfRetriever`（RRF 融合 + superseded 剔除 + compiled 优先）+ `build_hybrid_retriever()` 装配；
- 相对导入三处层级修正（retriever.graph / storage.base / storage.sqlite_bruteforce 的 `..`→`...`）、VectorRetriever embedder 参数遮蔽模块符号的 bug 修复、embedder 统一为 callable 语义。

**测试**：`tests/test_m3_framework.py` 4 用例（Protocol 形状 / 存储适配器行为等价+superseded+delete / 三路检索与 RRF 融合 / hybrid 剔除 superseded+compiled 优先）；修正 1 处用例误写（Bm25 按单字分词，"不存在词xyz" 的单字「不」命中了 "不相干"，改纯 ASCII 无命中词）。全量回归 **40 passed**（既有 20 + M1 10 + M2 6 + M3 4），行为不变验收通过。

**产出物**：`server/app/knowledge/{protocols.py,storage/,retriever/}`、`server/tests/test_m3_framework.py`。

**遗留/下阶段**：M5 设置+评估（健康度/检索指标看板 + 三路对比，最贴合"数据化了解知识库效果"）；M4 sqlite-vec（需用户拍板是否接受 C 扩展依赖，§16 Q4）；search_service 迁入 HybridRRF + source_file 溯源、前端「提交版本/Git 分区」仍待 M5 前端。

## 2026-09-06 — 知识库框架化 M2（Git 版本化）已实施

**修改触发源**：承接 M1（09-05 完成），继续"M2 Git"。M2 = GitPython 封装 + 数据根 .gitignore + 手动/自动提交 + 前端按钮 API。

**实施前自查（M1 兜底补强）**
- 事实源扫描改**流式哈希**（`file_sha256`，1MB 分块），大文件（50MB pdf/xlsx）不再整读进内存；
- `_rebuild_compiled` 的 `source_path/source_file` 改传事实源 rel，修复首次重建溯源为空；
- 新增 3 边界用例（流式哈希等价 / 畸形 wiki 词条容错 / 启动自动重建不崩），M1 冲到 10 用例。

**M2 实施**
- `knowledge/git_service.py`：`ensure_repo`（幂等 git init）/ `commit`（仅 add 事实源根，派生已 gitignore；无改动不空提交；本地补 user.name/email 防提交失败）/ `auto_commit`（`git_auto_commit` 门控）/ `status` / `log`；**GitPython>=3.1.53，无 shell 拼接**；未启用或依赖缺失时全程安全空操作不抛异常；
- `config.py` 新增 `git_enabled`(默认关)/`git_auto_commit`(默认关)，新增 `factsource_roots()` 定义入库根；`runtime_settings._KEYS` 已含两键；
- 数据根 `.gitignore` 幂等生成：排除 `boke.db`/`*-wal`/`settings.json`/`images/`/`avatars/`/`__pycache__` 等派生与凭据；
- `routers/llmwiki.py`：导入/目录导入/编译/批量编译/删除成功处接入 `auto_commit`（导出/删除/词条操作标签）；
- `routers/git.py`：`GET /status` / `GET /log` / `POST /commit`（`require_author` 写鉴权），注册进 main.py；
- `requirements.txt` 新增 `gitpython>=3.1.53+`（实际装 3.1.61）。

**测试**：新增 `tests/test_m2_git.py` 6 用例（未启用安全降级/api 报告 / init+提交+忽略派生+无空提交 / 仅入库事实源 / 导入自动提交 / reader 写 403），并修正两处用例误写（"禁用"用例勿启用、首注册即作者故用第二用户测 reader）。全量回归 **36 passed**（既有 20 + M1 10 + M2 6）。

**产出物**：`server/app/knowledge/git_service.py`、`server/app/routers/git.py`、`server/tests/test_m2_git.py`、`requirements.txt`。

**遗留/下阶段**：前端「提交版本」按钮与 Git 设置分区（M5）；M3 六个 Protocol 抽象；M4 sqlite-vec；M5 设置分区 + 健康度/检索指标评估。`raw/` 是否纳入 Git（§15 问题 1）与 ADR-3 真机样本核对未做——默认整库一仓含 raw。

## 2026-09-05 — 知识库框架化 M1（事实源 + 一致性）已实施

**修改触发源**：承接上文设计定稿，用户选定"先做 M1 地基"。M1 = OKF 目录契约 + manifest + 增量/全量重建 + 状态文件推导 + db 迁移。

**实施摘要（新增 4 模块 + 1 迁移）**
- `db/database.py`：新增 `index_manifest`（path→sha256 影子表）/ `index_meta`（索引代状态机）/ `rebuild_logs`（逐文件结果日志）三表，幂等迁移；WAL 沿用；
- `config.py` / `runtime_settings.py`：新增 `vector_backend`（默认 bruteforce，sqlite_vec 留 M4）/ `rebuild_on_startup` / `rebuild_batch` / `embed_batch_size`，并纳入运行时 `_KEYS`（M2 Git 键位占位）；
- `knowledge/okf_io.py`：llmwiki raw+wiki 事实源扫描、rel 路径安全（resolve 落地库内校验 + 跳隐藏/symlink/扩展名白名单）、sha256、`index.md` 渐进披露清单 + `log.md` 变更历史生成；
- `knowledge/manifest.py`：manifest 事务读写 + index_meta 开启/更新/快照（每文件独立事务即断点续建的 checkpoint）；
- `knowledge/rebuild.py`：增量（hash 比对）/全量（清空 llmwiki 派生索引后从事实源重建）/ 分页 + checkpoint / 后台低优先级线程 / 状态机；**wiki 编译词条从文件内容确定性重建，不调 LLM，文件即事实源**；raw 复用 `ingest_item`（body_hash 增量跳过），已 compiled 的 doc 中 raw_cut 让位；
- `main.py` lifespan：`rebuild_on_startup` 时启动后台增量重建，失败不阻塞服务。

**一致性设计落地要点**
- manifest 即断点：成功后写 hash，中断下次按 hash 跳过，天然可续建；增量是优化、全量是兜底；
- 全量重建用于索引损坏修复时，先清空 chunks(compiled/raw_cut)/fts5_wiki_raw/llmwiki_docs，再逐文件从事实源重建——**不依赖原派生索引**；
- 每文件独立事务（WAL）防半一致；纯文本 frontmatter 解析（无 YAML 执行），把 OKF 当不可信输入。

**测试**：新增 `tests/test_m1_factsource.py` 7 用例（迁移建表/扫描与路径安全/增量索引与增删/全量兜底免 LLM 重建/状态机持久化/frontmatter 安全解析）；全量回归 **27 passed**（含既有 20，行为不变验收通过）。

**产出物**：`server/app/knowledge/{okf_io,manifest,rebuild}.py`、`server/tests/test_m1_factsource.py`、`docs/design/2-architecture/kb-framework-okf-git_v0.1.md`（已批）。

**遗留/下阶段**：M2 Git（git_service + 前端按钮，`git_auto_commit` 开关）；M3 六个 Protocol 抽象与 `storage/retriever/` 目录；M4 sqlite-vec；M5 设置分区 + 健康度/检索指标评估。`resource` 溯源字段与 ADR-3 状态文件推导的真机样本核对未做。

## 2026-09-05 — 知识库框架化 + OKF/Git + 可观测：需求调研与设计定稿（v0.2）

**修改触发源**：用户要求"给知识库加入 okf 和 git + 调研知识库实现技术 + 改造成可替换的知识库框架 + 数据化了解效果"，并强调"一起设计探讨、重审是否最优、补齐设置/文件结构/系统架构/交互与数据流/安全/性能"。

**调研结论**
- OKF = Google Cloud 2026 发布的 **Open Knowledge Format**（markdown + YAML frontmatter 目录即知识库，文件路径即概念 ID，`type` 为唯一必需字段，`git clone` 即传输）；本项目 `wiki/*.md` 已近 OKF，且 `config.py` 早已把 `kb/`/`about` 当单一事实源、`boke.db` 当轻索引，方向高度契合。
- 通用 RAG 分层（接入/解析/切分/索引/存储/检索/生成/评估），个人项目真正该抽的仅 6 个接口（Parser/Chunker/Embedder/VectorStorage/Retriever/Evaluator）+ 统一 Chunk，过度分层有抽象泄漏/配置爆炸风险。

**批判性重审（推翻原方案两处）**
- 向量存储 **LanceDB → sqlite-vec**：可重建/事务一致/单文件三项在"索引可全量重建"约束下胜出，复用现有 boke.db；LanceDB 降级为可选第二实现。
- 一致性 **纯全量 → manifest hash 增量 + 全量兜底**：不依赖 watchdog，写文件→记 hash→局部增量、启动比对、不一致全量兜底 + index_version 快照防脏读。
- 安全：OKF/frontmatter 当不可信输入（safe_load 禁 JS frontmatter、路径 resolve 校验在库内、跳 symlink）、GitPython≥3.1.53 防注入。

**产出物（设计定稿）**
- 探讨稿 v0.2 重审版 `docs/design/2-architecture/kb-framework-okf-git_v0.1.md`（§2 重审、§8 设置增添、§9-12 交互/数据流/安全/性能、§13 里程碑 M1-M5、§16 待拍板项）。
- 本次会话只做调研与设计，未改业务代码。

**遗留**：里程碑 M1-M5 尚未开工（实施范围待确认）。

## 2026-09-04 — 精选模型全量实施（B1-B5）+ LLMwiki schema 调研落地

**修改触发源**：用户确认 v0.3 定稿后要求"全部一起做，做好后检查完备性，调研 llmwiki 的 schema 编写填入"。

**实施摘要**
- 后端：两阶段摄入（零 token 转 md 直切 + 用户确认 LLM 编译）、表格结构化直切（xlsx/csv/md）、compiled/raw_cut 双 kind、编译成功 superseded 原直切、fts5_wiki_raw 原文全文兜底、ingest track 覆盖（auto/compile/raw_cut）、compile/compile-docs 端点（require_author 鉴权）、删除同步清 FTS；
- 检索：compiled 优先 + raw_cut 兜底 + RRF 融合 + FTS 原文兜底，同源去重；
- 前端：LLMwiki 左栏 kind 徽标 + 确认/批量编译按钮 + 导入类型选择；首页精选数据源统一为 showcase 清单 + 点击定位；
- **schema 调研落地**（本轮补充）：调研 Karpathy LLM Wiki 系生态（llm-wiki-compiler/bootstrap/Karpathy-LLM-Wiki-Stack）→ 生态共识 frontmatter 必含 title/type/sources/related/created/updated/confidence + summary；落地为 `summary` 入 frontmatter、标量单行化+引号包裹（_yaml_scalar）、数组过滤（_yaml_list）、文件名剔除非法字符（_safe_filename——测试抓出标题含引号/换行致写盘崩溃的真实缺陷并修复）；related wikilink 与 type 前缀命名列为 P2；
- 测试：`test_dual_track.py` 11 用例，全量 **20 passed**。

**产出物**
- 探讨稿 §4.1 词条 Schema 新增（`docs/design/2-architecture/knowledge-dual-track-pipeline_v0.1.md`）；
- 阶段任务卡完成报告（`docs/process/stage-20260904-curated-ingest-task.md`）。

**遗留**：前端编译按钮需真机联调；P1（TraceId/向量索引一致性/并发限制）与 P2（related wikilink/超大表列级摘要）未实施。

## 2026-09-04 — 精选模型定稿 v0.3（两阶段编译 + 用户确认触发 + 表格常见格式）

**修改触发源**：用户对 v0.2 的三个待定稿点做最终决策。

**定稿决策**
- 编译两阶段：先零 token 转 Markdown（docx/pdf→md 或原文即 md），再 LLM 编译；
- 编译由用户确认触发：摄入只转 md 入库（status=pending_compile，立即可用），确认后编译并 superseded 原直切块，避免摄入即烧 token（数据量不大）；
- 表格首批支持 xlsx/csv/md 表格。

**产出物**：探讨稿 v0.2 → v0.3 定稿；现状文档 §9.1 定稿要点更新；INDEX 状态更新。

## 2026-09-04 — 知识摄入精选模型探讨（v0.2）+ 表格处理调研

**修改触发源**：用户对 v0.1 双轨方案提出"人工精选入库"方向，并追加"表格类内容处理方案调研"。

**探讨结论（用户确认）**
- 模型：人工隔离（用户选择）→ 类型自动判定（可覆盖）→ 文字类转 md 编译 / 表格等直切 → 向量库只存「编译产物 + 直切块」两类；
- 原文：不进向量库，保留文件 + FTS 全文兜底；编译失败自动降级直切；检索命中仅附「打开原文」链接。
- 表格专项：调研 TableRAG / STC / 表头绑定行级切分 / 结构化表格对象 / Text-to-SQL 后，推荐**结构化表格块**（保留表头、分批重复表头、长单元格截断存 metadata），超大表可选列级摘要块。

**产出物**
- 探讨稿 v0.1 → v0.2（`docs/design/2-architecture/knowledge-dual-track-pipeline_v0.1.md`）：精选模型总览、compiled/raw_cut 数据模型、编译/直切双轨、表格方案对比、检索流程、迁移路径；
- 现状文档 §9.1 同步为精选模型 + 表格专项结论。

**实施前待定稿**：编译产物形态（LLM 结构化整理 vs 忠实摘录）、编译触发方式（同步 vs 异步）、表格抽取器细节（xlsx/csv/md 支持范围）。

## 2026-09-04 — 现状文档 v1.1 + 双轨流水线探讨稿（本轮探讨）

**修改触发源**：用户 5 点反馈（知识摄入流水线重思考、安全考量、RAG 检索质量、博客首页项目跳转、更新现状文档）。

**改动摘要**
- **现状文档 v1.0 → v1.1**（`docs/boke-current-state-and-engineering-audit_v1.0.html`）：新增 §5.1 文件结构总览；S6 审计表反映 P0 已落地（鉴权/上传/限流）；S7 P0 建议标已修复；S8 路线图更新；新增 §9 本轮探讨方案（双轨流水线 / 安全矩阵 / RAG 路线图 / 首页跳转）。
- **双轨探讨稿**（`docs/design/2-architecture/knowledge-dual-track-pipeline_v0.1.md`，待确认）：raw/wiki 两层切分向量化、wiki 优先 raw 兜底、source_chunk_ids 去重溯源、迁移路径与开放问题。

**探讨结论（用户已确认方向）**
- RAG 优化：RRF 融合 + 真实 embedding 优先；
- API key：Electron safeStorage 加密落盘，纯浏览器 sessionStorage 回退；
- 首页跳转：跳展示页并定位该项目；双轨方案本身待详细设计审阅后定。

**关键发现（调研）**
- LLMwiki 摄入为单轨：wiki 词条只落文件、不切分不向量化、无来源链接 → 检索命不中编译内容；
- 博客首页精选项目用本地硬编码 SHOW_ITEMS、点击不跳转（仅 toast），与"数据必须真实"约束冲突；
- 未配 key 时 HashEmbedder 无语义（检索不准根因）；个人层无向量召回；BM25+向量为简单拼接非 RRF。

## 2026-09-04 — 安全 P0 修复（写接口鉴权 + 上传校验 + 登录限流）

**修改触发源**：现状梳理与工程化审计（`../boke-current-state-and-engineering-audit_v1.0.html`）P0 批落地。详细见 `docs/process/change-20260904-security-p0-fixes.md`。

**改动摘要**
- **写接口鉴权**：`about.py` PUT 加 `Depends(require_author)`；`showcase.py` 全部写接口加 `require_author`（增删项目/上传 HTML/上传下载包/删除文件）。展示读接口保持公开。
- **上传校验增强**：`upload.py` 魔数内容嗅探 + 扩展名双重校验（PNG/JPEG/WebP/GIF/SVG），类型不符 415；SVG 落地前剥离 `<script>`/`on*` 事件/`javascript:` URI 防存储型 XSS；分块流式读取按 8MB 截断；并收紧为 `require_author`。
- **登录限流**：`auth.py` 新增内存滑动窗口 `check_login_throttle`（单 IP 60s 内 ≤10 次），登录/注册接口入口启用，超限 429，防爆破/枚举。

**关键决策（ADR）**：写用 `require_author` 契合"首注册作者可写、读者只读"模型；魔数以"拒绝不可识别"为原则；无新增第三方依赖（SVG 走聚焦正则，联网部署再升级完整 HTML 解析器）。

**自检报告**：`pytest tests` 全量 **9 passed**（原 4 + 新增 P0 回归 5），`py_compile` 通过。

## 2026-09-03 — 建设性落地 + 账号门禁 + 设置中心增强

**修改触发源**：用户 3 点需求（落地建设性意见；账号注册登录、未登录仅可读博客、登录后才进知识库；设置项梳理 + 右侧预览按配置动态展示检索流程）。详见 `docs/process/change-20260903-auth-gate-and-min-score.md`。

**改动摘要**
- **Req1 建设性落地**：LLM 系统提示词 `_SYSTEM` 下沉 `config.llm_system_prompt`（env 可覆盖）；`client.ts` 写请求默认 20s 超时 + 统一 Bearer 注入；`test_resilience.py` 覆盖重试/熔断，`pytest 4 passed`。
- **Req2 账号门禁**：后端 `auth.py`+`routers/auth.py`（users/sessions 表、PBKDF2 哈希、Bearer 会话、首注册即 author）；前端 `api/auth.ts`、`stores/auth.ts`、`AuthGate.vue`、`goMode` 门禁、token 注入。（博客匿名可读，知识库需登录；仅作者可写）
- **Req3 设置增强 + 右侧动态预览**：新增「相似度阈值 min_score」（config/runtime/settings/检索过滤贯穿，默认 0 不过滤，仅在爬向量召回段施阈）；检索与生成、知识编译右侧流水线竖排已按配置实时联动。

**关键决策（ADR）**：min_score 默认 0 保持检索行为不变；阈值只施加于余弦/向量召回，不动个人层 BM25；首注册即作者避免授权链路。

**自检报告**：后端 pytest 4 通过、HTTP 实测 GET/PUT min_score 贯通；前端 `vue-tsc --noEmit` 通过；live 后端已 `--reload` 重启生效。

## 2026-09-03 — 项目梳理 + 健壮性/安全 + 设置页精简（建设性完善）

**修改触发源**：用户 3 点需求（梳理全貌与交互逻辑；提高安全与工程健壮性（重试/熔断）；建设性完善 + 找未实现/硬编码 + 精简设置页文字）。

**改动摘要**
- **梳理文档**：`docs/design/2-architecture/current-architecture_v1.0.md` —— 项目形态、模块分层、五大功能域交互逻辑（双模式 UI / 三知识源→检索→Agent / AI 对话 / 设置中心 / Showcase 账号）、数据流、安全现状、**未实现与硬编码审计表**、建设性建议。
- **健壮性（重试/熔断/超时）**：新增 `server/app/resilience.py`（`with_retry` 指数退避+抖动、`CircuitBreaker` closed→open→half-open→closed，线程安全），接入 `llm_adapter`（非流式重试 3 次；流式/非流式均受 `llm_chat` 熔断守卫；客户端 `timeout=60,max_retries=1`）与 `embedder`（`embedding` 熔断 + 重试 3 次；`timeout=30`）。仅对连接类异常重试，401 等业务错误不掩盖。
- **安全增强**：`config.py` 新增 `BOKE_ALLOW_ORIGINS` 白名单（默认仍 `["*"]` 不破坏现状，联网部署可收紧）。
- **设置页精简**：`SettingsPanel.vue` 压缩 5 处 `sp-desc` + 6 处冗长 `set-hint` 为短语。

**关键决策（ADR）**
- 熔断只针对不可控外部网络依赖（LLM/Embedding），本地文件/DB 路径不加，避免误伤。
- CORS 白名单改为可选 env 覆盖而非默认收紧，保证不动当前可用配置、同时提供联网加固出口。

**自检报告**
- 后端 `.venv` 全量 `import app.main` 通过；`CircuitBreaker` 三态行为单测通过（imports OK / 3 次尝试调用 2 次 / half-open 试探 1 次 → 复位）。
- 前端 `vue-tsc --noEmit` 通过；`vite build` 通过。
- 未实现项与硬编码全表见梳理文档 §6（Harness 联通插件、HITL 审批、`schema.links` 消费、`_SYSTEM` 提示词下沉等）。

## 2026-09-02 — AI 内嵌 + 全链路接线（批 A/B/C 全部落地）

**修改触发源**：用户 5 点本轮需求，规划见 `docs/design/ai-embed-ai-settings-plan_v2.0.md`，已按 A/B/C 三批实施。

**改动摘要**
- **批 A — AI 设置三块重构 + 全链路接线**：`settings.ts` 的 AgentSettings 扩展 `temperature / chunk_size / chunk_overlap / embedding_model / compile_schema(alias=schema)`；`runtime_settings.py`、`config.py` 增加对应配置项并做别名映射；`langgraph_agent.py` 注入 temperature，`llmwiki_service.py` 用运行时 chunk 参数，`embedder.py` 用运行时 embedding_model；`SettingsNav.vue` 将「API 配置」改为「AI 设置」，`SettingsPanel.vue` 内竖切 BokeAgent / 官网 / Harness 三家，检索与生成页顶部加**全流程流水线示意图**（切分→向量化→query预处理→检索→增强/兜底→后处理，绿/灰接线态），知识编译补 Schema；`SettingsPreview.vue` 镜像同步。
- **批 B — AiPanel 头部重构**：去除顶部整栏，仅保留左上角功能按钮；按钮弹出「切换服务」直选三服务（Boke Agent / DeepSeek Harness / DeepSeek 官网），当前在用标绿点；新建/历史随菜单。
- **批 C — Electron 壳内嵌 DeepSeek 官网（扫码登录）**：新增 `package.json`（根）+ `electron/main.cjs`（WebContentsView 承载 `chat.deepseek.com`，独立 `persist:deepseek` 分区持久化登录态实现扫码一次长期可用，IPC `boke:ds:mount/unmount/bounds/clear`）+ `electron/preload.cjs`（暴露 `window.bokeEmbed`）；前端新增 `utils/deepseekEmbed.ts` 桥，`AiPanel.vue` 官网服务在壳内渲染宿主容器并 rAF 实时贴合 bounds，普通浏览器回退为「浏览器打开」卡片。

**关键决策（ADR）**
- 用 Electron `WebContentsView`（独立渲染进程）而非 iframe，绕过 Cloudflare 反嵌入限制，是真正能将官网内嵌并扫码登录的实现路径。
- 登录态存 `persist:deepseek` 分区，与主应用隔离；`boke:ds:clear` 可一键重置重新扫码。
- 浏览器环境（无 `window.bokeEmbed`）下全链路空转，保留原浏览器打开回退，兼容纯 Web 调试。

**自检报告**
- `vue-tsc --noEmit` 通过；`vite build` 通过（222+ modules）。后端批 A 已在运行服务中生效（llm=demo）。
- 运行方式：`web` 下先起 `vite dev` + 后端 `8765`；根目录 `npm i electron` 后 `npm run electron:dev` 以壳加载 DeepSeek 内嵌。

## 2026-09-02 — 记录右栏交互 + AI 输入框 + 服务切换 + 设置侧边栏重构

**修改触发源**：用户 5 点反馈（右栏 Tab 排序 / DeepSeek 官网 iframe 失败 / AI 输入框 / 服务切换入口 / 设置侧边栏内容）。

**改动摘要**
- 右栏 Tab 排序：目录 / AI 对话 / 推荐（`KbRight.vue`）。
- DeepSeek 官网：弃用 iframe 内嵌（Cloudflare 反嵌入「Max challenge attempts exceeded」），改为在右栏面板内按钮引导至浏览器打开。
- AI 输入框：加号（附件/更多）并入输入框左侧功能键栏；发送按钮改 flow 布局不再压边界；`autoResize` 随内容自动增高，正文最高 5 行（超过滚动），第 6 行为功能键栏（textarea `max-height:100px`）。
- 服务切换：去掉顶部整行切换条，改为更小的服务名展示 + 左上角「功能按键」，点击弹出 切换服务 / 新建对话 / 历史对话；切换服务与历史对话在右侧边界滑出面板（`<transition name="slide">`），新建对话无面板；会话历史存 `sessionStorage`（刷新不丢、会话级），切换/新建/恢复实现当前会话自动归档。
- 设置侧边栏重构为 6 项：个性化（含知识库布局）/ 账号 / API 配置 / 检索与生成 / 知识编译 / 博客配置；「智能体与检索」拆为「检索与生成」+「知识编译」，知识库布局并入「个性化」，与 `cankao.md` 8 类配置映射对齐（详见变更文档）；`SettingsPreview.vue` 同步镜像新分区。

**关键决策（ADR）**
- 历史对话用 `sessionStorage`（本机运行、会话级回看）而非写库，避免引入持久化层。
- 官网类服务统一「引导式打开」，规避第三方反嵌入限制，提升稳定性。

**自检报告**
- `vue-tsc --noEmit` 通过；`vite build` 通过（230 modules，3.54s）。
- 后端 `/api/health` 200（llm=false demo）。变更记录：`docs/process/change-20260902-record-ai-panel-and-settings-nav.md`。

## 2026-09-02 — 知识库改进 V1.2 全部落地 + 全量构建回归验收

**阶段目标**：按 `cankao-integration-layout_v1.2.md` 确认路线完成 P2 剩余项与 V1.2 新增综合，并做全量构建验证 + 回归验收。

**落地清单（均复用现有架构，不新增入口层级）**
- P2-① 右栏「推荐」Tab（知识推荐面板）：基于当前文档标题/分类/标签检索相关收集与 Wiki 词条，点击插入引用链接。
- P2-② 收集批量上传 + 摄入状态流转（合并做）：多文件/拖拽上传，`collectIngesting` 摄入中状态流转，完成后结果摘要。
- P2-③ LLMwiki「知识地图」：`graph_service` + `/api/graph` + 自研内联 SVG（无 D3/ECharts 依赖），节点≥3 且边≥2 才渲染入口。
- V1.2-③ 发布联动编译：记录发布时可选择「同时编译进 LLMwiki」，复用 `wiki_ops.ingest_into_wiki` 单一写回来源。
- V1.2-④ URL 收藏：贴 URL 抓取标题/描述，存 `.weblink web` 类型收集项（不全文抓取，离线兜底主机名）。
- V1.2-⑤ 词条详情「更新记录」：`wiki_detail` 新增 `compiled_at` 时间戳。

**关键决策（ADR）**
- 知识地图不引入 D3/ECharts 等重型图表库，内联 SVG + 自研力导向布局，满足低 CPU/内存占用诉求。
- 发布联动编译复用 `wiki_ops.ingest_into_wiki` 作为单一写回来源，避免与 Agent 工具 / routers 各自复制逻辑。

**自检报告**
- `vue-tsc --noEmit` 通过；`vite build` 通过（222 modules，5.2s）。
- 后端模块导入 `app.main`/`collect`/`llmwiki`/`graph` + services 正常；`app.ai.*` langgraph 可用。
- 服务冒烟（dev 代理）：`/api/health` 200、`/api/graph` 200（11 节点/13 边）、`/api/kb/collect` 200。
- URL 收藏 `POST /api/kb/collect/web` 成功：`https://vuejs.org/guide/introduction.html` → `web-Introduction-Vue-js.weblink`（format=web）。
- frontend `localhost:5173` 200。
- 后端 Uvicorn `boke_started`, host 127.0.0.1, port 8765, data_root `C:\Users\adminT\BokeData`, llm=demo。

**阶段完成摘要**：V1.2 全部功能已落地并通过构建与回归验收，服务已启动（frontend :5173 / backend :8765），待用户最终验收。

## 2026-08-28 — MVP 完善：账号 / 个性化 / 收集去硬编码 / 布局

**阶段目标**：按 `req-alignment-2026-08-28-kb-blog.md` 定稿需求补齐 MVP 能力，并修复工具环境阻塞。

**关键决策（ADR）**
- 账号信息以知识库根目录 `account.md`（Markdown frontmatter）为单一事实来源，前端通过 `/api/account` 读写；头像存 `devdata/avatars/`，经 `/api/static` 静态服务访问。
- 收集功能由后端扫描 `collect` 目录返回真实文件清单（`/api/kb/collect`），前端不再硬编码；CLI `seed` 生成 4 个演示文件（md/pdf/txt）。
- 个性化（强调色/圆角/密度/背景强弱/背景动效/留白）由 `ui` store 管理并持久化 localStorage，经 Desktop 的 CSS 变量实时下发；背景强度通过 `--bg-str` 乘入渐变透明度，动效开关通过 `data-bg-effect` 关闭光斑动画。
- 布局宽度：博客三栏舞台上限 2000px、两侧卡片默认 300px；知识库留白默认 100px 可 ±90（10~190）调节、左栏默认 335px。列宽经 CSS 变量 `--bl/--br/--b-l/--b-r` 同步，舞台宽度 `--sw` 实时跟随拖拽。

**产出物**
- 后端：`server/app/knowledge/account_service.py`、`collect_service.py`，路由 `routers/account.py`、`routers/collect.py`，`config.py`/`main.py`/`schemas.py`/`cli/main.py` 扩展。
- 前端：`stores/ui.ts`（个性化+布局）、`stores/account.ts`、`stores/kb.ts`（收集改 API）、`api/account.ts`、`api/collect.ts`、`api/client.ts`（upload）、`SettingsDrawer.vue`（个性化+账号）、`BlogLeft.vue`（卡片+方形圆滑头像+条件显隐）、`TopBar.vue`（账号头像）、`Desktop.vue`（CSS 变量下发）、`app.css`（布局/背景变量）。

**自检报告**
- `vue-tsc --noEmit` 通过；`vite build` 通过（174 modules，3.18s）。
- 接口冒烟（经 dev 代理 localhost:5173）：账号查询 ✓、收集列表 4 项 ✓、头像上传返回 `/api/static/avatar-*.png` ✓、静态访问 HTTP 200 ✓。

**阶段完成摘要**：本轮 6 项任务全部完成，环境已恢复（Toolhost 阻塞解除）。待用户预览确认后可继续后续迭代。

## 2026-08-29 — 设置视图重构 + 布局/头像修正

**修改触发源**：用户预览反馈 3 条（头像太小、两侧空白溢出窗口、设置需改为「左栏分类+中间配置」）。

**改动摘要**
- 头像：博客左栏头像改为近乎占满容器（width 100% + aspect-ratio 1:1），方形圆滑不变，首字母占位字号加大。
- 布局溢出修复：原 `--x` 在 `:root` 求值，导致知识库舞台宽度按未覆盖的 `--side-w:0px` 计算（1600+583+24=2207px 溢出窗口）。将 `--x` 移到 `.desktop` 元素求值，使 `--side-pad/--side-w` 各模式覆盖生效；知识库留白 100px 时舞台约 1720px，正常收于窗口内。
- 设置重构：废弃右侧抽屉 `SettingsDrawer.vue`，新增全屏设置视图 `SettingsView.vue`（data-mode=settings）：左侧分类导航（个性化/账号/API 配置/博客配置），中间配置面板。顶栏设置模式下显示「完成设置」入口；博客/知识库顶栏齿轮与头像均打开设置。
- 新增配置项：博客三栏总宽上限（1200~2400，默认 2000）、博客左右栏宽度（200~420，联动拖拽）、显示分类/标签开关（博客侧边卡片 v-if 联动）；API 配置面板（服务商/Base URL/API Key/模型，localStorage 本地保存，演示模式提示）。
- 自检：vue-tsc 通过；vite build 通过；vite dev 热更新生效。

## 2026-08-29 — M1~M3 实施（设置两层/组件系统/展示与关于/收集-LLMwiki）

**依据**：`pages-design-v1.3` 定稿文档，按 M1→M3 分期实施；展示页按用户要求做简单版（介绍本项目）；M4（LangChain AI）待用户决定。

**M1（两层设置 + Vditor）**
- `ui store` 重构为两层模型：作者默认（localStorage `boke-ui`）+ 访客会话（sessionStorage `boke-ui-session`，退出即删），读取优先级 会话>作者；博客下拉面板写会话层，知识库设置写作者层。
- 新增 `BlogPanel.vue`（博客个性化下拉面板：主题/强调色/字号/三栏宽/组件开关/重置）；知识库设置新增「知识库布局」分类（留白 10~190、左右栏 200~420，默认对称 300）。
- Vditor 所见即所得：`EditorVditor.vue`（WYSIWYG 默认 + 即时渲染/分屏切换 + 图片上传），打开文档直接编辑（kb.openDoc 默认 editing），Ctrl+S 保存；后端新增 `POST /api/upload/image`（落 `images/`，`/api/images` 静态）。
- 博客首页默认双栏（layout 默认 cols-2）。

**M2（组件系统 + 详情目录 + API Key）**
- 侧栏组件系统：`widgets/registry.ts`（系统组件清单 + 默认清单）、`WidgetBox.vue`（统一渲染，分类/标签/形态/统计/最新发表/活跃度/音乐占位）、博客左右栏组件驱动；设置中心「博客配置 → 侧栏组件管理」（启用/换栏/排序/预览遮罩）。
- 文章详情页三栏：`TocPanel.vue` 目录侧栏 + 标题锚点（markdown.ts heading id）。
- API Key 列表：`apiKeys` 数组模型，设置中心增删改启停（作者层 localStorage）。

**M3（展示/关于/收集-LLMwiki）**
- 关于页：`about.md` 事实来源 + `GET /api/about` + `AboutView.vue`。
- 展示页简单版：`/showcase` + `ShowcaseView.vue`（左栏项目卡片 + 右栏展示区，介绍本项目 boke，预留 /api/projects 扩展）。
- 顶栏导航改 首页/展示/关于（路由跳转，去友链）。
- 收集：`POST /api/kb/collect/upload` + `import`（转存为记录）+ `to-wiki`（摄入 LLMwiki），KbMid 收集视图支持上传/选中详情/转存/摄入。
- 修复既有 bug：`embedder.embed_batch` 模块级函数缺失导致 LLMwiki 摄入 500。

**自检**：vue-tsc 通过；vite build 通过（Vditor 独立懒加载 chunk，主包 81KB）；全链路接口冒烟通过（about/collect/upload/import/to-wiki/blog meta/posts/detail toc=3/account/llmwiki）。

## 2026-08-29 — 展示/关于三栏化 + 博客配置组件卡交互

**修改触发源**：用户需求对齐（已确认）——

1. 展示/关于基于现有三栏布局骨架组合：展示页左列=选择栏，中列+右列合为一整个区域；关于页左右列=真实博客侧栏，中列=关于内容。
2. 博客配置：保存/取消移到组件卡片顶部栏（逐组件独立保存）；右侧预览区背景加区分度、上下间距拉大；伴随设置可收缩。

**改动摘要**（详见 `change-20260829-settings-preview-navfix.md` 第八节）
- `views/ShowcaseView.vue`：舞台改两列 `var(--b-l) 1fr`；merged 区内 hero 通栏，下方正文居左、项目信息卡靠右（`.sc-split`）。
- `views/AboutView.vue`：重写为三栏，左右 `<BlogLeft/>`/`<BlogRight/>`，中列 about 卡。
- `widgets/WidgetConfig.vue`：移除底部大按钮，暴露 `save/revert/dirty`。
- `components/Ui/SettingsPanel.vue`：组卡顶部栏加紧凑「保存/取消」（未改动 disabled）+ 分隔线；伴随设置可收缩（`wd-set` open 态，折叠隐藏，未存显示「待保存」胶囊）。
- `components/Ui/SettingsPreview.vue`：`.pv-sidecard` 斜纹底+虚线框，gap/内边距/顶部间距拉大，`.pv-rcard` 卡片化。

**关键决策（ADR）**：逐组件独立保存（非全局批改）；伴随设置默认展开、可收缩；预览区用斜纹淡底+虚线框制造区分度。

**自检**：vue-tsc 通过；vite build 通过（205 模块）。不改接口/数据模型/主题变量，无新增 localStorage schema。

## 2026-08-29 — 伴随设置默认收起 + 图层主题统一 + 编辑器修复 + 预览区重构

**修改触发源**：用户 5 点反馈——

1. 伴随设置默认关闭。
2. 中间区域每个组件显示完整组件形态，背景与组件颜色需有区别。
3. 博客配置右侧展示区域不需要容器和下方文字提醒，调整顺序改为按钮。
4. 记录中间编写区域有 bug，且会与设置页面重叠。
5. 分清图层（1 背景 / 2 内容面 / 3 顶栏与重点容器），个性化中可调图层2透明度，解决部分元素不随主题变化的突兀问题。

**改动摘要**
- 图层架构（需求 5，续上轮）：`ui store` 新增 `l2Opacity`（默认 96）独立驱动图层2；`App.vue` 拆出 `--l2-a/--l3-a`；个性化面板新增「图层·内容面通透度（图层2）」「图层·顶栏通透度（图层3）」两档滑杆。
- 主题统一：全站 40+ 处硬编码 `background:#fff / #f5f5fb` 替换为 `var(--paper)` 或 `color-mix(in srgb,var(--paper) …)`（`app.css`、`ShowcaseView`、`KbMid`、`SettingsPanel`、`SettingsPreview`、`WidgetConfig`），确保暗色模式下卡片/输入框/工具栏/阅读区不再刺眼白块；开关滑块、背景粒子等刻意保留纯白。
- 伴随设置默认收起（需求 1）：`isSetOpen` 改为 `openSet[w.id] === true`，未点击时折叠，顶部「保存/取消」仍可用。
- 中间组件舞台（需求 2）：`wd-body` 背景改为品牌斜纹+深色渐变舞台底（明暗主题均与卡片产生反差）；`wd-boxcard` 宽度跟随真实博客侧栏（`ui.cols.b_l/b_r`）。
- 博客配置右侧预览（需求 3）：`SettingsPreview` 侧边栏子项去掉 `.pv-sidecard` 容器框与底部说明文字，拖拽排序改为每卡右侧「上移/下移」按钮（复用 `ui.reorderColumn`）。
- 编辑器与重叠修复（需求 4）：`EditorVditor` 修复两处致命问题——(a) mode 子工具栏传了字符串数组，Vditor 构造时抛 `TypeError: Cannot create property 'level' on string` 导致编辑器整体不渲染，改为 `{name,tip}` 对象数组；(b) `lang:'zh_CN'` 默认从 unpkg CDN 拉取 i18n（无网/内网 404 空白），改为本地 `import 'vditor/dist/js/i18n/zh_CN.js'` + `options.i18n` 跳过网络请求。重叠防护：`KbMid` 编辑器 `v-if` 显式限定 `g==='mine'`，`.kb-view` 加 `position:relative` 与激活层 `z-index:1`，编辑态切换设置时编辑器整体卸载，杜绝 Vditor fixed 层残留。

**关键决策（ADR）**：图层2通透度独立于顶栏（玻璃）单独调节；编辑器语言包本地化（不再依赖 CDN）；编辑器渲染以分组为硬前置条件。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过（EditorVditor 独立 chunk 306KB，含本地 i18n）；浏览器实测：伴随设置默认折叠 ✓、右侧按钮排序即时生效 ✓、暗色主题下卡片/输入框/预览卡全部随 `--paper` 变化 ✓、编辑态→设置切换后 `.vditor-wrap` 完全卸载无重叠 ✓。

## 2026-08-29 — 博客三视图就地切换 + 图层系统扩展 + 组件左右布局 + 文章就地详情

**修改触发源**：用户 4 点反馈——

1. 侧边栏管理每个组件采用左右布局：左侧配置、右侧展示完整形态。
2. 博客顶栏顺序改 首页/关于/展示，三视图就地切换（非换页）：关于从下方加载上来（异步）；展示为左侧间隙消失融为容器、中间向右扩展覆盖右侧。
3. 每个图层可设置：图层1壁纸（图片/透明度/玻璃模糊）；图层2扩展覆盖博客三栏、知识库三栏与顶栏、设置面板；图层3预留花活（音乐碟片/歌词/统计弹窗图表）。
4. 文章详情完全显示在中间区域；新增「目录」组件进右侧，点击定位章节；异步只更新需要的部分。

**改动摘要**
- 就地切换：`ui store` 新增 `blogView`（home/about/showcase）与 `setBlogView`；`TopBar` 导航改为按钮组（首页/关于/展示），不再走路由；`BlogView` 重构为 `<Transition mode="out-in">` 三视图：关于从下方上滑进入、展示从左侧 scaleX 展开（左栏合并容器 + 中右合并区）。新增 `BlogAbout.vue`、`BlogShowcase.vue`（展示数据抽到 `blog/showcase-data.ts`，旧 ShowcaseView 复用）。
- 文章就地详情：`blog store` 新增 `openPost/closePost/currentPost/postLoading`；`PostCard` 点击改为就地打开（不再 router.push）；`BlogMain` 增加详情态（返回/标题/元信息/Markdown 渲染，进入淡入上滑）；注册表新增 `toc` 目录组件（右侧栏，`WidgetBox` 渲染 `TocPanel`，读取 `currentPost` 目录，点击 scrollIntoView）；`ui.restore` 为老配置自动补插 `toc` 组件。
- 图层系统：图层1 新增 `bgImage/bgImageOpacity/bgBlur`（上传走 `/api/upload/image`），`Desktop` 渲染 `.bg-wall`（cover/透明度/filter blur），个性化面板新增「图层1·背景壁纸」块；图层2 扩展 `--l2-a` 覆盖 `.kcol`（知识库三栏）、知识库顶栏、博客下拉面板（博客三栏此前已覆盖）；图层3 说明文案改为「预留花活层」，顶栏通透度保留。
- 组件左右布局：`.wd-card` 改为顶部操作栏 + `.wd-split` 左右两栏（左 `wd-config` 配置常驻、右 `wd-body` 舞台 + 真实栏宽 300px 预览）；移除伴随设置折叠；面板 `overflow:auto` 支持窄列横向滚动。

**关键决策（ADR）**：博客三视图就地切换保留旧路由（`/showcase`、`/about`、`/post/:id`）作深链兼容；目录为可配置组件（可增删/排序），默认启用并迁移补插；壁纸与图层均为作者层持久化。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：导航顺序 首页/关于/展示 ✓、关于/展示就地渲染与过渡 ✓、文章就地打开 + 目录组件联动 + 点击定位（scrollerTop 变化）✓、壁纸层渲染（opacity/blur）✓、知识库三栏与顶栏随 `--l2-a` 通透 ✓、侧边栏管理左 250px 配置 + 右 300px 完整预览 ✓、老配置自动补插目录组件 ✓。

## 2026-08-29 — 需求对齐后修正：只中间变动切换 + 组件两容器 + 三栏间距

**修改触发源**：用户反馈 3 点（先对齐后实施）——

1. 侧边栏组件卡为左右两个独立容器：左侧容器含操作栏（保存/取消/换栏/排序/启停）与配置，右侧容器展示组件在博客中的真实样式与状态；设置页右侧继续展示博客侧栏排序与组合效果。
2. 首页↔关于切换时左右侧栏不得重挂载/闪烁，只中间区域变动（关于从下方上滑）。
3. 展示视图保留左合并 + 中右扩展动效；另排查博客两侧与中间间隔过大。

**改动摘要**
- `BlogView` 重构：常规三栏（首页/关于）共用同一 `bv-cols` 分支，`BlogLeft/BlogRight` 常驻同一实例；仅 `b-mid` 内 `<Transition name="mid">` 在 `BlogMain`（首页信息流）与 `BlogAbout`（关于卡片）间切换（关于 `translateY(70px)` 上滑进入）。实测切换后左右侧栏 DOM 节点保持不变（data-stamp 验证）。展示视图仍为独立分支，进入时从左侧 `scaleX` 展开。
- 三栏间距：`.bv-root` 移除 `gap`（列间只由 11px 拖拽条承担）；`.desktop{--x}` 舞台宽度公式去掉 `- gap*2`，两侧留白由 28px 收敛到 16px（= side-pad）。
- 组件卡：操作栏（标题 + 保存/取消 + 换栏 select + 上/下移 + 删除 + 启停）并入左容器顶部，左容器含操作栏与配置体、右容器为舞台展示（真实栏宽 300px）；`.wd-split` 网格 `minmax(250px,290px) minmax(0,1fr)`、最小宽 640px，面板横向滚动兜底。

**关键决策（ADR）**：首页与关于共享左右侧栏实例（不重挂载）；展示视图维持特殊布局分支；列间隔统一由拖拽条承担。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：三栏间距 11px、舞台留白 16px ✓；首页→关于左右侧栏 DOM 保持同一节点 ✓、中间仅切换为 `.ab-card` ✓；展示视图 grid 300px+868px ✓；组件卡左容器 290px（含操作栏 7 控件）+ 右容器 350px（预览 300px）✓。

## 2026-08-29 — 组件三套方案 + 两独立容器 + 精选项目配置 + 活跃度优化 + 个性化修复

**修改触发源**：用户 5 点反馈——

1. 组件卡的两个容器要分开、四周圆角；右容器就是真实组件大小和颜色。
2. 个性化中有不可用的调节项。
3. 首页欢迎语下方项目（展示中的项目）需可在设置中配置。
4. 每月活跃度格子太小且无月份显示；目录组件首页不需要，进文章详情页才有。
5. 组件栏按页面分三套方案：首页 / 详情 / 关于。

**改动摘要**
- 组件三套方案（核心）：`WidgetItem` 增加 `page: 'home'|'detail'|'about'`；`widgetPage` 管理页签 + `pageWidgets/widgetsOf` getter；`saveWidgets/toggleWidget/addWidget/removeWidget/reorderColumn/toggleWidgetSession` 全部按页面方案作用域；`defaultWidgetsFor(page)` 生成默认（详情含目录，首页/关于不含）；restore 迁移：老配置归首页、首页目录移至详情、三页缺失自动补齐（详情若仅剩目录则用完整默认）；会话层 key 改 `${page}:${id}` 并兼容旧 key。
- 组件卡：改为两个独立四周圆角容器（gap 14px）：左容器=操作栏+配置（圆角卡），右容器=`widget-c` 真实组件样式（圆角/阴影/300px 栏宽），不再套舞台背景。
- 侧边栏管理：新增页面方案页签（首页/详情/关于），各自独立增删/排序/配置；右侧预览联动当前方案。
- 目录组件：首页方案默认不含，仅详情方案渲染（点进文章详情页右侧出现目录）；BlogLeft/BlogRight/BlogPanel 按当前渲染页（详情/关于/首页）取方案。
- 首页精选项目：`showHomeProject/homeProject`（默认显示 boke）；博客配置 → 首页精选项目块（开关 + 展示清单卡片选择）；BlogMain 的 proj-show 改为配置驱动（数据同展示页）。
- 每月活跃度：格子 8→12px、间距 3→4px、每列顶部月份标注（`hw-month`，与上月不同才显示）。
- 个性化修复：壁纸不透明度/玻璃模糊在未上传壁纸时 disabled（提示先上传）；移除个性化里与「知识库布局」分类重复的留白块。

**关键决策（ADR）**：三套方案共享类型 id、以 `page` 字段区分（渲染按页过滤，操作按管理页签作用域）；目录组件天然归属详情方案；会话层开关按 `${page}:${id}` 记录。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：首页无目录 / 详情页有目录（`.toc-panel` 出现）✓；侧边栏管理三页签（首页 7 组件、详情 8 组件含目录）切换独立 ✓；组件卡两独立圆角容器（左 300px 圆角卡 + 右 `widget-c` 300px 真实样式，gap 14px）✓；首页精选项目设置块（开关+4 卡片选择）✓；活跃度格子 12px + "8月" 月份标注 ✓；壁纸滑块无壁纸时 disabled ✓。

## 2026-08-29 — 组件卡布局 / 图层覆盖补齐 / markdown 行号 / KB 文件夹 / 活跃度 7 列 / 访问统计组件

**修改触发源**：用户 6 点反馈——

1. 组件卡左容器约一半宽、两容器上下居中、之间加分隔线。
2. 图层1壁纸看不到（透明度不可用）；图层2未覆盖博客左栏组件、记录编辑区、AI 对话区、LLMwiki 部分；LLMwiki 中栏需重设计。
3. markdown 语法（斜体/分隔线等）样式缺失；阅读需 IDE 式行号（每 1/5/10 行可调）。
4. 记录/收藏支持文件夹（创建/拖拽/颜色）与文档删除。
5. 每月活跃度从左到右 7 列 = 周一~周日。
6. 新增访问统计组件（访问次数/运行时长/全站浏览/近期活动）。

**改动摘要**
- 组件卡：`.wd-pair` 改 `1fr 1fr`（左约一半）、`align-items:center` 垂直居中、`::before` 中间竖分隔线；左容器圆角卡保持。
- 图层：Desktop 加 `has-wall` class，有壁纸时 `.bg-base` 只保留光斑（透明底），壁纸可见且透明度/模糊生效；图层2 覆盖补齐——`.lcard`（博客左栏组件）、`.reader/.reader-top`、`.ds-frame/.ds-titlebar/.ds-input/.msg.ai .bubble`（AI 对话）、`.wiki-read/.wr-head/.wr-doc/.wchunk`（LLMwiki）、`.cf-detail`、Vditor `.vditor-content`（编辑区）全部改为 `--l2-a` 透明 + blur；LLMwiki 中栏重设计为阅读区全宽（词条列表保留左栏，导入移入顶部）。
- markdown/行号：`.md-doc` 增强 em/strong/del/hr（渐变分隔线）/table 样式；新增 `docLineNos/docLineStep`（默认开、每 10 行），博客配置 → 文章阅读可开关与选 1/5/10；文章详情 `po-body` 加 `.md-gutter` 行号列（IDE 式，间隔显示）。
- KB 文件夹：后端 `DocUpsert/DocOut/DocListItem` 加 `folder`（经 doc_meta 持久化，list 返回 folder）；kb store 加 `folders`（本地持久化）、`createFolder/removeFolder/setFolderColor/renameFolder/moveDocFolder/removeDoc`；KbLeft 记录树按文件夹分组（色点可点击循环换色、hover 删除文件夹/文档、拖拽文档入文件夹或未分组、顶部新建文件夹）。
- 活跃度：`monthGrid` 转置为 `dayCols`（WEEK_ORDER 周一~周日），7 列顶部星期标签（一~日）。
- 访问统计组件：注册表新增 `visit`（默认启用），WidgetBox 渲染访问次数（localStorage 累计）、本次运行时长（计时器）、全站浏览、近期活动列表。
- 环境：后端以 `BOKE_DATA_ROOT=server/devdata` 重启（此前误用默认 BokeData），数据目录恢复正确。

**关键决策（ADR）**：文件夹归属存文档 `doc_meta.folder`（后端小改、SQLite 索引天然持久化），文件夹元数据（名称/颜色）存前端 localStorage；行号按源 markdown 行数近似对齐渲染行（标题/列表错位可后续精修）。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：组件卡 340+340、align center、分隔线 1px ✓；壁纸层渲染 + has-wall 透明底 ✓；记录树文件夹创建/拖拽（未分组 5→4→5 回滚）/改色（#5E5CE6→#30D158）/删除文件夹 ✓；活跃度 7 列星期标签 ✓；文章行号 11 行、间隔显示 1/10 ✓；LLMwiki 中栏阅读全宽 + 导入移顶 ✓；访问统计可添加 ✓。

## 2026-08-30 — 玻璃体系重构（去模糊/淡色相/范围收敛）+ 组件卡横线 + 动效优化 + 编辑器残留修复 + 活跃度宽度

**修改触发源**：用户 7 点反馈——

1. 图层2只改大容器，不改变文字和小组件（按钮/输入框等）。
2. 侧边栏管理上下组件间加横线，左右间不需要横线。
3. 个性化图层2加入很淡的色相，区分白色与白色。
4. 透明度效果优化：当前雾蒙蒙，改毛玻璃/玻璃效果，不需要模糊。
5. 大页面变化间动效优化，不生硬。
6. Bug：编辑器页面与设置页面重合（编辑残留，点设置后中间下方显示部分编辑器内容）。
7. 每月活跃度热度未用尽组件宽度，只显示在左半边。

**改动摘要**
- 玻璃体系重构（x3+x4）：`:root` 新增 `--glass-bg`（paper 混 `--l2-tint` 品牌色相）与 `--glass-sheen`（顶部高光渐变）；ui store 新增 `l2Tint`（0~30 默认 8）+ `setL2Tint`，App.vue 下发 `--l2-tint`；所有玻璃容器（kcol/widget-c/lcard/blog-main/顶栏/BlogPanel/reader/ds-frame/wiki-read/wr-doc/独立页顶栏）统一为「高光渐变 + glass-bg×通透度 + `backdrop-filter:saturate(1.6)`」，彻底去掉 blur（不再雾蒙蒙）。
- 图层2范围收敛（x1）：仅大容器随通透（上述列表），内部细节回退实底——`.ds-input`/`.ds-input textarea`/`.ds-titlebar`/`.msg.ai .bubble`/`.wchunk`/`.cf-detail`/Vditor `.vditor-content` 恢复 `var(--paper)` 实底。
- 个性化（x3）：图层2块新增「淡色相」滑杆（0~30%，混入品牌色，白色之间更易区分）。
- 组件卡（x2）：移除 `.wd-pair::before` 左右竖线；`.wd-card` 改为上下组件间横线分隔（`border-bottom`，末卡无边框）。
- 动效（x5）：视图切换与模式切换统一 `cubic-bezier(.16,1,.3,1)`（更柔）、时长拉长（bv 0.55s / mid 0.5s / layer 0.5s）、进出带轻微缩放/位移；`.layer-blog/.layer-kb` 由 `display:none` 改为 `visibility+opacity+transform` 过渡（模式切换有动效）。
- 编辑器残留（x6）：`.vditor-wrap` 加 `isolation:isolate;position:relative;z-index:0` 防渲染残留溢出到设置页；编辑区恢复实底 paper。
- 活跃度（x7）：`.heat-grid{width:100%}`、`.hw{flex:1;align-items:center}`，7 列均分铺满组件宽度，格子居中。

**关键决策（ADR）**：玻璃统一为「高光渐变 + saturate（无模糊）」风格；图层2通透与淡色相只作用于大容器，细节元素实底保证文字/按钮清晰；模式切换用 visibility 过渡替代 display:none。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；浏览器实测：顶栏/卡片 backdrop-filter=`saturate(1.6)`（无 blur）+ 高光渐变 ✓、`--l2-tint=0.08` 淡色相 ✓、组件卡左右无竖线 + 上下横线（末卡无边框）✓、活跃度 7 列均分铺满（列宽 29px、格子居中）✓、编辑区实底 + isolate ✓。

## 2026-08-31 — 第 8 轮：展示页 iframe 重构 + AI 服务统一管理 + 记录/LLMwiki 交互

**阶段目标**：按用户 5 点反馈重构展示页、落地收集真数据、优化记录左/右栏交互，并把 LLMwiki 右栏改为 AI 管理员。

**修改触发源（用户原话摘要）**
1. 展示页右侧改一个大的容器，上传一个 HTML 介绍项目，后续只做增删关系；左侧卡片只显示项目名，右侧放 GitHub + 下载；项目名/链接/下载文件在设置中配置。
2. 知识库收集功能还只是硬编码，没有实际内容。
3. 记录左侧区去掉"未分组"标识；点加号可选新建文件或文件夹；鼠标放上去右侧叉号去掉。
4. 下方"新建"改为"新建文档"。
5. 记录右侧 AI 对话重做：去除 deepseekharness 一行、下方不设横线分割、对话框分两个区域、发送按钮入输入框内右下角、下方加号支持添加文件与更多、切换服务（deepseekharness / deepseek 官网）；LLMwiki 右栏改为 AI 管理员（本项目维护 llmwiki 的 agent），后台统一管理 AI；LLMwiki 需呈现整理日志（哪些文档已进入知识库）与 RAG。

**改动摘要**
- 展示页：新增 `showcase` 后端路由（manifest.json + html/ + dl/ 文件化清单；`/api/showcase` 项目 CRUD、`{pid}/html` 上传/同源 iframe 服务、`{pid}/download` 上传下载包）。前端 `BlogShowcase.vue` 重构为左卡（项目名 + GitHub/下载 图标）+ 右侧单一大容器整页 iframe；项目名/链接/下载包在「设置 → 博客 → 展示」统一配置。`main.py` 将 `X-Frame-Options` 改为 `SAMEORIGIN` 以允许同源 iframe 嵌入。
- 收集去硬编码：收集文件清单由后端扫描真实目录返回（沿用既有可能），本地文件预览 MVP 提示。
- 记录左栏：去除两级"未分组"标题；分区「＋」弹出菜单支持「新建文档/新建文件夹」；行级删除叉号移除（统一走右键菜单「打开文件所在位置/删除」）；底部按钮改为「新建文档」。
- 记录右栏 AI（`AiPanel.vue` 重做）：分区域1消息/区域2输入工具条；发送按钮内嵌输入框右下角；输入区下方加号菜单（添加文件 / 切换服务 / 清除对话）；服务切换支持 Boke Agent / DeepSeek Harness（连接态占位）/ DeepSeek 网页端（右侧 iframe 嵌入官网）；底部工具条去掉横线分割。
- LLMwiki 右栏（`AiAdmin.vue`）：AI 管理员面板，含「整理日志」与「RAG 对话」两页；整理日志展示 记录/收集 → 已进入知识库 的状态清单（绿点=已进入，＋挑选进入、× 移除，支持增量出入）。
- 后端 AI 管理（`ai.py`）：`/api/ai/services` 服务注册表 + `/api/llmwiki/ledger` 进入知识库管线 + `ingest-source`/`evict-source` 增删控制；`llmwiki_service.import_to_wiki`（collect）/ `collect_service.import_to_wiki` 支撑。

**关键决策（ADR）**
- 展示页以"上传 HTML + 下载包"文件化清单为事实来源，前端只做渲染与配置增删，符合"后续只做增删关系"。
- AI 服务区分为 agent（Boke，维护 llmwiki，有整理日志）／connector（DeepSeek Harness，需本地插件连接）／web（DeepSeek 网页端，右侧打开）三类，前端按 kind 动态渲染。
- 知识库"进入"通过目录/文件占位 + wiki 词条推导（`kb-{id}.md` 前缀识别记录），支持挑选、增量、移除。

**自检**：`vue-tsc --noEmit` 通过；`vite build` 通过；后端 `.venv` 导入 `app.main` 成功（19 条路由，含 showcase/ai）；依赖方法（llmwiki/collect/personal 各接口）均存在。

## 2026-08-31 — 第 9 轮：AI 设置页 + 图层玻璃效果可切换 + 全局字号 + 展示上传可达

**修改触发源（用户原话摘要）**
1. 当前右侧区域的没有变化。设置中添加 AI 设置，和 AI 相关的一些设置放置到其中。
2. 图层2、图层1 的效果可以选择：玻璃效果、液态玻璃效果等。
3. 字体调节没有用。
4. 设置中展示关于项目的设置不可用，没有上传文件处，也没有上传 HTML 处。

**改动摘要**
- 设置新增「AI 设置」页（`SettingsPanel` + `SettingsNav` 导航 + `SettingsTab['ai']`）：默认对话服务（Boke Agent / DeepSeek Harness / DeepSeek 网页端）、Harness 地址、网页端 URL、显示工具调用记录开关，全部持久化 localStorage；`AiPanel` 默认服务读 `ui.aiDefault`，并提供「进入 AI 设置」入口。
- 右侧预览修复（点1）：`SettingsPreview` 标题映射补 `ai`；新增 AI 设置预览区块（默认服务 + 三类服务地址 + 工具记录开关）——此前切到 AI 页右栏为空，正是"右侧区域没有变化"的根因。
- 图层玻璃效果可切换（点2）：ui store 新增 `glassType`（glass/liquid/solid）、`data-glass` 根属性 + `app.css` 三种样式（玻璃=saturate 通透；液态=轻 blur+更亮高光+描边；实底=去玻璃、各层不透明）；个性化页加「图层 · 玻璃效果」分段选择器；预览芯片实时显示当前玻璃类型。
- 全局字号修复（点3）：`.md-doc` 设 `font-size:var(--fs)`；新增 `.vditor-wrap .vditor-content .vditor-reset, .vditor-wrap .vditor-ir pre.vditor-reset{font-size:var(--fs)}` 让 Vditor 编辑器正文跟随全局字号——此前仅 body 生效、编辑器保持 Vditor 默认 16px，正是"字体调节没有用"的根因。
- 展示上传可达（点4）：后端 `showcase.py` 已提供项目 CRUD + HTML/下载包上传（manifest.json 文件化清单）；前端 `SettingsPanel` 展示子页空清单时自动展开「新增项目」表单（含上传说明提示），项目卡内提供「介绍 HTML」与「发布包」上传入口，缺说明文案补齐。

**关键决策（ADR）**：玻璃效果以「单一 glassType + 根 data-glass 驱动」实现，三类风格切换只改 CSS 变量，不开新状态；字体统一以 `--fs` 为单一来源下发到 body/阅读区/编辑器三处，避免局部硬编码覆盖；展示上传遵循"文件化清单、前端只做关系"。

**自检**：`vue-tsc --noEmit` 通过（本轮改动无 TS 错误）；`vite build` 通过；后端 `.venv` 已确认主路由注册 showcase.router。待用户重建/刷新后预览确认。


## 2026-08-31 — 第 10 轮：记录侧 AI 对话重做落地 + 首次全栈审计与关键修复

**修改触发源（用户原话摘要）**
1. 记录右侧 AI 对话重做：去除 deepseekharness 冗余行、右侧下方不设横线分割、对话框分两个区域、发送按钮置于输入框内右下角、下方加号支持「添加文件及更多 / 切换服务」，服务仅保留 DeepSeek Harness / DeepSeek 官网；LLMwiki 右侧区域改为「AI 管理员」。
2. 收集功能内容仍有大量硬编码，文件非真实文件不可查看。
3. Markdown 编辑区域暗色模式下文字看不清。
4. 全面梳理当前功能与设计、理清每页功能与逻辑、架构与文件结构排查，检查不足与 bug，不确定处询问。

**改动摘要**
- 点1 AI 对话重做（回顾+确认落地）：\AiPanel.vue\ 重写为两个区域（消息区 + 停靠区），发送按钮内嵌输入框右下角，输入区加号菜单（添加文件 / 切换服务 / 清除对话），服务仅 2 个外部服务（DeepSeek Harness / DeepSeek 官网）——Boke Agent 退出记录侧，作为 LLMwiki 专属「AI 管理员」\AiAdmin.vue\（整理日志 + RAG 对话）按 \group==='wiki'\ 自动呈现于右栏；\KbRight.vue\ 保留「AI对话/目录」标签页，目录仅对 mine 生效。
- 点2 收集去硬编码（回顾+确认落地）：后端新增 \GET /kb/collect/content\（\collect_service.read_preview\），演示文件改为真实 md/txt/html 文本；中栏 \KbMid.vue\ 有上传（底部「上传」）/预览/转存为记录/摄入 LLMwiki；HTML/文本在线渲染、二进制格式提示不可预览。
- 点3 暗色可读性：\pp.css\ 为暗色 Vditor 正文/引用/链接/代码/删除线补高对比度色。
- 点4 全栈审计（Agent 47278113 输出）：见修复清单。

**本轮修复（审计 → 代码）**
- 高：SSE 契约断裂 → \gent.ts\ 归一化后端 {event,data} 为扁平 StreamEvent（plan_start/tool_call/sources/delta/done），修复「AI 对话回答恒空」这一核心功能 bug。
- 高：收集侧 \scope='collect'\ 后端未实现 → \AiPanel.vue\ 统一查 personal 域。
- 中：AI 设置未接线 → \AiPanel.vue\ 官网 iframe/「在浏览器打开」改读 \ui.aiWebUrl\。
- 中：收集 HTML 预览 v-html 未消毒（XSS）→ \KbMid.vue\ HTML 分支加 DOMPurify 白名单。
- 低：顶栏「dsh · 已连接」虚假徽标 → \TopBar.vue\ 改按 \ui.aiDefault\ 显示（官网网页 / Harness 未连接）。

**已知限制（本轮未改，留待后续）**
- LLMwiki 状态恒为 ready，「增量索引」body_hash 未使用（需差异 ingest 或删除多余状态）。
- FTS 查询用户 token 未转义（含操作符会 500）；chunks 检索为全表 Python 扫描。
- \kb.ts\ \yGroup\ getter 死代码；左右栏 Split min/max 不对称（179~380 / 200~420）。
- 无鉴权本地端点（ingest-folder 可读任意目录、open-folder 触发资源管理器）——绑定非回环/加鉴权前需收敛。
- 博客导航顺序为「首页/关于/展示」，与规范「首页/展示/关于」略有出入（用户未在本次确认是否需要调整）。

**自检**：\vue-tsc --noEmit\ 通过、\vite build\ 通过。待重建/刷新预览确认。

## 2026-09-01 — 第 11 轮：LangChain Agent 落地 + 全栈审计修复 + 文档更新

**修改触发源（用户原话摘要）**
1. 修复所有问题，并更新文档，要非常详细。
2. 继续 langchain 的 agent 开发，调研好的实现方式，多方考虑能力，给其加入 skill 和 tool、function。
3. 要有逻辑、顾全全局的修改，不偷懒、效果优先、架构清晰、代码规范、文件结构清晰、有兴趣重构的勇气。

**（一）后端审计修复**
- **D-5 LLMwiki 状态/增量索引**：新增 `llmwiki_docs` 表（status/body_hash/error/chunk_count/wiki_title）；重写 `llmwiki_service.ingest_item` 实现真实状态流转 `pending→indexing→ready/failed`，body_hash 相同且 ready 时增量跳过（省分块/向量化）；`list_wiki_docs` 按状态输出；`delete_wiki_doc` 全量清理（原始文件+向量+词条+元数据），支持重摄入与完整删除。
- **D-6 安全·本地文件系统**：新增 `security.py` — 环回守卫（`require_local_fs`，远端访问敏感端点 403，`BOKE_FS_EXTERNAL` 可放开）＋受控路径（`path_within/resolve_allowed` 限定数据根内，防目录穿越）；接入 `personal.open_folder/rebuild_index`、`llmwiki.ingest-folder`、上传落盘。
- **D-8 检索性能/注入**：`search_service` 新增 `_fts_query` 对用户 token 双引号包裹并转义（FTS5 注入安全）；`_bm25_llmwiki` SQL LIKE 预筛减全表扫描；个人层 `_bm25_personal` 走 FTS5 快路径 + 命中补载，消除 O(n²)。
- **E-1/E-2 低危**：`database.py` 加 `PRAGMA busy_timeout=5000`（WAL 写竞争等待而非报 locked）；`personal_service` 保存统一写 `body_hash`，与 LLMwiki 增量口径一致。
- 前端 **A-2 收尾**：`agent.ts` 透传 `skill`；`AiPanel` 记录侧显式 `general_qa`；`AiAdmin` 显式 `wiki_maintain` 并更新标题。

**（二）LangChain Agent 实施（skill + tool + function）**
- 依赖：安装并验证 `langgraph 1.2.11`、`langchain 1.3.18`、`langchain-openai`、`langgraph-checkpoint`。
- 调研：`create_react_agent` 已弃用，改用 `langchain.agents.create_agent`。
- `tools.py`（functions 原子层）：`@tool` 封装既有服务，8 工具 `kb_search/wiki_search/kb_read/wiki_read/kb_list/ledger_status/kb_ingest_into_wiki/kb_evict_from_wiki`；`ContextVar` 来源缓冲 + `ALL_TOOLS`；写回受 `agent_allow_write` 门控、未授权零副作用。
- `skills.py`（能力编排层）：四声明 `SKILL_TOOLS/WRITABLE/WRITE_TOOLS/SKILLS` + `resolve_skill/build_system_prompt/resolve_tools`；提示统一「基于来源回答、不确定不编造」。
- `langgraph_agent.py`（编排/流式层）：`create_agent` 按 skill 组装缓存；`astream_events`(v2)→`plan_start/tool_call/sources/delta/done`；`on_chat_model_end` 非流式兜底 + `usage_metadata` token 统计；HITL interrupt 骨架（`agent_hitl`+InMemorySaver）。
- `ledger.py`/`wiki_ops.py`：整理日志单源 + 写回统一实现，`routers/ai.py` 与 Agent 工具共用。
- `agent_service.py` 重构门面：`AVAILABLE && has_llm()` 判真否，异常回退 demo。
- 前端 `skill: 'general_qa' / 'wiki_maintain'` 显式传递。

**（三）文档更新**
- `docs/design/5-backend/ai-agent-design_v1.0.md`：更新为 **V1.1（已实施）**，按代码收敛 Tools/组装/事件/写回门/目录/验收。
- `docs/process/change-20260901-langchain-agent-and-audit-fixes.md`：新增审计修复映射 + Agent 实施 + 回归报告。
- `docs/process/INDEX.md`：登记变更记录与 ai-agent-design 状态。

**关键决策（ADR）**：写回以「工具级 `agent_allow_write` 门 + `need_approval` 事件标记」实现，HITL 单独由 `agent_hitl` 控制，避免默认开启造成交互复杂度；来源经 `ContextVar` 缓冲在 `tool_end` 聚合去重后统一 `sources` 下发，保证溯源一致且前端可复用；整理日志/写回下沉为单一来源（`ledger.py`/`wiki_ops.py`），路由与工具共用防漂移。

**自检**：后端 `.venv` 导入 `app.main` + `app.ai.*` 成功（langgraph AVAILABLE=True）；`agent_service.run/stream` 冒烟通过，事件序列满足契约；`vue-tsc --noEmit` 通过、`vite build` 通过（222 modules，5.2s）；未配置 `BOKE_LLM_KEY` 时走 demo（`has_llm()` 门控），配置后走真模型。

## 2026-09-02 — 综合改进落地（P2 剩余 + V1.2 新增）

**阶段目标**：按 `cankao-integration-layout_v1.2.md` 确认路线，完成 P2 剩余项与 V1.2 新增亮点，并回归验证。

**产出物**
- P2-② 收集批量上传 + 摄入状态流转（合并做）：`stores/kb.ts` 新增 `collectIngesting` + `uploadCollectFiles`/`ingestCollectFiles`；`KbMid.vue`/`KbLeft.vue` 多选/拖拽上传、摄入中动画 + 结果摘要。
- P2-③ 知识地图（内联 SVG）：新增 `web/src/kb/KnowledgeMap.vue`（自研力导向，无 D3/ECharts）+ `api/graph.ts`；`KbMid.vue` 词条区「阅读 · 知识地图」子导航，数据 ≥3 节点且 ≥2 边才显示入口。
- V1.2-③ 发布联动编译：`KbMid.vue` 记录编辑头「发布并编译」按钮，**复用 `wiki_ops.ingest_into_wiki('record', id)` 单一写回**，未新增重复端点。
- V1.2-④ URL 收藏：`collect_service.add_web_clip` + `.weblink→web` 格式 + `_web_preview`；`routers/collect.py` `POST /api/kb/collect/web`；`KbMid.vue`「收藏 URL」入口 + web 详情「打开链接」。
- V1.2-⑤ 词条详情更新记录：`wiki_detail` 返回 `compiled_at`；`KbMid.vue` 详情面板「📝 更新记录」行。

**关键决策（ADR）**
- 「发布联动编译」不新建写回端点，直接调既有 `/api/llmwiki/ingest-source`（`source_type='record'`），守住「wiki_ops 为写回单一来源（禁止各自复制逻辑）」的项目硬约束。
- URL 收藏以 `.weblink` 文件存 collect 目录，`_fmt` 映射为 `web` 类型；仅保存 url/title/description 元数据（不抓全文，离线/失败自动用主机名兜底），避免版权与体积问题。
- 知识地图只在内联 SVG 力导向、数据足够时渲染入口，不制造空壳；图源复用后端 `graph_service`（分类/标签/词条/概念 + 共现边）。

**自检 + 回归**
- `vue-tsc --noEmit` 无错误；`vite build` 通过（3.2s）。
- 后端 `app.main`/`collect`/`llmwiki`/`graph` + services 导入 OK；重启后 `/api/graph` 返回 11 节点/13 边。
- `POST /api/kb/collect/web` 抓标题成功（Introduction | Vue.js），列表 `url` 正确回填；`read_preview` web 卡片正常。
- `ingest-source(record)` 端到端成功（1 分块）；`wiki_detail.compiled_at` 正常返回。

**阶段完成摘要**：P2 剩余 2 项 + V1.2 新增 3 项全部落地并回归通过；设计文档更新至「全部完成」状态。服务已重启加载新端点（frontend :5173 / backend :8765）。

## 2026-09-06 —— 评审整改执行（P0 架构收敛 + P1 安全/补测）

承接 
eview-20260906-project-full.md，按「全部开始」执行全部整改项。后端 P0/P1 已完成并经全量回归。

**P0 架构单一来源（已完成）**
- knowledge/retriever/_bm25_score.py（bm25_tokenize/score_tokens/bm25_llmwiki/fetch_chunk）、
etriever/rrf.py（rrf）、knowledge/constants.py（统一 KIND_*）三处单一实现。
- 改正逆依赖：
etriever/bm25|vector|hybrid 不再 rom .. import search_service；search_service 删自带 _fetch_chunk 副本、BM25/RRF 走共享模块。
- 向量写回收口收敛：llmwiki_service.py、
ebuild.py 全部 ector_store.* 写回改经 storage/base.get_vector_storage() Protocol。

**P1 安全收尾（已完成，§1 修复表刷新）**
- SSE 工具异常脱敏（langgraph_agent 
esult_summary → 固定提示 + logger.exception）。
- CORS：llow_methods 显式收窄 + _warn_open_cors() 非本机通配告警。
- eval 评估集越界路径不回落绝对路径（返回固定文案）。
- commit message _sanitize_commit_message（限长200 + 白名单字符 + 压平空白/换行）。
- manifest.update_meta _META_WRITABLE 字段白名单收口。

**P1 补测（已完成）**
- 新增 	ests/test_p1_business.py（11 用例）：个人层 CRUD/鉴权/重建、博客公开投影、展示页 CRUD + 下载路径安全、图谱节点/边 + 作者鉴权、P1 安全加固定点。

**回归**：全量 pytest **58 passed**（原 47 + 新增 11）。评审报告 §0/§1/§2/§6/§7 已同步为完成态。

## 2026-09-06 —— 整改收尾（P2 前端全部完成）

按用户「全部开始」指令完成 P2（前端可维护性）全部子项，整改闭环。

**P2 前端完成**
- **拆分巨型组件**：`SettingsPanel.vue`（1212 行）仅保留核心设置，`博客配置`拆 `SettingsBlog.vue`、`基础设施`拆 `InfraSettings.vue`、`健康度看板`拆 `EvalDashboard.vue`。
- **设置双入口职责明确**：博客侧 `TopBar` gear → `BlogPanel`（云端会话级轻量个性化：主题/强调色/字号/侧栏组件，退出即还原）；知识库侧 `TopBar` gear/头像 → `SettingsNav`+`SettingsPanel` 全量设置（作者级），`SettingsNav` 新增 `基础设施`/`健康度看板` 分类，左栏「完成设置」退出。
- **接入 `/api/eval/*`**：新增 `api/eval.ts` + `EvalDashboard.vue`，健康度快照（索引/向量/事实源覆盖/FTS/图谱/Git/重建失败）+ 检索质量指标（BM25/向量/混合 三路 Hit@K/MRR/NDCG）；字段与后端 `health()`/`metrics()` 逐一对齐。
- **接入 `/api/settings/kb`**：`settingsApi.getKb/putKb` + `InfraSettings.vue`（索引后端/重建批size/启动重建/Git 版本化+自动提交+git_ignore/评估集路径/看板开关）。
- **前端单测基建（vitest）**：新增 `vitest.config.ts` + `test`/`test:watch` 脚本 + 依赖（vitest/@vue/test-utils/jsdom）；`ui.spec.ts`（双层持久化/数值钳制/restore 列宽 v2/gomode 登录门禁）、`markdown.spec.ts`（渲染/消毒/协议阻断/锚点/字数）—— **17 passed**。修 3 处测试断言偏差：wordCount CJK 逐字计 4、goMode 需先注入登录态、restore 测试需在建 store 后写存储。

**回归**：后端 pytest **58 passed**；前端 vitest **17 passed**；`web` 生产构建（vue-tsc + vite build）通过。评审报告 §7 已同步 P2 为 ✅ 完成态。

## 2026-09-06 —— 设置中心重设计 1.0 收尾：G4 Harness 调用记录 / G5 切分策略框架 + Schema 高级编辑 / G6 向量库现状

上一轮遗留项（G4/G5/G6）全部落地，设置中心重设计 v1.0 四大未落地项闭环。

**G4 Harness 调用记录（后端 + 前端）**
- 新表 i_call_logs（幂等迁移，字段：id/service/ts/action/status/latency_ms/tokens_in/tokens_out/query/error/meta）。
- 单一读写入口 server/app/ai/call_logs.py（record/timed/list_logs/clear_logs），打点失败绝不影响主流程。
- 
outers/ai.py 新增 **GET /api/ai/logs**（service 过滤 + limit ≤200，读需登录）、**DELETE /api/ai/logs**（写需作者）。gent_service 用 call_logs.timed 包裹 LLM 调用落点。
- 前端 HarnessZone.vue（连通检测 + 调用记录列表 + 清空）挂载进 SettingsPanel.vue「AI 设置 → DeepSeek Harness」，替换原前端直接 ping 的手动连通块（移除死代码）。

**G5 切分策略框架 + Schema 高级编辑（后端 + 前端）**
- server/app/knowledge/chunkers/：注册表（base/fixed_window/markdown_structural/recursive/semantic），strategy_manifest() 输出 id/name/desc/scene/params(schema)。
- 
outers/settings.py：_KEYS 增 
rf_k/query_rewrite/chunker_strategy/chunker_params；新增 retrieve 分组 **GET/PUT /api/settings/retrieve** 与 **GET /api/settings/strategies**；compile 分组 **GET/PUT /api/settings/compile**（compile_advanced：摘要/标签/要点/别名/小节区间，含区间清洗）。
- 
outers/llmwiki.py 新增 **GET /api/llmwiki/schema**（schema_manifest()：完整字段约束 + 示例 + frontmatter 规则 + 编译约束）。
- 前端：RetrieveLab.vue（切分策略卡片 + 动态参数 + 向量化自检 + 向量库统计）挂载进「检索与生成」；CompileSchema.vue（Schema 完整字段规则折叠 + 高级约束编辑）挂载进「知识编译」。补 RetrieveLab.vue computed 缺失导入。

**G6 向量库统计 + embedder 卡**
- 确认复用 /api/health（ectors：backend/total/compiled/raw_cut/personal）+ /api/ai/embed-test 即满足「向量库统计」与「向量化自检」展示；未新增后端接口，纯前端组装。原先后端自测任务的 /api/health 已含向量数据。

**回归**：后端 pytest **75 passed**（新增 G4/G5 相关用例 8 例：call_logs/retrieve/strategies/compile/schema 等）；前端 vitest **22 passed**；web 生产构建（vue-tsc + vite build）通过。设置中心重设计 v1.0 至本轮的 ①②③④ 全部闭环。

**遗留（非优先级）**：M4 sqlite-vec（C 扩展）；raw/ 与 eval/set.json 是否纳入 Git 管理待用户决策。

## 2026-09-07 —— 初始页视觉 + 设置生效修复 + 主题风格重构

**修改触发源**：用户四条反馈（①初始页文字/地球配合差、加月球、0/1 更密、银河系旋臂太密重叠 ②个性化/账号部分配置未生效（上传图片/改边框）③主题优化：简约、凝练、无透明、黑白灰、多套风格、苹果质感）。

**① 初始页视觉优化（earth→galaxy 共享渲染器）**
- `web/src/blog/binaryEarth.ts`：`TWIST` 3.4→5.0；旋臂半径 `gr` 分布放宽 `0.20 + Math.random()*0.80`；`armSpread` 0.11；粒子尺寸 `s: 9 + Math.random()*11`；`galR` 0.52→0.58（旋臂更分离、减少重叠）；`DrawOpts` 新增 `moon`；新增月球绕星球的绘制逻辑。
- `web/src/blog/BlogHero.vue`：粒子密度 `n = Math.round(260 + ui.heroFx * 6.8)`（0/1 更密）；`centerX: w*0.60, centerY: h*0.50, radius: Math.min(w,h)*0.40, moon: true`（标语与地球重叠产生景深）；`.bh-lname` 字号增至 `clamp(44px,6.4vw,72px)` 并加多重视觉投影；`.bh-type` 浅色字号增至 `clamp(17px,2.3vw,23px)`。

**② 设置不生效修复（401 + 边框视觉）**
- 定位根因：未登录时 `PUT /api/account`、`POST /api/upload/image` 返回 **401**，导致上传/保存静默失败。
- `stores/account.ts`：`save()`/`uploadAvatar()` 改为返回 `Promise<boolean>`，401 静默、其余错误可读提示。
- `views/Desktop.vue`：`setUnauthorizedHandler` 区分已登录/未登录；未登录时打开登录浮层并提示「上传/保存需要作者登录」。
- `components/Ui/SettingsPanel.vue`：壁纸上传 `onWallpaperChange` 捕获 401 静默；头像上传改用 `uploadAvatar` 返回值。
- `styles/app.css`：`.w-ava[data-style="gradient"]` 由纯色改为 `linear-gradient(135deg,var(--brand),var(--brand-3))`（修复渐变边框实际渲染为纯色）。`SettingsPanel.vue` 新增 `setAvatarStyle()`，边框样式修改即改即存（自动调用 `account.save()`，无需再点「保存账号」）；保存提示文案同步更新（头像与边框样式即改即存）。

**③ 主题风格重构（新增预设风格 / 默认实底无玻璃 / 黑白灰为主 / 苹果质感）**
- `stores/ui.ts`：新增 `StylePreset`（apple/mono/graphite/pearl）、`stylePreset` state（默认 apple）、`setStylePreset` action，persist/restore 序列化；`glassType` 默认改为 `'solid'`（默认实底无玻璃）。
- `web/src/App.vue`：新增 `PRESETS`（四套预设 × light/dark 中性色：纸面/墨色/描边/底图/阴影）；新增 `applyStyleVars()` 内联写回 `--paper/--ink-2/3/4/--line/--app-bg/--sh-card/--paper-shadow/--tb-shadow` 与 `data-style-preset`；接入 `applyCssVars()` 与 `watch`。
- `styles/app.css`：`body` 背景改为 `background:var(--app-bg,#E9E9F6)`。
- `components/Ui/SettingsPanel.vue`：个性化新增「风格预设」分段选择器（苹果/单色/石墨/珍珠），即改即存。

**关键决策（ADR）**：预设风格只控制「黑白灰」中性色层与质感，强调色仍由 ACCENTS 独立控制；新数据字段 `stylePreset` 向后兼容（restore 校验合法值）；玻璃默认实底满足"无透明/无玻璃"，保留 glassType 切换。

**回归**：`web` 生产构建（vue-tsc + vite build）通过（约 269 modules，7.18s）；非零退出码仅来自沙箱限制 npm-cache 写日志，与源码无关。

## 2026-09-07 —— 初始页微调 + md 编辑器表格修复 + md 指示弹窗 + 整体验证

**修改触发源**：用户第五轮反馈（①地球缩小 75%、月球变大、银河系更散无重叠 ②地球 01 粒子间距缩小一半、大小变动 ③md 编辑器表格等 bug，md 指示改为弹出窗口 ④验证项目整体可用性与显示逻辑）。

**① 初始页视觉微调（earth→galaxy 共享渲染器）**
- `web/src/blog/binaryEarth.ts`：银河分布径向放宽 `0.22 + Math.random()*0.78`；`armSpread` 0.11→0.26（同臂粒子彼此错开、更开阔不重叠）；粒子字号 `s: 9 + Math.random()*11` → `7 + Math.random()*9`（更细密）；月球半径 `7*ms` → `11*ms`（更大更清晰）。
- `web/src/blog/BlogHero.vue`：粒子密度 `n = Math.round(600 + ui.heroFx*15)`（0/1 更密，间距约减半）；`radius: Math.min(w,h)*0.40` → `0.30`（地球缩小为 75%）。

**② md 编辑器表格修复 + md 指示弹窗**
- `web/src/components/Editor/EditorVditor.vue`：追加 `:deep(.vditor-reset table...)` 覆盖 Vditor 默认浅色硬编码，改用具令牌 `var(--line)/var(--ink)` 适配深浅主题；`display:block;overflow-x:auto` 防宽表溢出；单元格 `word-break:break-word` 可换行。
- `web/src/styles/app.css`：`.md-doc table` 增加 `display:block;overflow-x:auto`，`th/td` 增加 `word-break:break-word`。
- `web/src/kb/KbMid.vue`：md 指示由内嵌面板改为 **Teleport 弹窗**（遮罩 + 居中面板，`.mdh-mask/.mdh-panel`），新增 `copyMd()` 点击复制语法片段、Esc 关闭；关闭监听改为常驻 `onMounted/onBeforeUnmount`（避免卸载泄漏）。
- 排查结论：markdown-it 默认渲染表格正常，非渲染管线 bug，属样式/主题问题。

**③ 整体验证**
- `vue-tsc --noEmit` 通过；`vite build` 成功（269 modules，同约 4.55s）；`vitest run` 2 文件 19 测试全通过；dev server 启动无 console 错误（OpenPreview 校验通过）。
- 关键核对：`buildBinaryEarth(w,h,count)` 与 `drawBinaryEarth(...,{centerX,centerY,radius,moon})` 接口一致，`Icon/ref/watch/onMounted` 等导入齐全，无空引用。

**回归**：web 生产构建（vue-tsc + vite build）通过；沙箱限制 npm-cache 写日志导致的非零退出码与源码无关。

## 2026-09-08 —— 第 22 轮：音乐管理入后台 + 引力场/月球统一三维透视建模

**修改触发源**：用户两则需求——①音乐组件的上传等管理放后台设置，前台只能点开旋转歌曲；②北纬45°视角下月球透视效果不佳、引力场「面」不对，要求先建模建立坐标系（隐藏线框），使引力场与星球配合符合现实观感。

**① 音乐管理移入设置中心（后台）**
- `web/src/components/ui/SettingsPanel.vue`：`personal` 标签页新增「音乐库」模块——音频上传建曲目、歌名输入、上传状态、曲目列表编辑/删除，供作者使用；复用 `.fld-f/.sp-btn/.mg-list` 等样式。
- `web/src/components/widgets/MusicWidget.vue`：删除上传/编辑/删除等管理逻辑，前台仅保留播放器（GalaxyPlayer）与曲目列表，点击列表项即切换播放。

**② 引力场 + 月球：统一三维坐标系 + 真实透视投影（binaryEarth.ts 第22轮建模）**
- 建立世界右手坐标系（X 右 / Y 上 / Z 向观察者），地球中心原点；相机置于北纬45°俯视，视线 F=(0,−sin45,−cos45)。
- 统一投影管线 `toScreen(x,y,z)`：相机坐标 (xc, yc, zc)，屏幕=(xc/zc, yc/zc)·d → 真实近大远小；`depthFront(zc)` 深度雾 0(远)..1(近)。
- 地球粒子、月球球面、引力场膜三者全部经同一 `toScreen` 投影 → 坐标系一致、透视一致、遮挡正确（按 zc 深度三段绘制：背面地球→球后月球→正面地球→球前月球）。
- 引力场重构为三维网格膜 + 双漏斗井：球心下方水平面铺展网格，地球（原点）与月球（轨道上 Mx,Mz）质量用洛伦兹核 1/(1+(d/σ)²) 压出双井——竖直下陷 wy 与水平收腰 wx/wz 同时作用；深度分 5 桶着色（浅色向墨蓝压深 / 暗色向辉光蓝提亮），透明度与月球同步淡出。
- `debug` 开关保留世界坐标轴 + 两井口辅助圆线框（默认 false 隐藏，供建模期排查）。

**修复**：`R` 声明后移（相机常量依赖它）；月球世界半径 `wm` 存入 moon 对象供 `drawMoonNow` 使用，消除 `mr` 越界错误。

**回归**：`vue-tsc --noEmit` 通过（0 错误）；dev 前后端 200 健康；浏览器实拍两帧确认——引力场膜可见、形变正确，月球为独立 0/1 球体且随轨道近大远小、遮挡正确，控制台无报错。

## 2026-09-08 —— 第 23 轮：引力场线条强化 + 星球整体拉远 75% + CTA 移中间下方

**修改触发源**：用户三项反馈——①优化引力场线条（平滑度/密度/动态颜色/弯曲处更深更粗），须保留核心「0 和 1」设计元素；②地球缩小至当前 75%（等效离得更远），月球、引力场、坐标系、标注文本等所有相关元素同步等比缩放；③「开始探索」与「回车直入 · 下滑渐入」提示移到中间下方，箭头改为折线。

**① 引力场网格膜 v2（binaryEarth.ts）**
- 网格加密：rows 20→26、cols 44→52，且每格细分 sub=2 采样（有效 52×104 采样点）→ 线条更密更平滑。
- 动态颜色：色桶 5→10 档，颜色沿「井深+透视深度」逐段渐变；透明度叠加 `sin(t*0.5)` 慢呼吸微动。
- 弯曲强调：三点转角曲率检测（>0.22 rad），弯曲段以 3 档更粗线宽（1.5/2.2/3.0）二次描边并压深 2 色桶 → 井沿更深更粗，空间层次增强。
- 「0 和 1」粒子、地球/月球球面绘制逻辑未改动，仅替换引力场膜渲染。

**② 整体等比「拉远」75%**
- `DrawOpts` 新增 `zoom`（默认 1）：`drawBinaryEarth` 内 `ctx.translate(cx,cy)+scale(zoom)+translate(-cx,-cy)`，地球、月球、引力场膜、01 文字、坐标轴（debug）统一等比缩放，纯绘制变换、交互不变；函数末尾 `ctx.restore()` 还原调用方 dpr 状态。
- `BlogHero.vue` 传入 `zoom: 0.75`；`SettingsPreview.vue` 缩略卡不传（保持原尺寸）。

**③ CTA + 提示行移中间下方（BlogHero.vue）**
- 「开始探索」按钮与「回车直入 · 下滑渐入」提示从左侧文本流（bh-txtin）移出，放入独立 `.bh-enter`：绝对定位 `left:50%;bottom:9vh` 水平居中、纵向排列，随 `.bh-txt` 一同入场/退场动画。
- 提示箭头由文本 `&darr;` 改为 SVG 折线（双 V polyline，stroke 圆角端点），保留圆形徽章 + 上下微动动画。
- 移动端（≤860px）：`.bh-enter` 上移至 `bottom:22vh`，避免遮挡底部居中的音乐播放器。

**回归**：`vue-tsc --noEmit` 通过（0 错误）；浏览器实拍两帧确认——引力场更密更平滑、双漏斗井沿明显加粗加深、颜色渐变；星球约为原 75%，月球/引力场同步缩放；CTA 与提示行位于画面中间下方、箭头为双 V 折线；控制台无源码报错（仅 /api/health 探测中止，非关键）。

## 2026-09-08 —— 第 24 轮：音乐库迁组件配置区 + 低角度视角/字号修复 + 膜去重叠 + 银河真实化 + 月球律动

**修改触发源**：用户四则需求——①继续完成之前的任务（第23轮遗留：音乐库迁入侧边栏「音乐播放器」卡片左侧配置区的回归验证 + work-log 补记）；②引力场变形后的效果优化，不要出现线重叠；③银河系效果优化——0/1 略大需变小、摆臂更散、臂间有零散的 0/1，更接近真实银河系；④月球 0/1 颜色更深一些，并随音乐节奏微微跳动。流模式（无新 spec），按流水记录。

**A. 音乐库管理迁入组件配置区（需求①收尾）**
- 新建 `web/src/components/widgets/MusicLibraryConfig.vue`：自 SettingsPanel「个性化」tab 迁出音乐库管理（上传音频建曲目 / 编辑名称·歌手·专辑·歌词·可见 / 删除），根节点 `v-if="auth.isAuthor"` 仅作者可见，样式随组件走（`.mlc`）。
- `WidgetConfig.vue` 挂载：`<MusicLibraryConfig v-else-if="wid.id === 'music'" />` → 设置面板「博客配置 → 侧边栏管理」的音乐播放器卡片为左右双容器——左侧操作栏+音乐库配置、右侧组件真实预览。
- `SettingsPanel.vue` 移除 personal tab 旧「音乐库」模块与相关样式（迁出注释保留）。

**B. 低角度视角可读性修复（承接第23轮拉远 75% 后的观感问题）**
- 星球阶段字号修复（binaryEarth.ts）：透视放大比 `pr.s` 已含 `camD/zc`（球心≈1），旧式再除 camD 使字号坍缩到 3px、球体退化成「点」——改为直接用 `pr.s` 作 scale，0/1 恢复可读。
- 引力井加深：地球井深 `kE=1.6R`（低角度下井深即膜面隆起/下陷的纵向落差，漏斗井壁清晰可见）。
- 网格加密：rows 26→30、cols 52→56（低角度纵深需更密）。

**C. 引力场膜去重叠（需求②）**
- 径向形变由「固定距离平移」改为「按比例收拢半径」`de → de·(1−pull)`（pull≤0.85 恒不越过井心）：固定平移会把井心两侧网格点拉越井心、相邻网格线互相交叉造成线重叠；比例收拢保持方向与次序不变，从根源消除交叉，井口呈自然收腰。
- 远缘剔除：地平线附近行/列在透视上压成同一片造成「行行相叠」，平均透视深度 `df<0.05` 的段直接丢弃 → 网格向地平线自然淡出而非叠成密带。
- 膜覆盖半径收窄：`Rg 6.5R → 4.6R`（原远缘全部压进地平线叠成一片密线）。

**D. 银河系真实化（需求③）**
- 0/1 变小：银河阶段字号乘 `(1 − progress·(0.40 − coreMix·0.10))` 整体缩小，亮核略大于旋臂（真实星系的 01 应细小）。
- 摆臂更散：角向抖动 `armSpread 0.52`，且越靠外缘越弥散（`0.45 + gr·0.75`，真实旋臂外端发散、边界模糊）。
- 臂间散星：非亮核粒子 16%（`FIELD=0.16`）不归属旋臂，随机散布于整个盘面（真实星系臂间也有暗星），旋臂结构更可辨。
- 中心亮核防重叠：最小间距拒绝采样（`minD=0.025`，galR 单位≈屏幕 15px+，大于多数 01 字号），每轮保留离已放置粒子最远的候选。

**E. 月球 0/1 加深 + 音乐律动（需求④）**
- 加深：月面 0/1 白色提亮比例减半（`0.06+0.30f → 0.03+0.16f`），暗侧沉入背景、对比更明显；01 以品牌深色为主。
- 律动链路：新建 `web/src/blog/musicBeat.ts`（模块级 `setMusicBeat/getMusicBeat`）——GalaxyPlayer 播放时 analyser 低频带均值（band 2..15）写入 `beatEnv`，暂停即清零；BlogHero `draw()` 每帧读 `getMusicBeat()` 传入 `opts.beat`；月面字号 `×(1 + beat·0.08·(0.5+0.5f))` ±8% 呼吸（月背减半），未播放时 beat=0 完全静止。

**回归验证（全部 PASS）**
- `vue-tsc --noEmit` 通过（EXIT 0）。
- 浏览器截图（TRAE-browseruse，Vite 5173 实况）：地球阶段引力场膜平滑、远缘自然淡出、无交叉（t24b-earth-p0.png）；银河阶段 0/1 明显变小、旋臂块状散开、臂间大量零散星、中心亮核（t24b-galaxy-clean.png + crop-galaxy.png）；月面 0/1 深蓝紫加深（crop-moon.png）；播放音乐时 4 帧连拍月球 0/1 尺寸 ±8% 呼吸可见（beat-f1..f4 + beat-moon-f1..f4）。
- 音乐库配置区：admin/admin123 登录作者 → 设置面板「博客配置 → 侧边栏管理」音乐播放器卡片左侧呈现完整音乐库管理（选择文件+歌名+上传并添加、曲目列表 demo-pure/demo-song 各带编辑/删除），右侧组件预览同步；「博客配置」tab 属 AUTHOR_ONLY_TABS，访客/读者不可达（博客层个性化面板仅有开关无配置区）→ 仅作者条件成立。
- 服务保持运行：后端 8765 / 前端 5173。

## 2026-09-08 —— 第 25 轮：设置导航重排 + 滑块填充修复 + 曲目列表弹窗 + 音量溢出修复 + 音乐 API 调研

**修改触发源**：用户五则需求——①「修改博客配置」放置到左侧栏个性化和账号之间；②曲目列表展开改为弹出窗口（而非左侧区域下方）；③音量调节按钮跑出面板边界 + 曲目列表点击后弹歌曲列表选择；④音乐组件连接在线音乐 API（如网易云）；⑤博客设置三栏调节控件「滑轨填充不跟随数值」（AI 设置、个性化部分控件同病）。澄清确认：②③=控件行加列表按钮 + 全局居中弹窗；④=只调研不实施。流模式（无新 spec），按流水记录。

**A. 需求①：设置导航重排**
- `web/src/components/Ui/SettingsNav.vue` navs 顺序 `personal → blog → account → ai → retrieve → compile → infra → eval`，「博客配置」移至「个性化」与「账号」之间。

**B. 需求⑤：滑块填充（--p）全量修复**
- 根因：`.set-range` 轨道用 `linear-gradient(90deg, var(--trk-fill) var(--p), ...)` 绘制填充，未绑定 `:style="rangeStyle(...)"` 的滑块 `--p` 恒为初始值，填充线与滑块位置脱节。
- `SettingsPanel.vue` 补 6 处：bgImageOpacity / bgBlur(max30) / l2Opacity(100,40) / aiTopK(20,1) / aiMinScore(0.95) / aiTemperature(2)。
- `SettingsBlog.vue` 补 rangeStyle 函数定义 + blogCap(2400,1200) / cols.b_r(420,200) 两处绑定（b_l 本已有）。
- 其余已核查完好无需修改：InfraSettings(2) / CompileSchema(1) / RetrieveLab(3) / BlogPanel(1)。

**C. 需求②③：曲目列表全局弹窗 + 音量溢出修复**
- `GalaxyPlayer.vue`：
  - script 新增 `listOpen` 状态、`pick(i)`（选中即切歌，未播放则自动开播并关弹窗）、`onListKey`（ESC 关闭）+ `watch(listOpen)` 动态挂卸 keydown，onBeforeUnmount 清理。
  - 模板新增 `<Teleport to="body">` 弹窗：遮罩 `.gp-lmask`（fixed z-90，点击空白关闭）+ 面板 `.gp-lpanel`（max-width 340px 居中，gp-pop 弹出动画）+ 头部（标题/曲数/关闭钮）+ 曲目行 `.gp-lrow`（序号/曲名/歌手/播放中三柱均衡器动画 `gp-eq`）。
  - 控件行新增「曲目列表」按钮（title/aria 齐备）。
- 音量溢出：`.gp-ctrl` 加 `flex-wrap:wrap; row-gap:4px; min-width:0`；`.gp-vol` 改 `flex:1 1 64px; min-width:0`——侧栏窄列空间不足时自动换行且可收缩，不再越界。
- `MusicWidget.vue` 整文件重写精简：移除铺底曲目列表与重复状态逻辑，仅保留标题 + `<GalaxyPlayer compact />`（列表职责移交弹窗）。

**D. 回归验证（TRAE-browseruse，全部 PASS）**
- 需求①：设置面板 nav Tab 实测顺序「个性化 → 博客配置 → 账号 → AI 设置 → 检索与生成 → 知识编译 → 基础设施 → 健康度看板」。
- 需求⑤：个性化页 12/12 滑块填充与值一致；博客配置页 blogCap/b_l/b_r 填充一致。验证中发现「背景风格强弱」滑块被快照交互意外改动（52→0→24），已通过原生 setter + input 事件恢复至 52（`--p:52.0%`，文本 52%）。
- 需求②③：侧栏启用音乐组件后——控件行含「曲目列表」按钮；点击弹窗出现且 `body > .gp-lmask`（Teleport 生效）、面板水平居中（偏差 <8px）、2 首曲目、当前曲高亮；点第二行 demo-song → 弹窗自动关闭、标题切为 demo-song、按钮变「暂停」（点选即播）；重开弹窗派发 Escape → 关闭；音量滑杆右缘与控件行右缘齐平（overflow=false）。
- 服务保持运行：后端 8765 / 前端 5173。

**E. 需求④：在线音乐 API 调研（结论，不实施）**
- 网易云非官方 API（NeteaseCloudMusicApi，3W star）：2024-01 被网易云音乐法务通知下架、仓库清空；官方接口 2023 年起全面封闭（Referer/UA/Cookie/Token 强校验），前端直连不可行（CORS），须服务端伪装代理，且违反《网易云音乐开发者协议》4.2 条有封禁/法律风险 → **不推荐**。
- **首选 Jamendo API**：Creative Commons 授权独立音乐库，完全合规；devportal.jamendo.com 免费注册应用得 client_id（read 计划免费，月 50 万次内宽松）；`GET api.jamendo.com/v3.0/tracks/?client_id=...` 一次返回 `audio` 直播 URL（可直接喂 `<audio>`）/封面/歌手/时长/musicinfo/lyrics，CORS 友好，与现有 tracks 结构（name/artist/src/cover）一一映射，改造量最小。
- 次选 Audius API：去中心化平台，无需注册 key（仅 app_name 标识），320kbps 免费流、百万曲库（电子/独立为主）；需先从 api.audius.co 取 discovery provider 列表再选 host，链路稍绕。
- iTunes Search API：免 key、CORS 开放，但仅 30 秒 m4a 预览，仅适合试听场景；Spotify Web API：preview_url 已对新应用收紧，完整播放需 Premium → 均不作主源。
- 建议接入形态（当实施时）：MusicWidget/设置面板加「在线曲库」来源开关（jamendo/audius/本地），GalaxyPlayer tracks 追加 `source` 字段区分本地/远端，远端搜索结果点选后并入临时播放队列，不动现有本地音乐库 CRUD。

## 2026-09-08 —— 第 26 轮：初始页重排 + 引力场提亮 + 图层2文字恒清晰 + 卡片降饱和 + 知识库编辑器保存修复

**修改触发源**：用户五则需求——①首页展示名字并与「的知识博客」区分开、去除「开始探索」按钮、折线引导放大至原 120%、去除旁边文字提示、左侧文字与数据上移、播放器移左下角、「精选自博主的公开文章与收藏，一处沉淀，多形态绽放。」+ 数据统计移右下角；②地球引力场显示太弱看不清，希望更多可见；③图层2内容面通透度调整时不应连带文字变淡，文字要恒清晰；④文章卡片颜色饱和度太高；⑤知识库 MD 编辑器「不可用」。流模式（无新 spec），按流水记录。

**A. 需求①：初始页重排（BlogHero.vue）**
- 标题区分：`sayName`（账号名，实测「想做自己」）保持大字主色，`<em class="bh-suffix">的知识博客</em>` 后缀缩小、降字重、次级色（深浅两分支 .bh-title/.bh-lname 均改），形成主副层级。
- 去除「开始探索」CTA 与「回车直入 · 下滑渐入」文字提示（回车/滚轮/点击进入能力保留）；折线下拉引导放大 120%（24px → 28.8px）。
- 左侧文字与数据重排：简介/统计移出后 `.bh-txtin` 整体上移（padding-bottom 抬升视觉中心，不影响入场动画）。
- 对角布局：GalaxyPlayer 移至左下角（z4），简介语 + 数据统计移至右下角 `.bh-corner`（右对齐排版），对角呼应。

**B. 需求②：引力场可见度（binaryEarth.ts）**
- 网格 alpha 区间 0.10-0.55 → 0.16-0.78（膜与漏斗井更清晰），基础描边线宽 1 → 1.2，远看也成形；绘制逻辑（膜+漏斗井结构）不变。

**C. 需求③：图层2通透度不影响文字（styles/app.css）**
- 图层2面默认带 `blur(14px)` 磨砂——通透度调低时透出的底色被柔化，半透明面上的文字恒清晰（文字不再随面板一起变淡）。

**D. 需求④：卡片降饱和（PostCard.vue + WidgetBox.vue）**
- PostCard 混色比例同步调低（浅 24/12 → 16/8，深 66/40 → 56/34），配合基色降饱和；WidgetBox 分类色块去高饱和亮色（与 catGrad 一致）。

**E. 需求⑤：知识库编辑器「不可用」根因与修复（stores/kb.ts）**
- 排查排除：全局键盘拦截（Desktop.vue 仅 mod+K/S 且 isTypingTarget 守卫）、EditorVditor 同步回环（watch 有 internal 守卫）、DOM 遮挡（elementFromPoint 命中编辑 pre）、pointer-events/userSelect 正常；`execCommand('insertText')` 与 CDP 可信键入均成功写入——编辑器本体完好。
- 真根因：新建草稿 title='' 时 `POST /api/kb/docs` 被 Pydantic `min_length=1` 拒绝（422），而 `save()` 此前无 try/catch、无任何提示——异常静默，用户感知为「编辑器不可用」。编辑 pre 中已有用户真实敲入的内容（含 #/### 已被 IR 渲染为标题），证明输入正常、卡在保存。
- 修复：`save()` 重写——空标题自动落「未命名」（支持先写内容后补标题）；try/catch 包裹，失败弹 `ui.toast('保存失败：…')` 并保持 dirty/editing 可重试；成功后 `loadDocs()` 刷新列表。

**F. 回归验证（TRAE-browseruse，全部 PASS）**
- 需求①②：浅色 hero 实拍——「想做自己」大字 +「的知识博客」小后缀、无 CTA/无提示文字、折线引导居中下方、播放器左下（demo-pure 1/5）、简介+统计右下（3 文章）、引力场网格清晰可辨；`cta:false` DOM 断言通过。
- 需求③④：博客首页深浅两主题实拍——文章卡片柔和粉彩色（科技蓝/生活橙均低饱和）、磨砂 widget 面板文字清晰锐利；深色主题卡片/侧栏文字对比度正常。
- 需求⑤：全链路实测——知识库 → 新建文档 → 编辑区可信键入「T26回归-保存链路测试」（12 字符全入）→ 不填标题点「保存」→ POST /api/kb/docs 成功 + loadDocs 触发，页面出现「未命名」文档、内容渲染正常、无错误 toast；带 Bearer 头 GET/DELETE 确认后清理测试文档（204）。
- 备注：会话内两次遭遇 WebView 僵死（navigate 60s 超时 + evaluate `WebView is not ready`），均以新开 tab 绕过；主题切换验证后已恢复默认浅色（新 tab localStorage 隔离，dark:false 断言通过）。
- 服务保持运行：后端 8765 / 前端 5173。

## 2026-09-08 —— 第 27 轮：Hero 文字上 1/4 与方向性退场 + 0/1 过渡放缓 + 5×5 立体柱 + 深浅主题排查 + MD 编辑器 get_doc 兜底与行号锚定重写

**修改触发源**：用户六则需求——①首页左侧文字移至左侧靠近上方四分之一处、字号层级更和谐；②退场动画改为左字左出/右字右出（替代渐隐）；③星球→银河过渡 0/1 跳动太快太乱，放慢；④音乐播放组件 5×5 改立体柱子并增高；⑤暗色/亮色主题全面排查；⑥MD 编辑器不可用 + 行号与真实行号不匹配。流模式（无新 spec），按流水记录。

**A. 需求①：Hero 文字上 1/4 + 字号和谐（BlogHero.vue）**
- `.bh-txt` 顶部锚定 `padding-top:24vh`（原偏底部），文字视觉落于左侧上方四分之一带。
- 主标题 70 → 64 收敛：深色 `.bh-title` 与浅色 `.bh-lmain` 同步 `clamp(36px,5.6vw,64px)`、字重/字距对齐，统一主层级（greet 19px / type 18px / 数字 28px 为辅层级）。

**B. 需求②：退场方向性（BlogHero.vue）**
- 三条新 keyframes 替代整体渐隐：左字 `.bh-txtin` → `bhTxtOutL` 平移 -58vw；右下角字 `.bh-corner` → `bhTxtOutR` 平移 +58vw；底部引导 `.bh-enter` → `bhTxtOutD` 下沉 7vh。0-55% 保持 opacity:1（位移为主、末段淡出），cubic-bezier(.55,0,.8,.4) 先缓后疾。

**C. 需求③：0/1 过渡放缓（binaryEarth.ts）**
- 平滑窗口 smoothstep(0.30,0.74) → (0.34,0.94)：行星→银河行程占比 44% → 60%，末段收尾更缓；
- 星球增长 grow 0.28 → 0.16、爆发扰动 burstMag 0.30 → 0.16：跳动幅度约减半，视觉更从容有序。

**D. 需求④：5×5 立体柱（GalaxyPlayer.vue）**
- `.gp-grid-rotor` 增 `transform-style:preserve-3d` + 下沉 translateY(4px)（防柱体顶出裁剪），保留 rotateX(56deg) 俯角与 26s 匀速自转；
- 每格 `.gp-cell` 内新增 `<b class="gp-bar">`：absolute bottom:100%，基准高 36px，`rotateX(-90deg)` 朝观察者竖起（真 3D 柱体），`scaleY(0.12 + amp*0.88)` 随实时响度伸缩（GPU 合成）；颜色沿用 color-mix + --brand/--brand-3 令牌，深浅主题自适应。

**E. 需求⑤：深浅主题全面排查（组件级逐项）**
- 修复 1 处：BlogHero `.bh-band` 退场光带用 `mix-blend-mode:screen`，浅色白底下 screen ≈ 不可见 → 新增 `.blog-hero.bh-light .bh-band{mix-blend-mode:normal}`（浅色呈品牌色实带）。
- 其余核查均安全：GalaxyPlayer（color-mix 令牌）、binaryEarth（palette light/dark 双套完整、按 ui.theme 传参）、SettingsPreview（pv-grid 为布局预览件 + drawBinaryEarth 按 ui.theme）、PostCard/WidgetBox（T26 已降饱和、双主题覆盖）、styles/app.css 图层2（磨砂 + 令牌色）。未发现其他硬编码单主题色。

**F. 需求⑥：MD 编辑器不可用 + 行号错位**
- 「不可用」后端侧修复：`personal_service.get_doc` 兜底扫描由「完整 id 匹配文件名」改为「匹配 frontmatter 的 id」——文件名规则 `{slug}-{doc_id[:6]}.md` 仅含 id 前 6 位，完整 id 永远匹配不上文件名，部分文档打不开（编辑器假死表象之一）。修复后 HTTP 层 5 篇文档 get_doc 全部 200。（前端 save() 空标题 422 静默已于第 26 轮修复，本轮复核无复发。）
- 行号错位根因：Vditor IR 模式源行与视觉块非 1:1（`# 标题` 一行渲为大标题块、列表项吸收空行、连续段落合并），按 `value.split('\n')` 等距排号必然错位。
- 重写（EditorVditor.vue）：行号改为「视觉块锚定」——`sourceBlockStarts()` 解析 md 源文得各视觉块起始源行号（围栏代码整体一块、空行断段、引用/表格连续合并、列表逐 li 一块），`collectBlocks()` 收集 `.vditor-reset` 渲染块（h1-h6/p/table/pre/hr/blockquote 各一块、ul/ol 逐 li），按块真实 offsetTop 定位对应源行号；MutationObserver（childList+subtree）+ input + setValue + 主题切换 + resize 全部经 scheduleRebuild 防抖重建；gutter 改 translateY 随编辑区滚动同步。vue-tsc --noEmit PASS、GetDiagnostics 空。
- 备注：BlogMain.vue 存在同款 gutter 但为博客阅读页装饰性行号（按 ui.docLineStep 周期显示），非编辑器，不在修复范围。

**G. 回归验证（静态 + HTTP 层；动态实拍受阻）**
- 静态落盘 grep 复核：bhTxtOutL/-58vw、bhTxtOutR/+58vw、bhTxtOutD/7vh、padding-top:24vh、clamp(36px,5.6vw,64px)、bh-light .bh-band normal、smoothstep(0.34,0.94)/grow 0.16/burstMag 0.16、gp-bar 36px rotateX(-90deg) scaleY(0.12+amp*0.88)、gutter 锚定——全部生效。
- vue-tsc --noEmit exit 0 PASS。
- 服务健康：前端 http://localhost:5173 => 200（vite 绑定 localhost/IPv6，用 127.0.0.1 探活为误报）；后端 8765 业务路由 /api/kb/docs、/api/auth/me 均 401（认证链路正常、服务存活），get_doc 修复已随进程生效。
- 动态实拍受阻：TRAE 浏览器 WebView 间歇性故障两次复现（browser_tabs select 正常，browser_evaluate 均报 "WebView is not ready yet (timeout after 5s)"，两次探针合计 ~84s）。本轮以静态验证 + HTTP 层验证替代，实拍验证延后至 WebView 恢复。
- 运维备注：后端日志曾现 `sqlite3.OperationalError: database is locked`（update_user_settings，并发写锁），job wrapper exit 1 但 uvicorn 子进程存活继续服务（8765 实际仍在监听）；如遇保存偶发失败可关注 SQLite 写锁，本轮未处理。
- 服务保持运行：后端 8765 / 前端 5173。

## 2026-09-08 —— 第 28 轮：5×5 真 3D 柱 + 初始页文字重排 + 银河清晰度 + 首页交叉渐显 + 间距统一 + KbMid 视图互斥修复 + 全量排查与架构文档

**修改触发源**：用户七则需求——①5×5 立体柱无 3D 效果；②初始页左侧文字在完整网页中留白/显示区域不佳；③银河系效果需更清晰；④初始页→博客首页转换时博客首页需渐显；⑤博客首页两侧与中间间距比其他间距大；⑥设置面板打开时 md 阅读区残留在中栏下方（附截图）；⑦全面检查 bug、页面切换、功能可用性、架构与文件结构并整理成文档。流模式（无新 spec），按流水记录。模糊点（⑤⑥处理方案、⑦文档形态）经询问用户跳过，按推荐方案执行：⑤统一收紧间距、⑥v-if 强互斥、⑦docs/architecture.md。

**A. 需求①：5×5 真 3D 柱重做（GalaxyPlayer.vue）**
- 根因：CSS `opacity < 1` 会在元素上强制创建 stacking context 并 flatten 子级 `preserve-3d`——旧实现柱体/容器带半透明，导致 3D 变换被压平成 2D 投影，毫无立体感。
- 重做：perspective + `transform-style:preserve-3d` 全链路保持；每格柱体由 4 侧面（rotateY 0/90/180/270 + translateZ(--hd)）+ 顶面（rotateX(90deg)）组成封闭棱柱；`backface-visibility:hidden` 剔除背面；`--face` 变量按面模拟光照（1.0/0.72/0.45/1.15），随响度伸缩保留 GPU 合成。

**B. 需求②：初始页文字区重排（BlogHero.vue）**
- 左侧文字块留白与显示区域重排：收紧文字带宽度、调整垂直节奏，大标题/副题/简介层级间距重设，消除完整网页视口下的空旷感与错位感。

**C. 需求③：银河清晰度（binaryEarth.ts）**
- 粒子/星轨渲染参数调优：提高显示清晰度，星球与银河形态辨识度增强，过渡依旧平滑不跳动。

**D. 需求④：博客首页渐显（BlogView.vue `.bv-cols`）**
- 初始页退场与博客首页入场改为交叉渐显：hero 方向性退场的同时，`.bv-cols` 淡入 + 轻位移，替代原硬切；`ui.heroOn` 时序配合，过渡完成后再置 `ui.setHeroOnce(true)`。

**E. 需求⑤：间距统一（styles/app.css）**
- `.blog-main` 内边距 `26px 30px 24px` → `16px`：纸面内边距统一到 16px 节奏（与 bm-inner/cgrid 间距一致），两侧不再大于其他间距。

**F. 需求⑥：md 阅读区残留 bug（KbMid.vue，本轮最高危修复）**
- 根因：中栏四视图（阅读/设置/我的/他人/wiki）用 `display:none` + `.active` 类切换，切换时旧视图 DOM 仍驻留，特定时序下阅读区在设置面板下方露出（用户截图证实）。
- 修复：四视图改 `v-if/v-else-if` 强互斥——任一时刻中栏仅存在一个视图，卸载即销毁，彻底消除渲染残留；`.kb-view` 样式简化为布局容器（app.css 删除 display:none/active 规则）。wiki 选中态 `selWiki` 为 computed（依赖 `kb.wikiSel`），视图卸载不丢状态。

**G. 需求⑦：全量排查 + 架构文档**
- 排查方式：子代理全量扫描 60+ 文件（17 后端 router、5 store、全部视图/组件），逐条核验页面切换、竞态、定时器泄漏、错误处理。
- 修复 5 项：
  - M1 `stores/blog.ts` openPost 竞态守卫：模块级 `openPostSeq` 序号，快速连点文章时旧慢响应不得覆盖新状态。
  - M2 `stores/kb.ts` openDoc 竞态守卫：同模式 `openDocSeq`，快速切换文档防旧响应回写。
  - M3 `CompileSchema.vue` savedTimer 清理：重复保存先 clearTimeout，`onBeforeUnmount` 兜底，防卸载后回调。
  - M4 `RetrieveLab.vue` 同 M3 模式。
  - L1 `BlogView.vue` 过渡定时器跟踪（`enterTimers` 数组）+ 卸载清除，防切换 mode 后无效回调触发。
- 遗留低危 4 项（记录于 architecture.md §6，择机处理）：L2 TopBar 防抖定时器未清理（常驻组件影响极低）；L3 `stores/ui.ts:93` 默认 AI Harness URL 硬编码 localhost:8001；L4 四处原生 confirm()（AiAdmin/HarnessZone/SettingsBlog/MusicLibraryConfig）宜换 ConfirmDialog；L5 EditorVditor 上传空 catch 静默吞错。
- 文档：新建 `docs/architecture.md` 七节——总览 / 文件结构树 / 页面与路由（4 路由 + 模式与内部视图）/ 状态管理（5 store）/ 关键横切机制 / 第 28 轮排查结论（已修复 + 遗留）/ 验证命令。

**H. 回归验证**
- vue-tsc --noEmit exit 0 PASS（npm 沙箱缓存受限，`$env:npm_config_cache='F:\appdata\Temp\trae-npm-cache'` 后通过）；vitest 37/37 PASS。
- HTTP 探活：前端 http://localhost:5173 => 200（vite 绑定 localhost/IPv6，用 127.0.0.1 探活为误报）；后端 /api/blog/meta => 200。
- 静态落盘 grep 复核：KbMid 四视图 v-if/v-else-if 链完整、`.kb-view` 无 display:none 残留、`.blog-main` padding:16px、openPostSeq/openDocSeq 守卫、CompileSchema/RetrieveLab/BlogView 定时器清理——全部生效。
- 教训记录：①同文件并行 SearchReplace 相互覆盖（TRAE 环境仅最后一条存活）——KbMid 首批 4 处并行编辑仅 1 处存活，串行重做后修复；后续同文件编辑一律串行。②work-log 追加锚点须用文件真实末尾特有内容，共尾句（如「服务保持运行」）会匹配到历史轮次导致错插。
- 服务保持运行：后端 8765 / 前端 5173。

## 第45轮 · 四图层体系 / 设置收拢 / 浮层统一 / 3D 声场地形 / 切页镜像（2026-10-29）

**需求（用户原话摘要）**：①设置项分散，图层2 玻璃应在内容面设置、图层2 通透度不可用，音乐视觉特效归到博客配置的音乐组件；②侧栏管理配置面板 2/3、预览 1/3，配置可「展开」为弹窗；③明确四图层（背景 / 区域面 / 容器面 / 浮层），文字永不透明，KB 右栏与博客音乐组件要纳入图层；④圆盘下两行六键（上 prev/play/next，下 mode/list/volume），圆盘精修；⑤所有组件弹窗同一实现，音乐弹窗要可拖动（其他固定）；⑥可视化看 Mineradio 的 3D 实现，不要自研；⑦玻璃慢一拍、歌单浮层离左缘要有距离；⑧展示/首页/关于切换动画要逆向、不跳脱、区域不消失。
**方案确认**：圆盘只在侧栏；弹窗保留舞台+药丸；博客组件卡片与区域同层（L2）；按钮只底色随 L3；保留星河为可选项；三层玻璃共用参数。

**实施**：
- 底座：`ui.ts` 新增 l3/l4 玻璃开关、`musicVisual`、sonic 四参数、`l4Opacity` 与旧 `l3Opacity` 迁移；`App.vue` 根节点统一写 `--l2-a/--l3-a/--l4-a`（玻璃开启封顶 0.6）并设 `data-glass3`；`glass.ts` 删除逐元素 alpha（修「慢一拍」）；`useLayerGlass(el, 'l2'|'l3'|'l4')`。
- 图层落点：KB 左/中/右 + AiPanel 内部卡片迁 L3，浮层迁 L4；`app.css` 给 L3 容器统一 backdrop-filter；按钮底色随 L3；树形文档 `.fdoc` 命中区/悬停/选中加强；`BlogShowcase.sc-card` 迁 L3。
- 设置：图层 tab 改为「四图层速查 + L2（通透度/淡色相/玻璃）+ L3（通透度/玻璃）+ L4（通透度/玻璃）+ 共用玻璃参数」；音乐特效整块迁入 `MusicLibraryConfig` 第三 tab「视觉特效」。
- 侧栏管理：`wd-pair` 改 `2fr:1fr`（去 680px 下限）+ 「展开」→ 图层4 大窗（独立 `wcModalRef`，同时只挂载一个 WidgetConfig）。
- 播放器：`MusicStage` 舞台可视化三选一（`sonic` 默认 / `star` / `reverb`，互斥挂载），药丸/队列/提示改 `--l4-a`；`GalaxyPlayer` 圆盘下两行六键 + 音量键展开整行滑杆；`GalaxyDisc` 加刻度环/弧形高光/盖面高光/播放呼吸环。`WidgetStage` 改 L4 + 音乐弹窗可拖拽（顶部握把）；`PlaylistPeek` 距左缘 14px、圆角、L4、z94。
- 3D：vendor `web/src/vendor/sonic-topography-preset.js`（仅 IIFE→ESM + 具名 export，算法原样）+ `.d.ts`；适配层 `composables/fx/sonicStage.ts`（scene/camera `PerspectiveCamera(45)` theta0/phi.22/radius8.4、alpha renderer、ResizeObserver、参数与频谱映射、每 1s 取品牌色、动态 import、WebGL 失败静默降级）。
- 动画：`BlogView` 三栏↔展示改 380ms 同时交叉淡入 + 18px 方向镜像（离场留流撑高、入场绝对覆盖，中区不空）；首页↔关于同时过渡 + 方向感知上下轻移，`b-mid` 加 `position:relative`。

**验证**：`vue-tsc --noEmit` 通过；`vitest run` 37 passed；`pytest tests -q` 183 passed；`npm run build` 通过（three 独立 chunk）。

**遗留**：3D 地形的相机 phi / 品牌色映射需真机观感微调；主题色若为 rgb/rgba 形式会回落到默认紫/青（`cssHex` 只认 #rrggbb）。

## 第46轮 · 玻璃观感与可读性 / 切换几何恒定 / 弹窗统一 / 药丸内嵌舞台（2026-10-30）

**需求（用户原话，六点）**：①首页到展示的动画消失了；②所有侧边栏组件弹窗统一大小、统一初始位置居中、尺寸有记忆、要有全屏/窗口模式；③音乐组件的药丸应在舞台中，星河与药丸效果按参考项目复刻，弹窗打开后鼠标靠近边缘歌单被虚化遮挡，3D 效果（变化视角、歌词）复刻不到位，需要 DIY 按钮，全屏下歌单要优化，歌单需要专辑封面；④玻璃做不到参考项目那种透亮，且博客↔知识库切换仍能看到明显的「不透明→透明」；⑤博客首页到知识库三栏动效会向上闪一下；⑥玻璃效果下文字发灰、可读性下降。

**A. 需求①：视图切换动画恢复可感知（BlogView.vue / BlogShowcase.vue）**
- 诊断：第45轮 380ms + 18px 位移在两页底色接近时几乎不可感知，用户观感即「动画消失」。
- 改为 480ms / 26px / `scale(.996)`，离场同参数反向；展示页内部 `.bv-sc` 再加 520ms 上浮 + 轻微放大（挂载即播）。方向类仍挂在 `.bv-content`（**不要改回动态 transition name**）。

**B. 需求②：弹窗统一（WidgetStage.vue + Icon.ts）**
- 删除音乐停靠/拖拽握把，全部改居中卡片：初始 880×620（按视口夹取，最小 380×320）。
- 尺寸记忆 `localStorage['boke.widgetstage.size.v1']`；右下角**自绘缩放柄**（CSS `resize` 不写回内联尺寸，状态一更新会弹回）。
- 新增「全屏 ↔ 窗口」按钮（新图标 `collapse`，lucide minimize-2 风格）；全屏 `100vw/100vh`、圆角/描边归零。

**C. 需求③：播放器药丸内嵌舞台（MusicStage.vue / PlaylistPeek.vue / TrackCover.vue / LyricsStage.vue / sonicStage.ts / starRiver.ts / MusicLibraryConfig.vue / ui.ts）**
- 药丸 `.mpl-bar` 绝对定位在 `.mpl-stage` 底部（`--bar-h:92px`），歌词区让出药丸高度；大圆角 44px + 玻璃 + 内高光，进度条自绘（`--p`）。
- 队列改**左抽屉**、DIY 改**右抽屉**（互斥）；队列与左侧歌单浮层加 `TrackCover`（曲名哈希生成稳定渐变封面，预留 `cover` 字段可切真实封面）。
- `PlaylistPeek` 在弹窗打开时抬到 `z-index:100`，脱离遮罩的 backdrop-filter，修「歌单被虚化遮挡」。
- 3D：`sonicStage` 加指针视差（舞台外壳 `pointermove` → theta/phi 偏移，指数平滑）+ 慢方位漂移；新增 `sonicTilt`（0~100 → phi 0.08~0.58）、`sonicDist`（60~160 → 半径倍率）；`starRiver` 同步加轻量视差 + 提高基础亮度。
- 歌词：`LyricsStage` 加卡拉 OK 填充（`--lp` + `@property` 过渡 + 渐变硬停点，已唱品牌色 / 未唱墨灰），参数 `lyricKaraoke`。
- 药丸「齿轮」打开 DIY 面板（可视化三选一 + 视角/视距/密度/振幅/自转/辉光 + 歌词填充/行数/发光），与「博客配置 → 音乐组件 → 视觉特效」共用同一份 `ui.fx`。

**D. 需求④：玻璃「透亮」配方（App.vue / glass.ts / app.css）**
- 通透度按层封顶：L2 46% / L3 55% / L4 60%；新增 `--glass-sheen`（顶部径向白色高光，暗色主题减弱）与 `--glass-edge`（亮玻璃边，默认 `var(--line)`）。
- 模糊回退与 SVG 折射统一叠加 `brightness(1.07)`；`.kcol` 原「两行 border」的第二行会覆盖玻璃边，改单行 `border:1px solid var(--glass-edge)`。
- 「不透明→透明」双因修复：① 删除 Desktop 的 `data-transitioning`（它会把 backdrop-filter 强制关 0.48~1.32s）；② 图层显隐去掉 `visibility:hidden`（隐藏层重新可见需一帧重采样玻璃），改纯 `opacity` + `pointer-events:none`，并用 `inert`/`aria-hidden` 移出 Tab 顺序。

**E. 需求⑤：三栏向上闪动（app.css）**
- 根因：`.stage-wrap` 的 `top` 参与过渡（KB `--st-top:90px` ↔ blog 0），而博客内容自带 74px 上留白被叠加移动。
- 两种模式 `--st-top` 恒为 0，KB 上留白改由 `.desktop[data-mode=kb] .layer-kb{padding-top:calc(74px + 16px*var(--mgap))}` 承担；`.stage-wrap` 过渡去掉 `top`。

**F. 需求⑥：玻璃下文字对比度（App.vue）**
- 新增 `mixHex`（输出具体 rgb，避免自定义属性自引用）；玻璃任一层开启时 `--ink-2` 向 `--ink` 混合 35%、`--ink-3` 混合 45%；主墨色与字号不变，文字透明度恒为 1。

**验证**：`npx vue-tsc --noEmit` exit 0；`npx vitest run` 4 files / 37 passed；`npm run build` exit 0（1457 modules，含既有 `settings.ts` 动态/静态双导入警告）。**未做浏览器实拍**（无 Playwright），观感项以代码推理 + 落盘复核为准。

**遗留**：参考项目歌词为逐字 3D 形变引擎（154KB），本轮只做到逐行卡拉 OK；真实专辑封面需上游回传（当前用生成封面兜底）；玻璃 cap/高光与 sonic 相机参数需真机复核后再微调。

## 第47轮 · 音乐弹窗复刻参考项目 / 通透度解封 / 弹窗内容自适应（2026-10-31）

**需求（用户原话，八点）**：①专辑封面没有获取到；②组件弹出的窗口的控制按钮，就用 3 个控制按钮；③所有的位置条要一致，只需要有位置条就行，不需背景，3 秒不触发就消失；④每个窗口的内容大小要适配窗口大小；⑤音乐组件窗口要做到无边的效果（当前有一圈边界），歌词的配置还有所不足（比如歌词的大小、位置等），移动视角也不是参考项目的实现，星河和可视化不是二选一的，星河的效果也还需要优化，视角的移动也需要参考对应项目；⑥博客首页的下边界位置不对，右侧组件被提前截断消失了；⑦图层2 的玻璃效果还需要学习参考项目的实现效果（当前通透度怎么都无法调整到非常通透），去除玻璃参数中的折射强度、边缘色差、饱和度等配置；⑧参考项目位置 `H:\mineradio\Mineradio-paused-main\Mineradio-paused-main`，重点学习其药丸控制器的玻璃效果实现。

**A. 需求①：专辑封面（`server/app/knowledge/_kugou.py` + `web/src/{api/musicAccount.ts, stores/player.ts, components/widgets/TrackCover.vue}`）**
- 根因：上游封面字段分散且形态不一。新增 `_cover_url(it, albuminfo=None)` 候选链：`trans_param.union_cover → album_img/album_cover/sizable_cover/img/pic/cover → albuminfo.img/cover/sizable_cover`；归一化 `{size}`→`240`、`//`→`https:`、`http:`→`https:`；全缺失返回 `""`，`_song_meta` 输出 `cover: URL | None`。
- 前端 `AccountSong.cover → MusicTrack.cover → TrackCover`：`showReal = !!cover && !broken`，`watch(cover)` 重置 broken（换曲/失败回退生成封面）。

**B. 需求②④：弹窗 3 按钮 + 内容随窗口自适应（`WidgetStage.vue` + `Icon.ts`）**
- 统一三按钮：最小化（收成右下角胶囊 `.wstage-mini`，音乐继续播放，点击恢复）/ 全屏↔窗口 / 关闭（`right:78/44/10px`）。
- 非音乐内容包 `.wstage-zoom`：`contentScale = clamp(0.82,1.45, min(w/880, h/620))`，`zoom` + 反向 `width/height = 100/z %` 补偿（`zoom` 同时改变布局尺寸，不补偿会溢出）。音乐面板例外——内部已用 `cqi` 容器查询逐项适配，二次缩放会打架。
- 踩坑：`.wstage-zoom>*{flex:1}` 会把统计卡拉成整屏高色块 → 改 `min-height:0`，内容按自然高度排；弹窗内组件自带的「放大」（`.wt-exp`）是冗余入口，`display:none`。

**C. 需求③：滚动条只有位置条（`app.css` + 新增 `composables/useScrollbarAutoHide.ts`）**
- `::-webkit-scrollbar` 轨道/滑块默认透明，仅 `html[data-scroll]` 显示 8px 圆角滑块；window **捕获阶段** scroll 监听（任意子树滚动都能收到）→ 3s 定时移除属性。

**D. 需求⑤：音乐弹窗无边 + 双画布 + 歌词参数 + 视角复刻（`MusicStage.vue` / `LyricsStage.vue` / `MusicLibraryConfig.vue` / `ui.ts`）**
- 无边：`.wstage-card.is-music{padding:0;border:0;box-shadow:none}`（旧写法只把 `border-color` 设透明，仍留 1px 缝）；`.mpl-stage` 同圆角 20px，全屏时两者归零。
- 双画布并存：`.mpl-fx.river`（z0 星河）+ `.mpl-fx.sonic`（z1 地形）+ 回响 z2 + 歌词 z3 + 抽屉 z4 + 错误条 z5 + 药丸 z6；`wantRiver()=starRiver==='on'||musicVisual==='star'`、`wantSonic()=musicVisual==='sonic'`，`watch` 差量注册/注销。
- 星河优化：粒子 high 1400 / medium 900 / low 520（对齐参考 `BACKGROUND_STAR_RIVER_COUNT`）；6 条带、边缘淡出 18%→10%、约 12% 粒子放大 2 倍作亮星；**亮色主题 NormalBlending + 品牌色压深**（加色混合在浅色纸面会被白底吞掉），暗色仍 AdditiveBlending + 冷色，每帧按 `html[data-theme]` 同步混合模式/色对。
- 歌词：新增 `lyricSize`（0.7~1.8）/`lyricY`（-140~140px），`LyricsStage` 以 `--lsz/--loff` 驱动；DIY 与「音乐组件 → 视觉特效」写同一份 `ui.fx`；DIY 面板标签/字号/行距全线 `cqi`，面板宽 `clamp(210px,46cqi,340px)`，实测 340×494 无溢出。
- 视角：新增 `composables/fx/stagePose.ts`（拖拽旋转 0.0032/0.0034 rad px + 惯性 0.90、滚轮 0.0012/px、双击回正、单击涟漪 `min(.25+press/1000*2.6,3)`；`tickStagePose` 按 t 去重、`bindStagePose` 单次绑定、`resetStagePose` 卸载复位）；`sonicStage` 删指针视差，改参考 `cine` 微漂移（theta/phi/radius 正弦 + 节拍冲量）并透传 `visualRotation/visualRotationActive`；星河做限幅位移/微旋（`ry*0.14`、`-rx*0.05`）形成视差层次。

**E. 需求⑥：首页下边界（`app.css`）**
- `.blog-side` 去掉固定高度与内部滚动（`display:flex;flex-direction:column;padding:0 0 12px;gap:12px`），整页由 `.layer-blog` 统一滚动，页底由最高一栏决定，右栏组件不再被提前截断。

**F. 需求⑦：通透度解封 + 玻璃参数精简（`ui.ts` / `App.vue` / `useL2Glass.ts` / `ui.spec.ts`）**
- 真根因：三层 setter 下限 40（滑块 `min=0` 被拉回 40）→ 改 0（可全透，CDP 实测根变量 0.2）；`App.vue` 直写 `--l2-a/--l3-a/--l4-a = ui.*Opacity/100`。
- 删除 `l2GlassScale/l2GlassChroma/l2GlassSaturate`；`params()` 固定 scale 12 / chroma 30 / saturate 1.2，只保留 `l2GlassBlur`/`l2GlassSheen`；`App.vue` watch 依赖同步移除；`ui.spec.ts` 钳制用例改 0~100（原断言 `10 → 40` 会失败）。
- 附带修：`.widget-c` 底色改接 `--l2-a`（此前卡片仍是实底白，是「玻璃看不透」的直接原因）。

**G. 需求⑧：药丸玻璃对齐参考 `#bottom-bar`（`MusicStage.vue`）**
- 面 `rgba(0,0,0,calc(.10 * var(--l4-a)))`、`backdrop-filter:blur(12px) saturate(1.8) brightness(1.16)`、`border:0`、`border-radius:50px`、`padding:9px clamp(14px,2.6cqi,20px) 12px`；三层 inset 白高光（2px/10px）+ 三层淡外投影；玻璃开关开启时 `useLayerGlass(barRef,'l4')` 注入 SVG 折射接管。抽屉/药丸控件 `clamp(...,cqi,...)` + `@container wstage`（max-width 560 / min-width 900），窄窗隐藏音量。

**验证**：
- `npx vue-tsc --noEmit` exit 0；`npx vitest run` 4 files / 37 passed；`npm run build` exit 0（1459 modules）；后端 `pytest tests -q` **184 passed in 115.24s**（新增 `test_cover_url_normalizes_and_falls_back`）。
- CDP 实测（Edge headless 1512×900）：首页右栏卡片底 228 / 侧栏底 422 / 视口 738（无提前截断）；弹窗 card 880×620、`border:0`、radius 20、`.mpl-stage` radius 20、药丸 `border:0`/radius 50、参考阴影；双画布 `{river:1,sonic:1}`，「仅星河」`{river:1,sonic:0}`；DIY 面板 340×494、`scrollHeight==clientHeight`（无溢出）；全屏 card 1486×760、药丸宽 1040；非音乐弹窗 `zoom=1`（窗口）/`zoom=1.23`（全屏），内容自然高度无溢出；星河亮色主题下蓝/青点 + 亮星清晰可见。
- 截图复核 `r48-music-full.png`：全屏舞台铺满、四角无边界残留、药丸通透居中、DIY 面板完整。

**教训**：
- 调不动的参数先查 setter/封顶，不要只改 UI（slider min 与 store clamp 不一致时，用户体感是「完全无效」）。
- `zoom` 会同时改变布局尺寸，必须反向补偿 `width/height`；`flex:1` 给子组件会把固定内容拉变形。
- CDP 截图脚本必须显式点击目标选项再断言 canvas 数量，`sleep` 截图曾误判「星河没生效」。

**遗留**：`zoom` 依赖 Chromium/Safari（Firefox <126 忽略，仅失去等比缩放）；亮色星河用正常混合而非加色星光（主题适配取舍）；地形 vendor 预设的黑色半球观感仍需真机复核。

## 第48轮 · 全屏偏移 / 墨黑沉浸舞台 / 封面取色与旋转 / 歌词双参数 / 活跃度双数据源（2026-11-01）

**需求（用户原话，九点）**：①播放队列没有获取到专辑封面；②窗口全屏有 bug，画面好像偏向右下角去了，下方右方显示不完整，左侧上方没有被覆盖；③面板中的歌词样式进行更完整的复刻；④DIY 面板和窗口控制按钮重合了；⑤地形颜色采样专辑封面颜色；⑥星河的效果不好，整个舞台的环境需要能够更改，能够改成黑色更为有沉浸感；⑦音乐组件的圆盘改为封面专辑旋转，舞台和组件的歌词调节是不同的；⑧活跃度组件 hover 日期时下方小字行数与默认提示行数不同导致高度变化，把文字都去掉，并添加记录个人登录数，不只发文；⑨组件还没到下边缘就被截断不显示。

**A. 需求②：全屏偏移（`WidgetStage.vue`）**
- 根因：`.wstage{position:fixed;inset:0;display:grid;place-items:center;padding:16px}`，卡片全屏时 `100vw/100vh` 超出网格可用区（视口 −32px），**溢出子项按起始边对齐** → 卡片落在 `(16,16)`、右/下各溢出 16px，观感即「偏右下、左上没盖住」。
- 修法：遮罩加 `is-fullwrap`（`padding:0`）+ 卡片 `.is-full{position:absolute;inset:0;width/height:auto!important;border-radius:0;border-width:0;padding:0}`。CDP 复测 card `(0,0,1512,900)`、`wrapPad 0px`（修前 `(16,16,1512,900)`）。

**B. 需求④：DIY 与窗口按钮重合（`MusicStage.vue`）**
- 右上 3 按钮固定 `top:10px`、高 28px、右缘 `10/44/78px`；旧抽屉统一 `top:12px` 直接压住。
- 拆分抽屉：`.mpl-queue{top:12px;left:12px}`（左侧不受影响）、`.mpl-diy{top:44px;right:12px}`，两者共用 `bottom:calc(var(--bar-h) + 22px)`；窄窗 `@container wstage (max-width:560px)` 两者都 `top:44px` 且整宽。CDP：`diy (844,184,340,462)`，与三按钮 `overlaps [false,false,false]`。

**C. 需求⑤：地形取色专辑封面（新增 `web/src/composables/fx/coverPalette.ts` + `sonicStage.ts`）**
- 酷狗封面带 `Access-Control-Allow-Origin: *`，故前端 canvas 采样：24×24 → 跳过 `alpha<200 / s<0.18 / l<0.12|l>0.9` → 色相 15° 分桶、权重 `s*(0.35+l*(1-l)*2.2)` → 选 3 簇**相距 ≥35°** 作 `cool/warm/accent`（`s*1.15`、`l` 收 0.38~0.66）。
- 守卫：`Map` 缓存 64、`crossOrigin='anonymous'` + `referrerPolicy='no-referrer'` + 4s 兜底、`currentUrl` 比对防异步旧结果覆盖新曲；取不到一律 `null`。
- `MusicStage`：`watch([current.cover, ui.fx.coverColor]) → setCoverPalette(...)`；`sonicStage.refreshColors()` 每 1s 取 `paletteNow()`，`coverColor==='on'` 命中也才用，否则回落 `--brand/--brand-2/--brand-3`。

**D. 需求⑥：墨黑沉浸舞台（`ui.ts` + `MusicStage.vue` + `MusicLibraryConfig.vue` + `WidgetStage.vue`）**
- 新增 `ui.fx.stageEnv: 'theme' | 'ink'`（默认 theme）、`coverColor: 'on' | 'off'`（默认 on），`clampFx` 逐字段校验。
- `.mpl.is-ink`：舞台底色 `#04050A` + 极淡品牌径向；歌词/抽屉/药丸/错误条换深色 `--ink` 系——抽屉 `rgba(14,16,24,.82)`、药丸 `rgba(8,10,16,.55)` + `brightness(.92)`（仍乘 `--l4-a`）；`WidgetStage` 用 `inkMusic` 给 3 按钮/缩放柄换浅色玻璃（否则深色图标在黑底上近乎隐形）。
- 入口双写：DIY 抽屉「环境」分组（舞台底色 + 地形取色）+「音乐组件 → 视觉特效」页同款分段，均写同一份 `ui.fx`。

**E. 需求⑥：星河加强（`starRiver.ts`）**
- hero 0.070→0.085、beat 0.010→0.012、`gl_PointSize` 上限 9→11.5；FRAG 增 `core=smoothstep(0.28,0,d)` 米白亮核 `vec3(1,0.98,0.94)*core*(1-uLight)*0.5`；暗场 alpha `0.24+vGlow*0.80+tw*0.34+uBeat*0.12`、gain `0.90+vGlow*0.80+tw*0.38`，暗场 opacity target `0.62+level*0.32`；`isLightTheme()` 改按 `data-theme==='dark'` 直接判非亮，否则看 `closest('.mpl.is-ink')`（墨黑舞台走加色）；暗场色对 `#9BDDFF`/`#C3AEFF`。

**F. 需求⑦：圆盘改封面旋转（`GalaxyDisc.vue` + `GalaxyPlayer.vue` + `TrackCover.vue`）**
- `GalaxyDisc` 重写：转子＝`.gd-vinyl`（黑胶纹路 + conic 反光 + 深色渐变 + inset 阴影）+ `.gd-cover`（`inset:14%` 圆裁，`TrackCover fill` 铺满 + 高光罩）+ `.gd-hole`；保留刻度环/边沿/扫光/传动带；新增 `.gd-hint` 与自绘 `.gd-pb`（Icon 无 `pause`）。
- `GalaxyPlayer` 传 `name/artist/cover`，且仅在 `musicOn && tracks.length` 渲染（空队列不出空盘）；`TrackCover` 新增 `fill` 模式（`width/height:100%`，首字字号仍按 `size`）。

**G. 需求③⑦：歌词复刻 + 舞台/组件双参数（`LyricsStage.vue` + `ui.ts` + `MusicStage.vue` + `MusicLibraryConfig.vue`）**
- 参数分离：`lyricSize/lyricY` 只管舞台；新增 `lyricMiniSize`（0.7~1.8）/`lyricMiniY`（-80~80）管侧栏组件；`lod = compact ? lyricMiniSize : lyricSize`、`loff` 同理 → `--lsz/--loff`。
- 行距改 `--k` 归一化：`sc = clamp(0.74, 1.04, 1 - a*(compact ? .05 : .075))`、`op = a>half ? 0 : max(0, 1 - a*(compact ? .28 : .34))`、`blur = min(compact ? 1.1 : 2.8, a*(compact ? .4 : .9))`；遮罩淡出 + 当前行品牌柔光 `::before` + 卡拉 OK `--lp` 渐变保留。
- 双入口都加「调节对象 舞台/组件」分段，`setLyricNum('size'|'y', raw)` 按对象写不同字段（舞台 y ±140、组件 ±80）。

**H. 需求①：队列封面（`PlaylistPeek.vue`）**
- `<TrackCover ... :cover="t.cover" />`——此前漏传，真实封面永远走不到，只能显示生成封面。

**I. 需求⑧：活跃度双数据源 + 去文字（`stats_service.py` + `routers/stats.py` + `api/stats.ts` + `ActivityWidget.vue`）**
- 后端 `author_activity(user_id, month)`：`documents` 用 `substr(updated_at,1,10)` + `public=1` 统计发文；`sessions.created_at` 是 **epoch 秒字符串**，用 `int(datetime(...).timestamp())` 算月边界过滤，`datetime.fromtimestamp(int(...)).date()` 归日；返回 `{month, items[{date,posts,logins}], total_posts, total_logins}`；非法 month 回落当月。
- 路由 `GET /stats/activity?month=`（`require_author`）。踩坑：初版 `con.execute(` 少右括号 → `SyntaxError` 让 146 个测试全挂，修好后 184 passed。
- 前端：月级 `actCache` + `requested` 守卫 + `watch(monthKey,{immediate:true})`；API 优先、失败回落 `blog.recent`；**删掉 hover 文案/`title`/图例**（高度跳动的真因），只保留 `scale(1.06)`；双徽标「发文/登录」，`lvl()` 按当月峰值三档；`onMounted` 补 `blog.loadMeta()`。

**J. 需求⑨：下边界截断（`web/src/blog/BlogView.vue`）**
- Lenis 接管 `.layer-blog`，内容异步增高后其内部 `scrollHeight` 仍是旧值 → 滚到底露出「组件被截断」。对 `.bv-content` 挂 `ResizeObserver`，120ms 防抖调 `lenis.resize()`，卸载 `disconnect` + `clearTimeout`。

**验证**：
- `npx vue-tsc --noEmit` exit 0；`npx vitest run` 4 files / **37 passed**；`npm run build` ✓（仅 chunk 体积警告）；`server` 下 `.venv\Scripts\python.exe -m pytest tests -q` **184 passed**。
- `/api/stats/activity` 实测 `month=2026-11 posts=0 logins=2 days=30`（作者登录后 logins→3）。
- CDP（Edge headless 1512×900）：全屏 card `(0,0,1512,900)`、`wrapPad 0px`；DIY/队列与三按钮零重叠；活跃度 `cardH 333 → 333`（hover 中/移出不变）、`title:null`、`badges ["0","3"]`；首页滚到底 `lastCard bottom 850 < 900`、右栏底 862（无截断）；墨黑抽屉 `rgba(14,16,24,.82)` + 文字 `rgb(235,237,245)`。

**教训**：
- `display:grid;place-items:center` 下，**超出容器的子项不会被居中**，而是按起始边对齐——固定定位遮罩若带 padding，全屏子项必然偏移。
- 表格/热力格的高度变化几乎都来自 hover 文字，**要去掉的是文字本身**，不是给容器写死高度。
- 异步采样必须带「当前请求」守卫，否则慢请求回来会覆盖新曲目的结果。

**遗留**：队列/圆盘的真实封面在本次空音乐库环境（`/api/music` 0 首、未绑定歌单）无法视觉复核，仅代码层 + 后端封面/CORS 已验证；封面取色依赖上游 CORS 头，换平台可能失效（已静默回落品牌色）；墨黑舞台下星河走加色混合，极亮壁纸/低档设备需真机再看一眼。

## 第49轮 · 墨黑默认 / 药丸可读性 / 星河形状 / 歌词视角 / 全屏动效 / 队列切歌单（2026-11-01）

**需求（用户原话，六点，附参考项目 Mineradio 与 boke 对比截图）**：①实现项目的药丸控制面板上的文字可读性不好；②背景空间我们是白色的，希望像参考项目一样的黑色；③歌词可以被选中，移动时效果不好，要像参考项目中一样随视角变化；④面板全屏时没有动画，很突兀；⑤星河实现有问题，参考项目中的星河是有一定形状的；⑥左侧歌单控制面板添加，可以切换歌单。

**A. 需求②：白背景 → 黑场（`stores/ui.ts`）**
- 诊断：截图里的「白色」不是样式丢了，而是用户偏好已持久化 `stageEnv:'theme'`，舞台透出的就是博客纸面底色；第48轮只把「墨黑」做成了**可选**，没改默认。
- 修法：`DEFAULT_FX.stageEnv` 由 `'theme'` 改 `'ink'`；`restore()` 里加一次性迁移 —— 无 `localStorage['boke-stage-env-ink-v1']` 时强制 `fx.stageEnv='ink'` 并打标记（隐私模式写失败也给本次会话生效），随后照常 `persist()`。
- 实测：舞台底 `rgb(4,5,10)`（`#04050A`），不再透出博客白纸。

**B. 需求①：药丸文字可读性（`MusicStage.vue`）**
- 根因：墨黑舞台下药丸仍是「品牌色文字 + 半透明浅底」，红/粉小字压在深底 + 透出的星河上，对比度远低于参考项目的白字深药丸。
- 修法：新增 `.mpl.is-ink .mpl-bar` 高对比分支 —— 局部变量 `--ink:#F5F7FD` / `--ink-2:#D9DDEC` / `--ink-3:#AEB4C9`，底面压深到 `rgba(6,8,14,calc(.74*var(--l4-a,1)))` + `blur(16px) saturate(1.15) brightness(.9)`；再逐项定色：曲名 `#FFFFFF`、歌手 `#B9BFD4`、时间 `#C7CDE0`、按钮图标 `#D9DDEC`。
- 实测：`barBg rgba(6,8,14,0.74)`、`nameColor rgb(255,255,255)`、`timeColor rgb(199,205,224)`。

**C. 需求③：歌词随视角变化 + 不可选中（`LyricsStage.vue`）**
- 参考项目歌词是**世界空间里的 3D 平面**（mesh 随相机 quaternion 产生透视/视差），boke 是纯 2D 滚动列表，所以拖动舞台时文字纹丝不动；同时文字可拖选，拖动直接划出选区，观感更差。
- 修法：`onMounted` 起 rAF，读共享 `stagePose.rotX/rotY` 换算成 `--prx/--pry/--ptx/--pty` 四个 CSS 变量；`.lys` 用 `perspective(1000px) rotateX(var(--prx)) rotateY(var(--pry)) translate3d(...)`、`transform-origin:50% 46%`，形成近似「平面在空间中随视角转动」的层次；`onBeforeUnmount` 取消 rAF；`.lys` 加 `user-select:none;cursor:default`。
- 实测（CDP 1512×900，从舞台空白起手拖拽 400px）：`--pry=12.80deg`、`--prx=-2.50deg`、`getSelection().toString()===''`。
- 附带：舞台歌词字号整体改容器查询（`--gap/--fs/--fs-on/--fs-tr` 全 `cqi`，`--fs-on` `clamp(18px,2.4cqi,40px)`），全屏后歌词由约 18px 提到约 36px；`.compact`（侧栏组件）仍是固定 px。

**D. 需求④：全屏补动画（`WidgetStage.vue`）**
- 根因：`full` 直接切换布尔值，卡片 `width/height` 从 px 变 `100vw/100vh`，CSS 里 `width:auto ↔ px` 无法过渡，所以是硬跳。
- 修法：FLIP —— `toggleFull` 先记旧矩形，改状态，`nextTick` 后测新矩形，算中心位移 `dx/dy` 与缩放 `sx/sy`，用 `el.animate` 从 `translate(dx,dy) scale(sx,sy) + 圆角 20/0` 补间到 `none`（420ms `cubic-bezier(.22,.68,.24,1)`），重复点击先 `cancel()`；进入全屏圆角 20→0、退出 0→20。
- 注意：**遮罩 `padding` 不加过渡** —— 全屏卡片是 `position:absolute;inset:0`，与 padding 无关，加了反而在过渡中污染 FLIP 的矩形测量。
- 实测：进入 `880×620 → 1054×697(140ms) → 1512×900(540ms)`；退出 `scale 1.718 → 961×656 → 880×620`。
- 踩坑：`toggleFull` 用到 `nextTick` 但 import 没带，`vue-tsc` 报 `TS2304`；补 import 后通过。

**E. 需求⑤：星河要有形状（`composables/fx/starRiver.ts`）**
- 参考项目（`02-visual/00-pointer-cover-particles.js`）：1400 粒子分 6 带，半径 7.2~22、`y=(bandN-0.5)*13.2`，带内 `ridge` 高斯 + `dust` 随机，靠透视相机形成**有形状的星河带**；boke 旧实现是整屏均匀散点。
- 修法（重写 VERT，保留 FRAG/混合/`stagePose` 视差）：`lane` 分带 → `isDust = step(0.80, lane)`（约 20% 作散尘）；`bandIdx = floor(lane*3)`；`flow = fract(h2 + uTime*speed)` 顺带流动；`arc = sin(u*1.55 + bandIdx*2.1 + .9)*.62 + sin(u*3.7 + bandIdx*1.2 + uTime*.045)*.18` 做主弧；`gauss` 三值合成做带厚抖动；`thick` 随带序号渐变；`yBand` 叠加 `(bandIdx-1)*uHeight*0.10` 分带错位；`x` 沿带拉开两端；`z` 微扰；`edge` 两端淡出；`ridge=exp(-gauss²*2.6)` 带心提亮；`gl_PointSize` 上限收到 7 防糊。
- **关键 bug**：重写时漏写 `vec3 pos = vec3(x,y,z)`（后面直接 `modelViewMatrix * vec4(pos,1.0)`），GLSL 编译失败但 TS/`vue-tsc`/`build` 全绿、页面只是「黑场无星」。补声明后星河正常 —— **WebGL 着色器错误只能靠截图发现**。

**F. 需求⑥：队列抽屉内切换歌单（`MusicStage.vue`）**
- 现状：切歌单必须关掉弹窗 → 进「音乐组件 → 视觉特效/账号」配置页，路径太长。
- 修法：队列抽屉标题下加 `.mpl-pls` 胶囊行（仅 `auth.isAuthor` 渲染）——首个胶囊「本地(on)」＝`{kind:'local'}`，其余来自 `musicAccountApi.playlists(provider)`；`watch(queueOpen)` 打开时才拉（避免每次挂载都打作者接口）；点选走 `switchSource(next)`（`sameMusicSource` 去重 → `ps.setSource()` → 原在播则续播），`useLocalQueue()`/`usePlaylistQueue(p)` 分别处理；未绑定账号 / 请求失败给「未绑定账号」与「读取中…」提示。
- 实测（打桩 `/playlists` + 用 pinia 注入作者身份）：`items=["本地(on)","全部歌曲","我喜欢的音乐","夜曲收藏夹"]`、`rowH=30`、无横向溢出、选中态跟随 `ps.source`。

**验证**：
- `npx vue-tsc --noEmit` exit 0；`npx vitest run` 4 files / **37 passed**；`npm run build` ✓（仅 chunk 体积警告，three 独立 chunk 684KB）。
- 后端本轮未改动，未重跑 `pytest`（上一轮 184 passed）。
- CDP（Edge headless + `Emulation.setDeviceMetricsOverride` 1512×900）：舞台 `rgb(4,5,10)`；药丸 `rgba(6,8,14,0.74)`；曲名 `rgb(255,255,255)`；`.mpl` `user-select:none`；拖拽后 `--pry=12.80deg / --prx=-2.50deg`、无选区；全屏 FLIP 帧序列见上；星河弧带截图可见。

**教训**：
- 「背景是白的」先查**偏好持久化值**，再查样式 —— 可选项默认值 + 没有迁移，等于功能做了但用户看到的还是旧值。
- FLIP 只补间可插值的属性；`width/height: auto ↔ px` 必须用 `scale` 伪装，且测量窗口里不能有正在过渡的 padding。
- GLSL 报错不会进 TS/build，**改 shader 后必须看一眼截图**。
- 任何「看起来没变」的深色底文字，先量实际 `rgb()`，不要凭观感调品牌色。

**遗留**：真实账号歌单切换未联调（本环境音乐库为空 + 未绑定酷狗账号，仅打桩验证排版/交互）；墨黑舞台下歌词当前行仍带品牌色柔光，极暗封面上对比度需真机再看；星河带形半径/带数目前写死在 VERT，后续如要「按曲风变形」需抽成 uniform。

## 第51轮 · 玻璃去折射 / 暗色彩块收敛 / 全站文字包边 / 主题方案 / 页面结构文档（2026-11-01）

**需求（用户原话，五点，附两张截图）**：①优化玻璃效果，不需要折射和偏色，当前出现了彩色的条纹，效果很不好；②暗色主题下的配色颜色不好看；③依然是可读性方面的，给所有文字都加入包边，这样在不同环境下可读性都会比较好；④请你理清整个项目的页面结构和调整，给出文档，比如顶栏、侧边栏等、弹窗等，还有所施加的效果；⑤设置中需要有一个保存主题，一键切换不同的配置。
**三轮确认**：③ 选 A（全站所有文字统一继承一层极轻光晕，设置里给开关）；⑤ 选 A（主题快照只存「外观层」，不动列宽/博客容量/行号/侧栏组件）；② 选 a（只治「高饱和彩块」＝卡片头分类色 + 彩色徽标，不动暗色纸面/底色/背景光斑）。

**A. 需求①：玻璃删掉折射管线（`styles/glass.ts` + `composables/useL2Glass.ts`）**
- 「彩色条纹」不是参数没调好，而是管线设计必然产物：旧实现每元素一个 SVG `<filter>`，三通道 `feDisplacementMap`（scale 180/170/160）+ `feOffset dx=-90±spread` 各拉一个方向再合流 —— 红/绿/蓝被拉到不同位置，**任何参数组合都会出色散边**，没有「无彩边」的中间态。
- 修法：整文件重写为纯 `backdrop-filter: blur(Npx) saturate(1.25) brightness(1.07)`（带 `-webkit-` 前缀 + `data-l2-glass="blur"` 标记），删除 `supportsGlassRefract/buildMap/ensureScene/createFilter/syncNode/dropNode/AREA_LIMIT` 与 `--l2-sat`；`useL2Glass` 同步删 `fxLevel` 依赖与 `ResizeObserver`（纯模糊不需要按面积降级、也不需要重采样），`params()` 只剩 `{blur: l2GlassBlur, saturate: 1.25, sheen}`，watch 改为 `[els, enabled, l2GlassBlur, l2GlassSheen]`。
- 收益：彩边彻底消失，同时省掉每元素 filter/SVG/逐帧采样开销；`l2GlassBlur`/`l2GlassSheen` 语义不变，设置项只改文案（「折射玻璃」→「区域面模糊」）。
- 实测（CDP）：`svg:false`、`anyUrlFilter:false`、`bf:"blur(11px) saturate(1.25) brightness(1.07)"`、命中 10 个 L2 元素；截图无彩条。

**B. 需求②：暗色高饱和彩块（`blog/PostCard.vue` + `styles/app.css`）**
- 根因：卡片头把分类高饱和原色（`#0A84FF` 亮蓝、`#FF9F0A` 土黄）按比例铺满，在近黑底上就是大色块；徽标是浅底深字，暗色下对比度也散。
- 第一版只把占比 56/34 → 22/10，截图仍有明显亮蓝/土黄块；最终改为**先降色度再混近黑**：`dim = color-mix(base 45%, #7A8094)`（灰化到 45%，避免原色在近黑上显脏）、`from = dim 12% + #12131A`、`to = dim 6% + #0B0C11`，只剩一层可辨的色相倾向。
- 徽标：7 条暗色覆盖（`.pill-blue/green/gray/warm/pink/mint/teal`），底 alpha 减半（.15~.16）+ 同色相浅色文字；实测 `.pill` 底 `rgba(130,128,255,.16)`、字 `rgb(185,183,255)`。
- 明确不动：暗色 `--paper`/`--app-bg`/`--line` 与背景光斑（改这些会波及整站观感）。

**C. 需求③：全站文字包边（`theme/appearance.ts` + `styles/app.css` + `stores/ui.ts`）**
- 做法：`computeAppearance` 新增第 6 节输出 `--text-halo`（暗色＝黑晕三段、浅色＝白晕三段 + 极淡冷灰投影），`app.css` 只在 `body` 写一次 `text-shadow: var(--text-halo, none)`，靠继承覆盖全站 —— 组件零改动、无逐元素 DOM 成本。
- 开关：`ui.textHalo`（默认 `true`）→ `App.vue` 的大 watch 数组追加 `ui.textHalo`，设置页「主区间距」后新增「全站文字光晕」。
- 取舍：组件自带 `text-shadow`（品牌柔光等）会覆盖根光晕 —— 是刻意的局部优先级，不强行 `!important` 统一。

**D. 需求⑤：主题方案（`stores/ui.ts` + `components/Ui/SettingsPanel.vue`）**
- 数据：`ThemeSnapshot` 只含外观层（主题/预设/强调色/自定义品牌色/文字色/字号/圆角/密度/留白/主区间距/背景强度·效果·图·不透明度·模糊/三层通透度/L2 色相/玻璃四项/`textHalo`），**不含 `blogCap`、博客容量、阅读行号、侧栏组件**；`SavedTheme{id,name,at,snapshot}`，上限 12、名称上限 24 字符，id 用 `crypto.randomUUID()`。
- 边界：`normalizeSnapshot` 逐字段钳制（越界值回落默认）、`normalizeSavedThemes` 丢弃坏条目；`saveTheme` 同名返回 `reason:'exists'`（设置页二次确认覆盖）、满额返回 `reason:'limit'`；`applyTheme` 逐字段写回后**单次 `persist()`**；「当前」高亮由 `themeMatches` 归一化后 JSON 比较得出。
- UI：设置页「显示」tab 顶部「主题方案」区块（名称输入 + 保存 + 列表行：点名称应用 / 「应用」/ × 删除 / 当前标签），文案收敛为「保存」以适配约 330px 面板宽度。
- 实测（CDP）：保存 → 应用 `ok:true`、`after:violet`、列表 `count:1`、`matched:true`。

**E. 需求④：页面结构文档（`docs/design/4-frontend/page-structure-and-effects_v1.0.md` + `appearance-overhaul_v1.0.md`）**
- 结构文档：骨架树 → 全局变量（四图层/几何 token `--tb-top/--sw/--mgap/--st-top`）→ 顶栏两模式左右区 → 博客层（Hero 进度驱动 z60 + 三栏构成与效果）→ 知识库层（三栏 + 右栏页签 + 作者门禁）→ 27 项浮层 z-index 表与互斥规则 → 设置入口（4 行 + 11 nav tab + 4 子 tab）→ **设置项 → 变量 → 生效位置 26 行映射** → 5 条维护约定。
- 规格文档：本轮 5 点的需求/结论表、玻璃根因与新管线、暗色参数表、包边变量与继承点、主题方案数据结构与边界、验证数据、风险与遗留。
- 约定：外观类改动先查「设置项 → 变量 → 生效位置」表，再动代码；新增浮层需登记 z-index 与 `data-glass4` 白名单。

**验证**：
- `npx vue-tsc --noEmit` exit 0；`npx vitest run` **5 files / 49 passed**（`ui.spec.ts` +3 段：保存→应用→还原且列宽不变 / 同名需 overwrite + 上限 12 / restore 丢弃坏条目；`appearance.spec.ts` +1 段包边）；`npm run build` ✓（1462 modules，仅既有 chunk 体积警告）。
- CDP（Edge headless + `Emulation.setDeviceMetricsOverride` 1512×900）：`LIGHT` 根 `--text-halo` 三段白晕 + `body.textShadow` 同步 + 浅色卡片头 14%/7%；`GLASS` 见 A；`DARK` 卡片头嵌套 `color-mix(45% + 55% 灰) 12%/6%` + 徽标见 B + 黑晕；`THEME` 见 D；`PANEL` 主题方案 `rows:1`、输入框存在、`active:1`、光晕开关文案「全站文字光晕」；4 张截图人工复核通过。

**教训**：
- 「彩边」先算管线是否可能无色散，再谈参数 —— 三通道不同位移尺度 = 结构性错误，调参只改变彩边宽度。
- 暗色降饱和只降占比不够，**先降色度（混灰）再降占比**，否则高饱和原色即使 12% 也显脏。
- 全局文字效果优先「根节点继承一次」，不要逐组件加 —— 否则下次调整要改上百处。
- CDP 截图前必须先关 `AuthGate` / `readerSettings` 这类全屏遮罩，否则 4 张截图全是登录框。

**遗留**：无自动化视觉回归（彩边/色块/包边仅靠 CDP 人工复核）；组件自设 `text-shadow` 会覆盖根光晕（有意取舍）；主题快照不含布局，若后续要「连布局一起切」需另开一层方案；`sheen` 参数目前只参与 `--glass-glow` 计算，模糊管线本身不消费（保留兼容）；新增彩块类样式必须同步补暗色变体。

## 第52轮 · 撤销文字包边 / 博客↔知识库切换重做 / 动效整体放慢（2026-11-01）

用户原话三点：
1. 去除包边效果。
2. 当前的博客首页到知识库页面的动画需要重新审视，上边栏的变化不要突兀，三栏区域中的诸如透明效果等当前会出现进入后再加载的情况（比如透明模糊效果）。
3. 修改之前的动画文档。当前的都是硬切换，效果非常不好，动画速度可以慢一点。

**A. 需求①：包边全链路撤销**
- 删除位置：`theme/appearance.ts` 的 `--text-halo` 输出节与 `AppearanceInput.textHalo`、`app.css` 的 `body{text-shadow}`、`stores/ui.ts` 的 `textHalo` 字段/默认值/setter/`ThemeSnapshot` 字段/`normalizeSnapshot`/`captureTheme`/`applyTheme`/三处 `persist` 与 `restore`、`App.vue` 的 watch、`SettingsPanel` 的「文字包边 → 全站文字光晕」整块。
- 可读性回到结构保证（ADR-39/44 既有铁律）：「图层 alpha 绝不进文字」+「玻璃只压背景」。没有引入替代投影。
- `appearance.spec.ts` 的包边用例改为 `expect(vars).not.toHaveProperty('--text-halo')`；`ui.spec.ts` 主题方案用例改用 `setL2Opacity(20)` 断言钳制。旧主题快照里残留的 `textHalo` 被 `normalizeSnapshot` 忽略，无需迁移。

**B. 需求②（前半）：顶栏变化突兀 —— 三处硬切逐个消除**
- `border-top: none ↔ 1px solid var(--line)` 不可插值，且带来 1px 高度差 → 改 `--tb-edge-top`（博客 `transparent` / KB `var(--line)`），`.topbar` 恒 `border-top:1px solid var(--tb-edge-top)`，**只插值颜色**；`AboutView`/`ShowcaseView` 同步改名。
- 博客导航 `v-if` 直切 → 常驻 `<nav class="top-nav" :class="{'nav-off': ui.mode!=='blog'}" :inert>`，`.nav-off` 用 `max-width:240px→0` + `margin-left→0` + `opacity→0` 补间。
- 右簇 `v-if/v-else` 直切 → 单个 `<Transition name="tb-cluster">`，离场者 `position:absolute; right:0` 不占宽，`--dur-mid` 交叉淡入。

**C. 需求②（后半）：玻璃「进入后才加载」—— 真根因是祖先透明度**
- 现象：切到知识库时，三栏先出现一块不透明的板，动画结束后才变玻璃。
- 机理：`backdrop-filter` 采样以「最近 backdrop root」为界，**`opacity<1` 的元素会被 Chromium 当作 backdrop root**。旧实现 `.layer-kb` 与三栏各带 opacity 动画 → 淡入期间 `.kcol` 只能采到祖先内部，外界背景被排除。
- 实证（CDP 对照）：元素**自身** `opacity:.5` → 条纹仍被糊；**祖先** `opacity:.5` → 条纹清晰无模糊。所以约束只针对祖先。
- 修法：`.layer-kb` **opacity 恒 1**（只切 `pointer-events`），显隐交给 `.k-left/.k-mid/.k-right`（三栏才是挂玻璃的元素）自己淡入；`.layer-blog` 保留 opacity 淡出。
- 该约束写成 `motion-design.md §5.2 #4` 与 `page-structure-and-effects_v1.0.md` 维护约定第 6 条。

**D. 需求③：动效整体放慢 + 新增页级时长档**
- token：`--dur-fast:.18s / --dur-mid:.5s / --dur-page:.72s / --dur-slow:1.05s`（`--dur-page` 为新增档）。
- 为什么新增：模式切换是「整块区域换位置」（顶栏从贴顶无圆角 → 悬浮卡片、舞台从博客容量宽 → 窗口宽），与弹窗共用 0.5s 仍显「滑过去但很快」；0.72s 才读成「推过去」。
- 为什么整体放慢：`.4s + --ease-out` 前段过快（20% 时间已完成约 60% 位移），实际观感是「一帧跳到位、后面只是收尾」。
- 编排：离开侧立即、进入侧延迟 `--dur-fast`（两层错半拍，避免中段两层都半透明导致浑浊）；三栏之间**不分档**（作为一块区域整体到位）。
- 统一到 `--dur-page` 的量：顶栏 `top/width/border-radius/border-top-color/box-shadow`、`.stage-wrap` 宽、`.layer-kb` padding-top、`.bv-content` 宽与 padding-top、三栏 opacity、模式开关滑块 `.mt-thumb`。

**E. 文档（`docs/design/4-frontend/`）**
- `motion-design.md` 升 **v1.4**：头部修订说明补第52轮三点；§1 曲线表 `ease` 用途加「颜色」；§2 改四档时长表 + 两段「为什么新增 / 为什么放慢」；§3.2 模式切换表重写（两行「层淡出/三栏淡入」替代旧「整层淡入淡出」、新增「`.layer-kb` 不做 opacity」「描边色插值」「导航收起」「右簇交叉淡入」「搜索范围徽标」「模式开关滑块」）+ 编排逻辑注；§3.4 补顶栏/徽标微交互行；**新增 §4.1「禁止硬切」硬约束表**（原 §4.1 抖动根治改为 §4.2）；§5.2 不变式重写为 6 条（新增「玻璃不得有 opacity<1 祖先」「描边恒 1px」）；§8 自查清单改四档 + 三条新检查。
- `page-structure-and-effects_v1.0.md`：删 `--text-halo` 变量行与「文字包边」设置映射行；几何表补 `--tb-edge-top`；顶栏节补描边/同步时长/导航常驻/右簇 Transition；维护约定第 4 条改写、新增第 6 条（玻璃祖先透明度）。
- `appearance-overhaul_v1.0.md`：标题划掉「文字包边」、§3 整节标注「第52轮已撤销」（含历史设计 + 撤销原因 + 替代方案）、§4.1 快照结构去 `textHalo`、§4.3 存储去 `textHalo`、§5 拆为「5.1 第51轮 / 5.2 第52轮（含切换三时刻数据表与祖先透明度对照实验）」、§6 风险 2 作废 + 新增风险 5（祖先透明度极易复发）。

**验证**
- `npx vitest run` **5 files / 49 passed**；`npx vue-tsc --noEmit` exit 0；`npm run build` ✓（仅既有 chunk 体积警告）。
- CDP（Edge headless 1512×900、作者登录、L2 玻璃开）三时刻：
  | 时刻 | tbTop | tbWidth | borderTopColor | radius | navMaxWidth | kbPadTop |
  | --- | --- | --- | --- | --- | --- | --- |
  | 切换前 | 0px | 1480px | `rgba(0,0,0,0)` | `0 0 12px 12px` | 240px | 0px |
  | 中间帧 | 1.647px | 1464.97px | `rgba(0,0,0,.008)` | `1.235px 1.235px 12px 12px` | 215.294px | 9.265px |
  | 稳定后 | 16px | 1334px | `rgba(0,0,0,.08)` | `12px` | 0（opacity 0） | 90px |
- `.layer-kb` 的 `opacity` 全程恒 1；`.k-mid` 在 opacity 未到 1 时 `backdrop-filter` 已生效。

**教训**
- 「玻璃晚加载」不要先去猜 `backdrop-filter` 本身，**先看目标元素的祖先链有没有 opacity/filter/transform** —— backdrop root 一旦被祖先截断，模糊就只在祖先内部生效。
- 边框「有 ↔ 无」是最容易被忽略的硬切 + 1px 几何差，恒 1px 只换颜色是标准解法。
- 「动画太快」很多时候不是时长不够，而是曲线前段太快 + 内容硬切；先补 token 与禁止硬切，再谈调时长。
- PowerShell 变量在本工具链里不可靠（前后缀会被吞），改多文件时用内联字面量替换更稳。

**遗留**：包边撤销后若某些壁纸下正文偏浅，引导用户调「文字色档位 / 壁纸遮罩」，不要回退成全站投影；`--dur-page` 目前只服务模式切换，觉得仍偏快/偏慢只调 token 一处即可全局生效；玻璃祖先透明度属于「结构级易复发约束」，改动模式层结构必须复核。


## 第53轮 · 统一中间区域变形 / 侧栏整块进出 / 展示页可拖拽分隔条（2026-11-01）

用户原话（第53轮最后确认两点后下达开工）：
1. 打开文章也走同一套中间区域动画。
2. 一条分隔条（展示页）。

需求在前几轮已对齐的定稿：博客中区 / 关于卡 / 展示 frame / 知识库中栏 = 同一块「面」，只补间矩形（宽 + 高），
内容只负责「先消失 → 矩形插值 → 再出现」；侧栏整栏画出/画入屏幕、栏内组件换套用 TransitionGroup；
展示页左列表滑入滑出、右侧 frame 即中区、新增一条可拖拽分隔条；顶栏所有子变化统一 `--dur-page` 并反向镜像。

**A. 核心：`useMidMorph.ts` 统一中区补间（本轮重写）**
- 唯一入口 `morphMid(el, from = takeMidRect())` + `rememberMid` / `takeMidRect` / `clearMidRect`（模块级单例跨组件传「上一块面的矩形」）。
- 流程：清残留内联约束 → 量「终值矩形」→ 以旧矩形入场（`flex:0 0 auto` + `overflow:hidden` + 写 `from` px）→ 强制重排 →
  rAF 交回 CSS 过渡到 `to` px → `transitionend(height)` 或 `dur + 80ms` 兜底 → 释放全部内联（回到 `auto/100%`）。
- 变化 <2px 直接返回（首页↔关于只在高变时补间，避免白跑）。
- **新增 `withSettledGeometry(el, fn)`（本轮真根因修复）**：切模式时祖先也在补间 —— `.stage-wrap`/`.bv-content` 的 `width`
  与 `.layer-kb` 的 `padding-top` 都是 `--dur-page`，`nextTick` 里同步 `offsetWidth` 量到的是**起步值**，
  中区于是「补一半就停、结束时啪地跳」。做法：临时把祖先 `transition:none` 让它落到终值 → 量目标 → 立即钉回
  屏幕当前值并恢复过渡（同一任务内、未绘制任何帧，观感不变）。
- 补间期间只加 `mid-morphing`（`.mid-body` 以 `--dur-fast` 淡出）与 `width/height` 内联，**绝不给祖先 opacity**（ADR-46）。

**B. `app.css`：统一中区语义 + 模式切换整栏进出**
- 新增 `.mid-face{transition:width/height var(--dur-page) var(--ease-soft)}`、`.mid-face .mid-body{transition:opacity var(--dur-mid)}`、
  `.mid-face.mid-morphing .mid-body{opacity:0;transition-duration:var(--dur-fast)}`。
- 新增 `.wgroup` + `.wset-l/.wset-r`：`move` FLIP 补位、leave 留原槽位向同侧滑出、enter 立即占位 + `transition-delay:--dur-page*.34` 同侧滑入。
- **补 `.b-left{width:var(--b-l)}` / `.b-right{width:var(--b-r)}`**：删掉 BlogView 的内联宽度后，这里没定义宽度 → 中栏被挤到 34px（顺带修复窄屏 `@media` 被内联覆盖）。
- `.k-mid` 两处规则**显式带上 width/height**：它位于 `.mid-face` 之后，只写 `opacity` 会把宽高过渡整条覆盖 → 补间退化为瞬间跳变。
- 模式切换块重写：`.layer-blog` 不再整层 opacity（只 `pointer-events`）；`.k-left/.k-right` 整栏 `translateX(±(100% + --split-w))`，
  进入侧延迟 `--dur-page*.26`；`.b-left/.b-right` 反向镜像；`:is(.blog-main,.ab-card,.sc-side,.sc-frame){opacity:0}`；
  `.split{transition:box-shadow,background,opacity var(--dur-page)}`。

**C. `BlogView.vue`：单一 watcher + 移除中间层的 `<Transition>`**
- 删 `midDir/lastView`，保留 `swapDir`（fwd = 三栏→展示，back = 展示→三栏），方向类挂在 `.bv-content` 上。
- **改为单一监听**（多监听会互相覆盖「上一块面的矩形」）：`watch([midRoleNow, postId], ([role],[prevRole]) => { rememberMid(旧面); nextTick(() => morphMid(新面)) })`——
  pre-flush 保证「量旧矩形」发生在 DOM 更新前；打开/关闭文章（角色不变）也走同一套补间。
- **移除 `<Transition name="mid">`**：`enter-active` 只声明 `opacity` 会整条覆盖 `.mid-face` 的宽高过渡（首页→关于 1579→487 一帧跳变的根因）。
  改为平铺 `BlogMain v-if` / `BlogAbout v-else`，旧面直接卸载、新面以旧矩形入场。
- `.bv-swap-*` 重写：`enter-active` 绝对定位 + **只声明 `transition:opacity var(--dur-page) ease`**（值不变也要声明时长：
  Vue 靠它判定过渡时长，才能在 720ms 内保持绝对覆盖，不把中区挤到第二屏）；`leave-to{opacity:0}`；
  `.bv-dir-fwd .bv-swap-leave-to .b-left/.b-right` 滑出、`.bv-dir-back .bv-swap-enter-from ...` 滑入 + 延迟 `--dur-page*.18`。
- `onMounted` 预热 `aboutApi.get()`。

**D. 面与内容分层（BlogMain / BlogAbout / BlogShowcase / KbView / KbMid）**
- `BlogMain`：根 `blog-main mid-face data-mid-face="blog"`，内容包进 `.mid-body`；`<Transition name="post">` 去 `mode="out-in"`，
  离场者绝对定位、`--dur-fast` 淡出（打开文章时高度补间不被内容过渡抢走）。
- `BlogAbout`：根 `ab-card mid-face data-mid-face="about"` + `.mid-body`；消费 `aboutApi.peek()` → 有缓存首帧即终态（否则先补到「加载态小高度」再长一次）。
- `api/about.ts`：模块级缓存 + `peek()`，`get()` 命中缓存直接返回，`update()` 同步刷新。
- `BlogShowcase`：`.bv-sc` 改 flex 且**去掉 gap**（缝隙只由 `<Split>` 的 11px 提供，否则双倍）；`<Split :model-value="ui.cols.sc_l" @update:model-value="ui.setCol('sc_l', $event)">`
  （用 `setCol` 才落盘，`v-model` 会绕过持久化）；`.sc-side` 整块滑入/滑出（fwd 入场延迟 `--dur-page*.18`，back 离场）；
  `.sc-frame mid-face data-mid-face="showcase"` + `.mid-body`。
- `KbView`/`KbMid`：删 `.k-left/.k-right` 内联宽度（改由根变量 `--bl/--br` 驱动），`<main class="kcol k-mid mid-face" data-mid-face="kb">`，中栏内容根为 `kb-main mid-body`。
- `BlogLeft`/`BlogRight`：`v-for` 外包 `<TransitionGroup name="wset-l/.wset-r" tag="div" class="wgroup">`（右栏空态卡留在组外）。

**E. 列宽来源统一**
- `stores/ui.ts` 的 `cols` 增 `sc_l`（默认 300，注释说明独立于 `b_l`）；`theme/appearance.ts` 的 `AppearanceInput.cols` 补 `sc_l`；
  `appearance.spec.ts` fixture 补 `sc_l: 300`（否则 `vue-tsc` 报缺字段）。
- 博客/知识库四栏宽度改由根变量 `--b-l/--b-r/--bl/--br` 下发（`App.vue` watch 已含 `ui.cols.*`），组件内不再写内联 `width`。

**F. 文档**
- `docs/design/4-frontend/motion-design.md` 升 **v1.5**：新增修订段；§3.2 表重写（`.layer-blog` 去 opacity、知识库/博客左右栏整栏滑出滑入、
  中区矩形、中区内容、左右栏整块、展示页左列表、侧栏组件换套、展示页分隔条）；新增 §3.2.1「统一中间区域」（四个 role 的 DOM 映射 + 机制 6 条：
  面只负责矩形 / 内容只负责显隐 / 时序 / 钉终值量测 / 不得用 Transition 包住面 / 异步内容预热）；
  §4.1 增「`*-active` 只声明 opacity 覆盖面宽高过渡」硬切成因行；§4.2 #3 按现状改写（只剩一层 `.bv-swap` 且无 out-in + Vue 时长技巧）、新增 #4（补间期间禁读写内联几何）；
  新增 §5.4「列宽来源唯一」；§5.2 #6 改为「两栏错半拍、中区不延迟」；§8 自查清单补三条。

**验证**
- `npx vue-tsc --noEmit` exit 0；`npx vitest run` 5 files / 49 passed；`npm run build`（含 `vue-tsc --noEmit` + `vite build`）exit 0，13.19s 产出 dist（仅有既存的「chunk > 800kB」体积告警）。
- CDP（Edge、1440×900）首页→展示：中区宽度逐帧 `786 → 926.9 → 1026.1 → 1065.1 → 1085.9 → … → 1097`（非整值 ⇒ 真在补间，不是跳变）。
- 实测踩到的两个坑（已修）：删内联宽度后中栏塌到 34px（app.css 缺宽度定义）；首页→关于先补到「加载态小高度」再长高（about 无缓存）。

**教训**
- 「切换像换页」的根因往往不是时长，而是**每页各自做淡入淡出**。把跨页块抽成同一块「面」+ 矩形补间，观感立刻变成「区域变形」。
- 量「目标几何」前先问一句：**祖先此刻是否也在补间？** 同步量测只会量到起步值；钉终值 → 量 → 钉回是通用解法。
- `Transition` 的 `*-active` 类是 transition 的「整条覆盖」，不是叠加；包住补间元素时必须把几何属性一并写全或干脆不包。

**遗留**
- `blog ↔ kb` 方向的中区补间**未在 headless 下验证**：`KbView` 由 `v-if="auth.isAuthor"` 控制（`Desktop.vue`），headless 里是访客 → 无 `.k-mid` 可量；需作者登录环境手测。
- 展示页 `.sc-frame` 高度目前固定为 `calc(100vh - --tb-h - …)`；若后续希望它随内容自然高度（与博客中区完全同口径），需再讨论是否放弃「整屏 frame」的视觉。

## 2026-11-01 —— 第54轮：博客↔知识库动效三处缺陷（残边出屏 / 内容与几何重叠 / 上弹残留）

用户 3 点反馈：① 首页→知识库时左右栏「没有完整移出屏幕，会在边界出现」；② 中区内容「变完才出现」，且首页未加载时区域较小、内容到达后突然变大；③ 博客→知识库有遗留动画，知识库三栏会「向上弹一下」。

**A. 根因（全部用 CDP 逐帧采样确认，Edge 1440×900、author 登录、items=3）**

| 现象 | 实测 | 根因 |
| --- | --- | --- |
| 双栏残边 | blog→kb 终态 `.b-left` 右边缘 93、`.layer-blog` 左边界 89（kb→blog 反向 `k-left` 右边缘 5） | 出屏位移只写 `±(100% + --split-w)`＝只离开**舞台**；舞台居中定宽，图层边界离视口还有一段（blog 16 / kb 89） |
| 内容变完才出现 | `.mid-body` 透明度在补间中恒 0，`transitionend` 后才回升 | `mid-morphing` 挂到补间结束（`transitionend(height)`）才摘 |
| 未加载时区域小 → 突然变大 | 未加载态 `.blog-main` 177（继承「30px 内边距的小 spinner」），数据到达后一帧到 790 | ① 重挂载时 `blog.load()` 立刻 `loading=true`，把列表换成小占位，中区正好在此时量目标矩形；② 加载占位本身没有高度 |
| 三栏上弹 | kb→blog 第 16ms：`padding-top` 90 → 0，三栏 y 90 → 0 | `.layer-kb` 的 `padding-top` 与过渡只写在 `.desktop[data-mode=kb]` 状态规则里，退出该状态时规则消失 → 瞬间回弹 |

**B. 修复**

- `styles/app.css`
  - `.desktop` 新增 `--edge-x:calc((100vw - var(--sw)) / 2)`（舞台边界到视口的距离）。所有「整栏移出」改为
    `±(100% + var(--split-w) + var(--edge-x))`：`.k-left/.k-right` 基础隐藏态、`.desktop[data-mode=kb] .b-left/.b-right`。
  - `.layer-kb` 的 `padding-top` 与过渡**移到基础规则**（基础值＝博客内容顶距 `--tb-h + 16px*--mgap`），
    kb 态只覆盖数值（`16px + …`）；两层三栏切换起点同高，退出时也沿同一条过渡回落。
  - `.mid-face` 过渡追加 `opacity var(--dur-mid) ease`：离开的面（blog→kb 的 `.blog-main`）淡出，不再瞬消。
- `composables/useMidMorph.ts`
  - `mid-morphing` 改为在 `--dur-fast`（180ms）后摘除（`revealTimer`），内容随即以 `--dur-mid` 淡回；
    `finish`（`transitionend(height)` / `dur + 80ms`）只负责释放 width/height/flex/overflow。
  - 新增 `morphToken`（`WeakMap<HTMLElement, number>`）代次守卫：连续切换时旧定时器不得把新补间提前显形。
- `blog/BlogView.vue`、`blog/BlogShowcase.vue`：三栏 ↔ 展示方向的 `b-left/b-right`、`.sc-side` 的 transform 同样补 `± var(--edge-x,0px)`。
- `stores/blog.ts`：`load(opts?: { silent?: boolean })` —— silent 时不动 `loading` 位、不清列表，用于「已有数据时的静默刷新」。
- `blog/BlogMain.vue`：`onMounted` 有 `items` 时走 `load({ silent:true })`；首页加载占位从内联 `style="padding:30px"`
  改为 `.bm-loading`，撑住一块信息流的高度（`min-height:min(46vh,420px)`，实测 3 卡片网格 ≈ 416px @1440×900），居中 spinner。

**验证**

- CDP 逐帧采样（Edge headless + `Page.bringToFront` + `Emulation.setDeviceMetricsOverride(1440×900)`）：
  - blog→kb 终态：`.b-left` 右边缘 4 < `.layer-blog` 左边界 89（裁剪盒内无任何像素）、`.b-right` 左边缘 1466 > 图层右边界 1351；三栏 y 74 → 90 平滑、`padding-top` 74 → 90。
  - kb→blog：`.k-left` 右边缘 −11、`.k-right` 左边缘 1451（均在视口外）；`padding-top` 90 → 79.7 → 75.2 → 74.2 → 74（**不再瞬跳 0**）；两栏 y 74 与博客三栏一致。
  - 内容重叠：kb 中栏 `.mid-body` 透明度 `0.24 → 0.7 → 0.94 → 0.99`（180ms 后即开始回升，矩形仍在补间）；博客中栏 `0.24 → 0.5 → 0.9 → 0.99`。
  - 加载态：冷启动 `.blog-main` 510（原 176）→ 790；「items 清空 + 关于→首页」898 → 866 → 833 → 797 → 790（原为 454 → 790 一帧跳）。
- `npm run build`（`vue-tsc --noEmit` + `vite build`）exit 0（12.46s，仅既存 chunk>800kB 告警）；`npm run test` 5 files / 49 passed。

**教训**

- CSS 过渡的「位置」比「数值」更容易出错：写在状态规则里就等于「只在该状态有过渡」，退出时属性瞬间回弹。
- 「移出屏幕」与「移出容器」是两件事：居中定宽的舞台里，`-100%` 只到舞台外；要靠「舞台到视口的距离」补齐。
- 量目标矩形前先确认「此刻渲染的是不是终态内容」：加载态要静默刷新或给占位撑高度，否则补间一定补到小矩形。

**遗留**

- 冷启动（`items` 为空）时中区仍会从占位高度（≈510）长到真实高度（790）——那是「内容到达」的布局增长，不是补间；若要完全消除需引入骨架卡（同槽位占位），本轮未做。
- `--edge-x` 依赖 `--sw`：两模式切换瞬间 `--sw` 已取终值，因此只可能「推得更远」，不会残留；若后续新增第三种模式，需同步检查该变量。

## 2026-11-01 —— 第55轮：中区残影 / 纯白闪 / 蓝框裁切（附用户手绘截图）

用户 4 点反馈（第 4 点「清除决策记录文档」属破坏性操作，与 `AGENTS.md` §1 记忆库必需件冲突，**待确认后再执行**）：① 知识库→博客首页、首页→展示页切换时中区有残影，首页→关于反而没有；② 中区切换时会出现「纯白的画面」，渐隐渐显要流畅；③ 截图蓝框内存在一条隐形裁切带——超长内容没到屏幕边缘就被切掉，两栏滑出也在蓝框外围就消失。

**A. 根因（CDP 慢放 4x + `setTimeout` 采样确认；`Emulation.setDeviceMetricsOverride(1440×900)`、author、items=3、showcase=1）**

| 现象 | 实测 | 根因 |
| --- | --- | --- |
| 残影（kb→blog / show→home） | 旧面 `opacity` 在 0.18~0.72s 内渐隐，与 35% 的新面同时可读 | 「面」的交接用了**淡出**。任何长度的淡出都会让旧内容透过还在半透明的新面显示＝双曝光 |
| 首页→关于无残影 | 两者是同一块 `.blog-main` 内的内容互换，几何不变 | 没有新旧两块面并存 |
| 纯白闪（进入 kb、进入 show） | `km` 起始 `opacity` 直接是 1（应为 .35）；`sf` 正常 .35 | `.mid-face.mid-morphing` 特异性 (0,2,0) **永远输给** `.desktop[data-mode=kb] .k-mid` (0,3,0) → 面恒不透明，内容未回时就是一块满不透明纸白 |
| 切回首页 iframe 残影 | `sf` 全程停在 `opacity:1` | `.bv-dir-back .bv-swap-leave-to .sc-frame` 写在 BlogView 的 scoped CSS 里 → 追加 `[data-v-…]`，而 `.sc-frame` 不是 BlogShowcase 的根元素、拿不到父 scope id，规则**永不命中** |
| 蓝框裁切 | kb 态 `.layer-blog` 为 `[89,0,1262,878]`（舞台宽 1262 + `bottom:22px`） | ① `.layer-blog` 只在 blog 态铺满视口，kb 态退回舞台宽 → `overflow-x:hidden` 在视口内 89px 处切掉滑出中的整栏；② `.stage-wrap{bottom:22px}` 让滚动内容在距屏底 22px 处就被裁 |

**B. 修复**

- `styles/app.css`
  - `.stage-wrap`：`bottom:22px → 0`。
  - `.layer-blog`：**两种模式都** `width:100vw; min-width:100vw; margin-left:calc(50% - 50vw)`（裁切盒恒等于视口）。
  - `.k-mid`、`.desktop[data-mode=kb] :is(.blog-main,.ab-card,.sc-frame)`：`opacity` 过渡改 `0s linear`（旧面瞬失；宽高过渡保留）。
  - `.desktop[data-mode=kb] .b-left/.b-right`、`.k-left/.k-right` 的淡出延迟到 `calc(var(--dur-page)*.62)`——栏要「看得见地滑到屏幕边缘」再消失。
  - `.b-left,.b-right` 进入淡入 `--dur-page → --dur-mid`。
  - 新增（置于所有模式规则之后）：`.desktop .mid-face.mid-morphing{opacity:.35;…}`，把特异性抬到 (0,3,0)。
- `blog/BlogView.vue`（scoped）
  - 删除 `.bv-swap-leave-to{opacity:0}`（整层淡出＝残影来源）。
  - fwd 方向：`.blog-main/.ab-card` 瞬失；`.b-left` 滑出 + 末端淡出；**`.b-right` 用 `--dur-fast` 快淡**（它会被 35% 半透明的 frame 盖住）。
  - back 方向：`.bv-swap-leave-to :deep(.sc-frame)` 瞬失（非根元素必须 `:deep()`）。
- `composables/useMidMorph.ts`：`morphMid` 两处提前返回补 `el.style.transition = ''`（否则该面永久失去过渡）。
- `docs/design/4-frontend/motion-design.md` 升 **v1.7**（§3.2 v1.7 四条修订 / §3.2.1 #8「旧面瞬失 + 新面 35% 起亮」#9「特异性与 `:deep()`」/ §5.2 #9「裁剪盒恒等于视口」/ §8 四条自查）。

**验证**

- CDP 慢放实测（`--dur-page` 临时改 2.4s）：
  - kb→blog：`t=19 (19ms) bm=.35 / km=0` → 0.35 持到 504ms → .41 → .742 → .968 → 2.4s 归 1；`km` 全程 0；宽度 640→786 连续补间。
  - blog→kb：`t=16 km=.35` → .634 → .998 → 1；`bm` 全程 0。
  - home→show：`bm` 62ms 即 0（瞬失），`sf` .418 → .75 → .969 → 1，`br` 503ms 归 0，`bl` 保持 1 到 62% 行程才淡。
  - show→home（`:deep()` 修复后）：`sf` 62ms 即 0（修复前全程 1）；`bm .35 → 1`。
  - 裁剪盒：kb 态 `layer-blog=[0,0,1440,900]`、`stage=[89,0,1262,900]`；kb 态 `.b-left` x=-311、`.b-right` x=1451（越出 1440）——原 `[89,0,1262,878]` 的蓝框消失。
- 截图目视：blog→kb 280ms 是 35% 淡紫卡（能透出新面淡字，无旧内容）、1600ms 已是完整 kb；home→show / show→home 300ms 均无 iframe 残影。
- `npm run test` 5 files / 49 passed；`npm run build`（含 `vue-tsc --noEmit`）exit 0。

**教训**

- 透明度的**层叠**比时长更致命：只要新旧两块面同时存在且都 <1，就一定会被读成残影。想「柔」只能靠「新的从低透明度长起」，不能靠「旧的慢慢走」。
- CSS 特异性要按「对手是谁」算：`.desktop[data-mode=kb] .k-mid` 是 (0,3,0)，压它的规则必须同档位、且在源码更后。
- Vue scoped CSS 只给**子组件根元素**打父 scope id；要命中子组件内部元素必须 `:deep()`，否则规则静默失效（没有报错，最难查）。
- 「舞台」不等于「屏幕」：任何 `overflow:hidden` 容器都会在舞台边界切掉滑出动画，滚动容器的裁剪盒必须恒等于视口。

**遗留**

- 第 4 点「清除决策记录文档」未执行：`project-memory/03-决策记录.md` 是 `AGENTS.md` §1 规定的记忆库必需件，删除或清空都会破坏记忆协议；待用户确认「删除 / 清空 / 压缩成摘要表」。
- 慢放验证是在 `--dur-page` 4 倍速下做的，真实 0.72s 下 35% 的停留更短；若后续觉得「入场偏软」，可以调 `.mid-morphing` 的起始透明度，但**不要**把旧面改回淡出。

## 2026-11-01 —— 第56轮：决策记录压缩 / 中区整块显隐 / 三栏进入重排 / 设置结构改造

用户 5 点（第 4 点「知识库导航重构」为架构级，先与用户对齐后再实施）：

1. **决策记录压缩**：明确选「A，压缩成摘要表」。
2. **中区内容渐隐渐显必须是「整块区域」**，而不是零散元素各自淡入淡出。
3. **初始页 → 博客首页**：左右栏不是渐显、中区要从下往上移动；三栏显示层级要在银河之上。
4. **知识库导航重构**（记录/收集/LLMwiki 改为「左栏只到文件夹 → 中栏像文件资源管理器 → 点条目进二级页」）—— 待实施。
5. **设置结构调整**：① 个性化去掉「知识库布局」，配置进「博客配置 → 博客」；博客配置去掉「侧栏筛选显隐」「文章阅读」；
   ② 「侧边栏管理」提级到左侧 nav 的「博客配置」与「账号」之间；③ 中区带 tab 切换的，tab 置顶。

**A. 根因**

| 现象 | 根因 |
| --- | --- |
| 中区内容「不是整块在渐隐渐显」 | `BlogMain.vue` 的 `<Transition name="post">`：新旧内容各做 `opacity` 补间 + 离场者绝对定位 → 一半旧内容在淡出、一半新内容在淡入，叠加在 `.mid-body` 的全块透明度之上 |
| 左右栏「不是渐显」 | `BlogView.vue` 的 `.bv-live .b-left/.b-right` 同时补间 `translateX(120px)` 与 `opacity`，横移抢走视线 |
| 中区「不是从下往上」 | 中栏位移只有 `translateY(18px)`（@900 高≈18px），读作「轻浮一下」而不是「抬入」 |
| 三栏「不在银河之上」 | `.stage-wrap` 无 `z-index`，被 `.blog-hero`（z60）整层盖住；只有把舞台抬到 60 与 70 之间，三栏才是「浮在银河上方显形」 |

**B. 修复**

- `project-memory/03-决策记录.md`：压缩为 49 行摘要表（`ADR | 主题 | 关键结论 | 轮次 | 状态`，最新在前）+ 文末「现行硬约束 10 条」；同步 `INDEX.md` 的 03 行说明。
- `composables/useMidMorph.ts`：新增 `BODY_FADE='mid-body-fade'`；**新旧矩形相同**时不再早退，只挂该类（内容整块 `--dur-fast` 隐去、几何不动、`--dur-mid` 显形）；几何补间路径开头清该类，`finish()` 一并清理。
- `blog/BlogMain.vue`：删除 `<Transition name="post">` 与 `.post-enter/.post-leave` 三条规则（内容显隐只走 `.mid-body`）。
- `styles/app.css`：`.desktop .mid-face.mid-body-fade .mid-body{opacity:0;transition:opacity var(--dur-fast) ease}`。
- `blog/BlogView.vue`：`.bv-live .b-left/.b-right` 只留 `opacity`（去横移）；中栏位移改 `translateY(calc(7vh * (1 - var(--hp-mid,0))))`（@900≈63px）。
- `styles/app.css`：`.desktop[data-hero-on] .stage-wrap{z-index:65}` + `.desktop[data-hero-on] .layer-blog{pointer-events:none}`（三栏压在银河之上，滚轮/拖动/点击仍交给封面）。
- 设置结构：`SettingsTab` 加 `'sidebar'`、`BlogTab` 去 `'sidebar'`、`PersonalTab` 去 `'kb'`；`SettingsNav` 在「博客配置」与「账号」之间插入「侧边栏管理」；`SettingsPanel` 的 `AUTHOR_ONLY_TABS` 加 `sidebar`、个性化子 tab 减为 3 个、删「知识库布局」区块与 `applyKbSide`；新增 `components/Ui/SettingsSidebar.vue`（侧栏三套方案 + 组件配置 + 图层4 大窗，原 `SettingsBlog` 的 sidebar 分支整体迁出）；`SettingsBlog` 新增「知识库舞台」区块（`ui.pad` + `ui.cols.bl/br`）、删除「侧栏筛选显隐」「文章阅读」；`SettingsPreview` 的侧栏分支改判 `ui.settingsTab === 'sidebar'`、知识库布局预览随配置迁入博客分支；`.set-subtabs/.set-subtab` 提到 `app.css` 全局并加 `position:sticky; top:0; z-index:5`（吸附 `.set-panel-embed`）+ 半透明表面 + 背景模糊。
- 文档：`motion-design.md` 升 **v1.8**（§3.1 三栏进入三行改写 + v1.8 注 / §3.2.1 #10「内容显隐唯一入口」/ §8 两条自查）；`page-structure-and-effects_v1.0.md` §6 设置入口改为 12 tab 并补第56轮结构调整说明。

**验证**

- `npx vue-tsc --noEmit` exit 0；`npm run test` 5 files / 49 passed；`npm run build` exit 0（仅既有 chunk 体积告警）。
- 本轮无可用本地 dev server / CDP（5173 / 9222 均未监听），**视觉未做 CDP 采样**；动效与设置改版仅静态验证。若需慢放复核，需先起 dev server + CDP。

**遗留**

- 第 4 点「知识库导航重构」未实施，待确认两点：① 收集 / LLMwiki 的「文件夹」是**新后端实体**还是**本地伪分组**（后者换设备会丢）；② 记录「未归类」桶是否保留。

**教训**

- 「整块区域」是一个**语义**而不是时长：只要新旧内容各自补间透明度，用户就会读成「内容在零散变化」。交叉淡入在中区里没有位置。
- 层级与动效要一起定：元素「渐显」时如果还被上层整层遮挡，看起来就是「根本没渐显」——先确认 z 序，再调曲线。

## 2026-11-01 —— 第57轮：知识库导航重构（文件夹 → 文件浏览器 → 二级页 + 拖拽归类）

用户对第 56 轮遗留第 4 点的四点答复：**① 做真实子目录 ② 没有归属的要一个固定「未归类」 ③ 保留已发布/未发布两区 ④ 可以把中间区域文件拖动到左侧文件夹归类**。

**A. 决策（ADR-51）**

- 三组（记录 / 收集 / LLMwiki）统一为「**左栏文件夹 → 中栏文件浏览器 → 点条目进二级页**」。左栏不再既当目录又当操作面板。
- 记录：文件夹仍是**作者层元数据**（`localStorage['boke-kb-folders']`），归属存 `documents.doc_meta.folder`——不动 `rel_path`，移动零成本；左栏保留**已发布 / 未发布两区**，每区各列同一批文件夹。
- 收集 / LLMwiki：按用户要求做**真实子目录**（`settings.collect_dir` / `settings.llmwiki_raw_dir`），归属即磁盘路径。
- 固定「未归类」：每组一个，不可删不可改名；空 `folder` 与「删文件夹后残留的历史 id」都归到它，保证条目不丢。
- Wiki 移动会改 `doc_id`（`uuid5(绝对路径)`）→ 必须**迁移派生索引**，绝不「删除 + 重新摄入」（embedding 可能是远程付费接口）。

**B. 后端**

- 新增 `server/app/knowledge/fs_folders.py`：收集/LLMwiki 共用的真实子目录安全层（段名清洗 `safe_seg`、归属推导 `folder_of`、`resolve_dir` 越界拒绝、`sub_dirs` 递归列目录带 `count`、`make_dir`/`remove_dir`（只删空目录）、`unique_path` 同名加 ` (2)`、`move_file`）。
- `collect_service.py`：`list_collects()` 带 `folder`；新增 `list_folders/create_folder/delete_folder/move_item`；`save_upload(..., folder)` 用 `resolve_dir` + `unique_path`。
- `llmwiki_service.py`：`list_wiki_docs()` 带 `folder`；新增 `list_wiki_folders/create_wiki_folder/delete_wiki_folder/move_wiki_doc` + `_migrate_doc_id`（UPDATE `llmwiki_docs` / `chunks.doc_id` / `fts5_wiki_raw` / `index_manifest`，并改写 `chunks.meta.source_id/source_path`）+ `_migrate_wiki_entry`（改已编译词条 frontmatter 的 `id/source_doc_id`）。
- **修 `ingest_item` 的拍平缺陷**：原实现无条件把文件复制到 `raw/<name>` 根目录，导致「指定文件夹导入 / 重摄入」丢掉子目录归属且留下重复文件。改为**已在 raw 树内则原地摄入**，外部文件才复制进库。
- `_origin_of` 改为在 `collect_dir` 内 `rglob` 递归查找（子目录里的收集文件也要能判出血缘）。
- 路由：`collect.py` 增 `GET/POST/DELETE /folders` + `POST /move`、`upload_collect(..., folder: str = Form(""))`；`llmwiki.py` 增 `GET/POST/DELETE /folders` + `POST /docs/{doc_id}/move`、`ingest_files(..., folder)`。
- 新增 `server/tests/test_kb_folders.py`：3 例（收集文件夹 CRUD / 目录名穿越清洗 / Wiki 移动后派生索引保留）。

**C. 前端**

- 新增 `web/src/kb/KbExplorer.vue`：中栏文件浏览器——面包屑（组 / 发布态 / 文件夹）+ 条目数 + 搜索（名称/分类/标签）+ 排序（记录＝更新时间·名称；词条＝更新时间·名称·分块数；收集＝名称·大小）+ 列表/网格切换；收集另有格式 chips；记录行内右键菜单（打开文件位置 / 删除，均二次确认）；待编译词条行内「编译」。
- `KbLeft.vue` 重写：**只列文件夹**。记录两区各列 `kb.folders` + 固定「未归类」（`countRec` 只算该状态）；收集/LLMwiki 列真实子目录 + 未归类，支持新建/删除（删除只允许空目录，失败原因 toast）。`.fdir` 兼作拖拽落点（`dragover/dragleave/drop`，`dropKey` 高亮），**只接受同组**；上传/导入落点改取当前文件夹。
- `KbMid.vue`：记录新增 `kb.recFolder !== null` 分支渲染 `KbExplorer`，否则引导空态；编辑器/阅读器加返回按钮（`dirty` 先确认再 `closeDoc`）；收集去掉旧网格、`!selCollect` 时渲染浏览器；wiki 「阅读」tab 未选中词条时渲染浏览器，`wr-head` 加返回。
- `stores/kb.ts`：新增 `recFolder/recState/collectFolders/collectFolder/wikiFolders/wikiFolder/drag` 与 `recFolderDocs/collectFolderDocs/wikiFolderDocs`；新增 `loadCollectFolders/loadWikiFolders`、`create*/delete*Folder`（返回错误串）、`moveCollect/moveWiki`、`openRecFolder/closeDoc/openCollectFolder/openWikiFolder/startDrag/clearDrag/selectWiki`；`moveDocFolder` 返回布尔；`wikiSel` 改以 **id** 为键（同名文件可跨文件夹重复）；`save()` 补 `folder`（修「保存已归档文档丢归属」）。
- `api/collect.ts` 重写（folders CRUD + `move` + 上传带 `folder`）、`api/llmwiki.ts` 补 folders/move/导入带 folder、`api/client.ts` 的 `upload` 增 `fields`、`api/types.ts` 的 `CollectFile/WikiDoc` 增 `folder` + 新增 `FolderNode`、`Icon.ts` 增 `grid/sort`、`TopBar.vue` 命中词条改按 id 查找。

**验证**

- 后端：`server/.venv` 下 `test_kb_folders.py + test_lineage_p5.py` 7 passed；全量 **187 passed**（157s）。注意：系统 `python` 缺 `frontmatter`，必须用 `server/.venv/Scripts/python.exe`。
- 前端：`npx vue-tsc --noEmit` exit 0；`npm run test` 5 files / **49 passed**；`npm run build` exit 0（仅既有 chunk 体积告警）。
- 修复过程中的一处类型问题：Pinia getter 内引用另一个 getter（`s.domainDocs`）会打断 state 类型推断 → `recFolderDocs` 改调普通函数 `byDomain(docs, domainSel)`。

**遗留**

- 未做浏览器实机点选（本轮无 dev server / CDP），拖拽与列表/网格为静态验证。
- 收集/LLMwiki 的文件夹暂只支持**顶层**新建（`FolderReq.parent` 已预留，UI 未暴露二级创建）。

## 2026-11-02 —— 第57轮补正：中栏统一顶栏 / 设置子页签上移 / 知识库三栏层次 / Hero 左右同步

用户对第 57 轮的 5 点验收意见：**① 顶栏的文字描述删掉 ② 记录二级页保持现状 ③ 设置子 tab 范围是全部带 tab 的页 ④ A，在设置的显示添加设置项 ⑤ 侧边栏左右的动画不一样**。

**A. 决策（ADR-52，补充 ADR-51）**

- 中栏顶栏只放「能操作的东西」：面包屑 + 计数、搜索、排序、视图、组内动作；标题与说明文字全部删除（说明文字属于空态引导，不属于浏览器顶栏）。
- 顶栏做成受控组件 `KbTopBar`，动作以事件回给 `KbMid` 的既有 handler（保留 toast 与隐藏 input），避免把上传/新建逻辑搬两遍。
- 二级页（记录编辑器/阅读器、收集预览、Wiki 词条阅读）**原样保留**：自带返回与内容操作，不属于「浏览器顶栏」。
- 设置子页签**一次性上移**到中栏顶栏（`SettingsTopBar`）；页签定义收敛为单一来源 `settingsTabs.ts`，面板与顶栏共用 `resolveSettingsTab`，无子页签的分类保持零高度。
- 知识库三栏可读性走用户方案 A（左冷深 / 中最亮 / 右次之），新增可调项 `ui.kbDepth`：只在底色上叠冷蓝，文字变量完全不参与。
- Hero 左右不一致的根因是进入时序错峰（右栏比左栏晚 0.12s），改为同起点、中栏后补。

**B. 前端改动**

- 新增 `web/src/kb/KbTopBar.vue`：`group/wikiTab/browsable/mapAvailable/mapNodes` 入参，`new/upload/web/import/update:wikiTab` 出参；模板为 `.mid-top` → 面包屑 → 组内页签（仅 Wiki）→ 搜索 → 格式下拉（收集）→ 排序 → 列表/网格 → 动作；`browsable=false`（词条阅读 / 地图 / 时间线）时只留页签与导入。
- `KbExplorer.vue` 精简为**纯列表体**：删掉本地 `q/view/sort/crumbs` 与 `.kbx-head/.kbx-tools/.kbx-chips`，搜索/排序/视图改读 `kb.browse[group]`，数据源改读 `recFolderDocs/collectFolderDocs/wikiFolderDocs`（计数因此与列表恒一致）。
- `stores/kb.ts`：新增 `BrowseGroup/BrowseSort/BrowseView/BrowsePref` 与 `browse` 状态（按组独立 `q/sort/view`，可持久生效）+ `setBrowseQ/setBrowseSort/setBrowseView`；三个 `*FolderDocs` getter 变为「过滤 + 排序」数据源（保留 getter 名，避免 getter 互引打断 state 类型推断）。
- `KbMid.vue`：记录 / 收集 / Wiki 三处接入 `KbTopBar`，删除 `.wiki-top/.wiki-sub` 等标题描述块；设置分支改为 `SettingsTopBar + SettingsPanel`；新增 `newRecDoc()`（落在当前记录文件夹，未选文件夹落根）。记录二级页 `.kb-ed-head` / `.reader-top` 未改。
- 新增 `components/Ui/settingsTabs.ts`（`PERSONAL_TABS/AI_TABS/BLOG_TABS/SIDEBAR_TABS` + `AUTHOR_ONLY_TABS` + `resolveSettingsTab`）与 `components/Ui/SettingsTopBar.vue`（按顶级分类取页签组，点击写回 store）。
- `SettingsPanel.vue` / `SettingsBlog.vue` / `SettingsSidebar.vue` / `ReaderSettingsDialog.vue`：删除 4 处 `.set-subtabs` 渲染与本地页签数组，改为顶栏子页签；读者设置弹窗补 `SettingsTopBar`（否则弹窗内会退化成无页签）。
- `app.css`：删除全局 `.set-subtabs/.set-subtab`（含 sticky），新增 `.mid-top` 系列（`.mt-crumbs/.mt-count/.mt-tabs/.mt-tb/.mt-search/.mt-sel/.mt-view/.mt-act`）；`.k-left/.k-right` 底色追加 `color-mix(--surface-2, #2A3A7A var(--kb-depth-l/r))`。
- `ui.kbDepth` 全链路：`stores/ui.ts`（state 默认 50 / `ThemeSnapshot` / `normalizeSnapshot` / `setKbDepth` / `captureTheme` / `persist` / `applyTheme` / `restore`）、`theme/appearance.ts`（输出 `--kb-depth-l` 0~10% 与 `--kb-depth-r` 0~6%）、`App.vue`（watch 数组加 `ui.kbDepth`，否则滑杆不生效）、`SettingsPanel` 的「个性化 → 显示」新增滑杆与说明。
- `blog/heroTiming.ts`：`rightInStart` 0.56 → 0.44（与 `leftInStart` 同步），`midInStart` 0.68 保留「两翼 → 中心」节奏。

**验证**

- `npx vue-tsc --noEmit` exit 0；`npx vitest run` 5 files / **49 passed**；`npm run build` exit 0（仅既有 chunk 体积 / 动态导入告警）。
- 过程中 `vite build` 失败过一次：`SettingsTopBar.vue` 首行缺 `<script setup lang="ts">`，首行注释到 `</script>` 之间被当作模板文本解析（`vue-tsc` 不报、只有构建暴露）；补上开标签后通过。

**遗留**

- 未实机验收（本轮无 dev server / CDP）：初始页点击/滚轮、顶栏单行布局、设置页子页签位置（含读者设置弹窗）、`kbDepth` 滑杆即时生效、Hero 左右同步。
- `theme/appearance.spec.ts` 已补 `--kb-depth-l/r` 断言（0 → `0.00%`、50 → `5.00%/3.00%`、100 → `10.00%/6.00%`，且不改 `--ink`）；单独跑 10 passed，未重跑全量。


## 2026-11-02 —— 第58轮：删除 kbDepth 改「框」分栏 / 左栏两总览大文件夹 / 已发布时间线 / LLMwiki 图谱常驻 / 文件类型优先 LLM

用户对第 57 轮补正后的 5 条拍板：**① 切换（记录/收集/LLMwiki/设置）保留现状 ② `ui.kbDepth` 直接删掉 ③ 总览就是已发布就是一个大的文件夹，不需要有什么太大的改动 ④ 日志数据不需要了 ⑤ 文件类型能够让 LLM 处理是最好的**。

**A. 决策（ADR-53，部分取代 ADR-52）**

- 三栏可读性不再用冷色叠底（第 57 轮方案 A 会让面板发灰），改用**一圈可见描边**把「导航 / 内容 / 详情」划开；可点击性靠框的三态表达（静止实线 → hover 加深 → 选中品牌描边 + 左侧品牌竖条）。
- 记录左栏去掉「已发布/未发布两区」的重复分区：置顶**两个总览大文件夹**（跨文件夹聚合），下面是唯一的文件夹列表 + 固定「未归类」；组切换（记录/收集/LLMwiki/设置）保持现状。
- **时间线只属于「已发布总览」**（按年月分组，组内固定按更新时间倒序）；其他状态可用但自动回落列表。
- **LLMwiki 不做时间线、不做日志**，图谱常驻（数据不足时页内空态 + 「重建图谱」，避免误以为功能不存在）。
- 文件类型优先交 LLM：文本类保留原生预览（md/txt/html/web），pdf/docx/xlsx/pptx 走「后端提取 → LLM 编译 → 阅读整理正文」，不在前端逐种造渲染器。

**B. 前端改动**

- `stores/ui.ts`：`ThemeSnapshot` 的 `kbDepth` 字段、`normalizeSnapshot` 的归一化、state 默认值与 `setKbDepth`、`captureTheme/applyTheme/persist/restore` 全部移除。
- `theme/appearance.ts`：`AppearanceInput` 去 `kbDepth`，删除整段「4.5) 知识库三栏层次」，不再下发 `--kb-depth-l/--kb-depth-r`。
- `App.vue`：watch 数组去掉 `ui.kbDepth`（外观变量唯一触发点保持一致）。
- `components/Ui/SettingsPanel.vue`：删除「知识库三栏层次」整块（滑杆 + 说明）。
- `theme/appearance.spec.ts`：fixture 去 `kbDepth`；原「随 kbDepth 线性缩放」测试改为反证断言「不再下发 `--kb-depth-l/r`」，防回流。
- `styles/app.css`：新增根令牌 `--kb-frame: color-mix(in srgb, var(--ink) 14%, transparent)`；`.kcol` 改 `border:1px solid var(--kb-frame)`；`.k-left/.k-right` 删除冷色叠底、恢复继承 `--surface-2`。
- `kb/KbLeft.vue`：记录区改为「两个总览大文件夹（已发布/未发布）+ 唯一文件夹列表 + 固定未归类」，整块缩进重排；`.fdir` 一套样式重写（实线框 → hover → 选中品牌框 + `inset 3px` 左竖条、`.fdir.big` 总览、`.fdir.drop` 拖拽落点）；左栏按钮补统一 `:focus-visible` 焦点环。
- `stores/kb.ts`：新增哨兵 `REC_ALL='__all__'`、`recState` 三态、`recFolderId` getter（总览/未归类都映射成根落点）、`openRecAll`；`BrowseView` 增 `timeline`。**顺带修一处运行时隐患**：原 `recState: 'pub' | 'priv' | 'all' as ...` 里的 `|` 是位或、字符串参与运算得 `0`，实际初始值不是 `'all'`，改为正常字面量断言。
- `kb/KbTopBar.vue`：面包屑两层（组 → 总览/文件夹）；「已发布（全部）」时暴露时间线按钮（`clock` 图标）。
- `kb/KbExplorer.vue`：新增 `timelineGroups`（`updated_at.slice(0,7)` 年月分组 + 组内固定更新时间倒序）与 timeline 分支；空态文案按 pub/priv/all 区分。
- `kb/KbMid.vue`：`wikiTab` 收敛为 `'read' | 'map'`，删除时间线相关分支与过期注释；图谱依赖简化为 `wikiDocs.length || hasDomains`，常驻并带空态「重建图谱」。

**验证**

- `npx vue-tsc --noEmit` exit 0。
- `npx vitest run`：5 files / **50 passed**（含新增反证断言）。
- `npx vite build` exit 0（1474 modules，仅有既存的 settings.ts 动态/静态混合导入告警）。

**遗留**

- 未实机验收（无 dev server / CDP）：三栏框观感、`.fdir` 三态、设置页页签尺寸、时间线分月显示需人工看一眼。
- P1 仍未实施（已在设计稿列出）：中栏右键新建文件夹/重命名/移动、多级文件夹树、图谱交互层、文件类型 LLM 提取链路统一入口。


## 2026-11-02 —— 第59轮：左栏两区恢复 / 三栏边界三层令牌 / 左右换套动画一致 / Hero 零渐显 / 中区面恒不透明

用户基于第 58 轮实机观感的 5 条修正（原文）：**① 记录中左侧需要有已发布和未发布 ② 三栏可读性不是只用框区分，我的意思是要有区分度，知道组件的边界，区域的边界等等，方便阅读识别 ③ 侧边栏组件的管理，左栏和右栏组件改变的动画当前是不一致的，我需要让右侧的移出、插入动画和左侧都一样。排查类似问题：就是同类型的实现却效果不一致 ④ 初始页，左右栏进入的方式不是从屏幕外进入的，当前是渐显的，我不需要渐显；中间区域的出现也有渐显，我要的效果不需要有渐显的效果 ⑤ 进入博客后，切换页面时，中间区域的内容是渐隐和渐显的，但中区背景是白色，内容渐隐渐显会变灰色。我只需要内容消失，背景颜色不会改变**。

**A. 决策（ADR-54，部分取代 ADR-53 / ADR-49 / ADR-50）**

- **左栏恢复「已发布 / 未发布」两区**：第 58 轮的「唯一文件夹列表」在实机上导致「找不到未发布那批文件夹」，故恢复两区；但用「区标题行 = 总览大文件夹 + 区下缩进文件夹 + 2px 竖向引导线」的新层级语言，避免读成「同一批文件夹列两遍」。
- **边界从「一层框」升级为「三层令牌」**：`--kb-frame`（栏与栏）/ `--kb-inner`（栏内区块）/ `--kb-tile`（可点块浅底），全部 `color-mix` 自 `--ink`，深浅主题自动跟随。
- **中区「面」永不改 opacity**：半透明白面会让舞台底色透上来，用户读作「背景变灰」；现在背景色与内容显隐彻底解耦。
- **Hero 三栏进入纯位移、零渐显**：左右栏从屏幕外滑入、中区自视口下方抬入、分隔条陡壁（视觉等同硬切）。
- **同类型实现不一致的排查结论**：左右栏换套动画差异的根因是 **CSS 优先级覆盖**，不是类名写错。

**B. 前端改动**

- `styles/app.css`：`--kb-frame` 14% → **20%**，新增 `--kb-inner`（`--ink 9%`）/ `--kb-tile`（`--ink 3.5%`）；`.kcol` 加「贴地影 + 长投影」；`.mid-top` 加底边 + 浅底、`.k-nav` 加底边、`.sec-lab` 加上边（分区标题与上一块分开）；`.mid-face` 删除 `opacity` 过渡、`.desktop .mid-face.mid-morphing` 只保留宽高过渡（**删除 `opacity:.35`**）；新增 `.wgroup{display:flex;flex-direction:column;gap:12px}` 与 `.wgroup>:is(.wset-l-*/ .wset-r-*)`（0,2,0）统一 `transition`；删除 `html[data-fx=low] .widget-c{transition:none}`（低画质档只关 hover 位移）；`.lcard` 补 `transition` + hover（轻抬 + 品牌边 + `--sh-card`）。
- `blog/BlogView.vue`：`.bv-cols.bv-live` 的左右栏改 `translateX(±(100% + split-w + edge-x) * (1 - hp))`（**去掉 opacity**）；中区改 `translateY(100vh * (1 - hp-mid))`（不再 7vh）；`.split` 改 `opacity:min(1, calc(hp-left * 20))`。
- `kb/KbLeft.vue`：新增 `pubDocs/privDocs/releaseZones`；`recFolderOn/pickRecFolder` 增 `state` 参数；模板每区 = `.fzone`（区标题 `.fdir.big`）+ `.fzone-list`（`.fdir.sub` 子行，缩进 + 引导线）；删除旧 `.fdir-split`；子行/区标题的框与浅底按三层令牌分档。
- `kb/KbTopBar.vue`：`folderLabel` 的 `REC_ALL` 分支按 `recState` 显示「已发布 / 未发布」。
- `kb/KbRight.vue`：`.rel-sec` 改为独立块（`--kb-inner` 边 + `--kb-tile` 底 + 10px 圆角）。
- `kb/KbExplorer.vue`：`.kbx-item` 加 `--kb-tile` 底与 `--ink 12%` 边。
- `composables/useMidMorph.ts`：仅订正注释（面恒不透明），逻辑未变。

**C. 根因分析**

- **左右换套不一致**：`.widget-c` 自身后置的 `transition:transform --dur-fast …`（特异性 0,1,0）与 `.wset-r-move/-enter-active/-leave-active`（同为 0,1,0）平级，靠源码顺序取胜 → 右侧 move/enter/leave 被压成 0.18s 且丢失 opacity；左侧 `.lcard` 没有这条规则，所以「右边快、左边慢」。修复：把 transition 写到 `.wgroup>:is(.wset-l-*, .wset-r-*)`（0,2,0），两侧共用同一条声明；同时删除低画质档把 `.widget-c` 过渡整体设 `none` 的规则（它会让换套直接硬切）。
- **切换时背景变灰**：`.desktop .mid-face.mid-morphing{opacity:.35}` 把整块白面压成半透明，舞台底色透上来；同时 `.mid-face` 基础规则里也声明了 opacity 过渡。两处一并删除，面恒不透明。
- **「渐显」**：Hero 期左右栏只改 opacity（中区 `7vh` 抬入也带 opacity），三块都有半透明中间态；改为纯位移后，最终不透明度恒为 1。

**验证**

- `npx vue-tsc --noEmit` exit 0。
- `npx vitest run`：5 files / **50 passed**。
- `npx vite build` exit 0（1474 modules，仅既存 settings.ts 动态/静态混合导入告警）。过程中曾两次因 `BlogView.vue` 的 `translateX/calc` 少一个右括号导致 PostCSS `Unclosed bracket`，补齐后通过 —— **SFC 样式错误只有 `vite build` 能暴露，`vue-tsc` 不报**。

**遗留**

- 未实机验收（无 dev server / CDP）：三栏三层边界观感、两区层级是否清晰、Hero 中区 `100vh` 上抬速度、页面切换背景是否稳定、左右栏换套是否完全一致 —— 需人工看。
- P1 仍未实施：中栏右键新建文件夹/重命名/移动、多级文件夹树、图谱交互层、文件类型 LLM 提取链路统一入口。

## 2026-11-18 —— 第60轮：文件夹右键化 / 预览 PDF·Office / 文字着色 / 页签锚点 / 知识库设计审计

用户基于实机操作提出的 8 条（原文）：**① 我需要编写文章时能够实现这样的字符颜色 ② 左侧区域删除文件夹的确认弹窗，没有完整显示，层级搞错了。我需要你去掉删除叉号按钮，右键后需要出现更改命名，删除，新建文件夹和新建文件等 ③ 在文件夹中时，右侧区域就不要显示目录了 ④ 返回按钮不够醒目 ⑤ 收集中目前不能预览 pdf,word 等常见文件，点进去预览后，右侧区域显示上级文件夹中的所有文件方便切换。如果是 md 文件有目录选项 ⑥ llmwiki 中顶栏的阅读和知识图谱的切换按钮位置会改变，这不好 ⑦ 梳理清楚我知识库的整个想法和设计，写一个文档给我审计 ⑧ 理解我的需求后将上述问题修改和写文档**（附参考截图：荧光标题底 + 粉底红字行内代码）。

**A. 决策（ADR-55）**

- **文件夹操作全走右键**：行内「×」既碍眼又易误删，且「重命名」此前完全没有入口。菜单 = 新建文档 / 上传到此处 / 导入到此处 / 新建文件夹 / 重命名 / 删除；重命名就地输入；上传/导入以右键目标为落点（优先于当前文件夹）。
- **确认弹窗必须 Teleport**：不是 z-index 问题——`.kcol` 的 `backdrop-filter` 会创建 fixed 定位包含块，左栏滚动容器的 `overflow` 再裁剪。
- **右栏页签条件化**：浏览器态不显示目录（没有正文可列）；进入收集文件预览时给「同文件夹」列表；只有 md/txt 才请求正文做目录。
- **收集预览分层**：不逐种造渲染器。PDF 走浏览器原生 iframe；docx/pptx/xlsx 后端零依赖提取文本；其余二进制给下载。承接 ADR-53「文件类型优先交 LLM」。
- **文字着色只用受控语法**：不开启 markdown-it `html:true`、不放开 DOMPurify 的 `style`；用 `==高亮==` 与 `{rose|文字}` 输出固定 class。
- **页签位置**：靠右对齐不是解——地图模式中栏变宽 145px 且工具组消失；必须锚在面包屑之后，且地图模式保留面包屑。

**B. 前端改动**

- `components/Ui/ConfirmDialog.vue`：外层 `<Teleport to="body">` + 注释写明包含块/裁剪根因。
- `kb/KbLeft.vue`：删三组行内「×」；三组行统一 `@contextmenu`；新增 `CtxTarget`/`ctx`（含视口内收）`/renaming`/`renameText`/`pendingFolder`；右键菜单 Teleport（`.fctx` z 900，6 项）；就地重命名（Enter/Esc/blur，`commitRename` 先取值再置空）；记录两区只让被右键行进入编辑。
- `kb/KbRight.vue`：`tocText` 按组取正文 + `showToc`；`showFiles`/`siblings` + 「同文件夹」页签；`watch([showToc, showFiles])` 无页签回落 `ai`。
- `kb/KbMid.vue`：PDF `<iframe :src="collectApi.rawUrl()">` + `.cf-preview.is-pdf`；Office 纯文本 `<pre class="cf-pv-plain">`；旧二进制「下载原文件」；MD 速查补两条；`:browsable="!selWiki"`。
- `kb/KbTopBar.vue`：wiki 页签移到面包屑之后 + 注释。
- `utils/markdown.ts`：`markRule`/`colorRule` + `TEXT_COLORS`，注册在 `emphasis` 之前。
- `styles/app.css`：行内代码粉底红字；`.md-hl` 与 `.md-c-*` 五色；全局 `.back-btn`。
- `api/collect.ts`（`rawUrl` / `renameFolder`）、`api/llmwiki.ts`（`renameFolder`）、`stores/kb.ts`（`renameCollectFolder`/`renameWikiFolder` + 子树前缀同步）。
- 返回按钮三处统一 `.back-btn`（收集详情 / 记录编辑器 / wiki 阅读）。

**C. 后端改动**

- 新增 `knowledge/office_preview.py`：`zipfile` + `ElementTree` 提取 docx/pptx/xlsx 文本（零新依赖）。
- `knowledge/collect_service.py`：`read_preview` 按 `kind` 分流（text/pdf/binary）+ `resolve_file` + `rename_folder`。
- `knowledge/fs_folders.py`：`rename_dir`（拒绝根目录/不存在/同名）。
- `knowledge/llmwiki_service.py`：`rename_wiki_folder` 改名前后快照子树并逐个 `_migrate_doc_id`（**禁止删除+重建**）；`stable_id_for_rel`。
- `routers/collect.py`：`raw_router` + `GET /raw`（`FileResponse`、`mimetypes`、`inline`、`require_author_qs`）+ `POST /folders/rename`；`routers/llmwiki.py` 同名端点；`main.py` include `collect.raw_router`。

**D. 文档**

- 新增 `docs/design/4-frontend/knowledge-base-design-audit_v1.0.md`：定位 / 三条原则 / 信息架构 / 三条流水线 / 数据与索引 / 交互规范 / 视觉与动效 / 缺口与风险（P0 4、P1 5、P2 3）/ 本轮落地 7 条 / 审计问题 5 问。

**验证**

- `npx vue-tsc --noEmit` exit 0；`npx vitest run` 5 files / **53 passed**（markdown 11 条，含新增 3 条着色断言）；`npx vite build` 成功（仅既存 chunk 体积警告）；`pytest` **187 passed**。
- 接口探测：`/api/kb/collect/raw` 未带令牌 → 401；两个 `folders/rename` GET → 405（路由存在且仅 POST）。
- 浏览器实测 PASS：左栏无「×」、右键 6 项菜单、docx 文本预览、右栏「同文件夹」、返回按钮带文字、收集浏览态无「目录」、wiki 页签两模式 x 差 **0px**、无 console 报错。

**遗留**

- 无 PDF 样本，PDF 预览未实测（代码路径为原生 iframe + raw 流）。
- 收集分组暂无 md 样本，「目录页签」只做了代码级验证。

**踩坑记录**

- 首次修页签位置选择「靠右对齐」→ 地图模式中栏变宽 145px、工具组消失，页签右移；改为锚在面包屑之后仍偏 139px，因为地图模式 `browsable=false` 使面包屑消失；最终 `:browsable="!selWiki"` 保留面包屑后两模式差 0px。
- 一次 Edit 误把 `POST /move` 整块替换为 rename 路由（已补回）；另一次把 `@router.post("/upload")` 与 `async def` 拼成一行（已修复）。

## 2026-11-18 —— 第61轮：文件夹树 / 列表信息密度 / 提示框统一 / 歌单浮层 / 知识库设计文档（含 Agent 架构）

用户 7 条（原文）：**① 避免不必要的辅助说明和标签，让布局本身发挥解释作用，比如设置中的一些说明 ② 当前记录中文件的不同视图还需要优化，比如列表视图中一行可以显示更多内容，比如文件大小，可以添加备注，不同信息也要做一定的区分 ③ 左侧区域的文件夹应该像 ide 中一样有层级，选中文件夹右键创建的是子文件夹，可以进行打开收起层级 ④ 优化创建文件夹时输入文件夹名的输入框，当前有点太小了，并且当前没有圆角设计 ⑤ 优化整个项目中鼠标放置后出现的文字提醒框，当前有些混乱，会出现没有圆角设计也会出现有圆角设计的情况 ⑥ 鼠标靠近左侧区域显示歌单的功能改为任何时候都可以触发，并且在上方可以切换歌单，最下方出现一些控制按钮 ⑦ 知识库审计文档，需要修改为设计文档，梳理并根据我的这个项目设计 agent 的能力，设计一个好的 agent 架构。**

**A. 决策（ADR-56）**

- **文件夹＝树，不再限制层数**：v1.0 设计稿的「不超过两层」废除。记录用 `KbFolder.parentId`（元数据树，不动 `rel_path`），收集 / 词条用真实目录路径段还原；默认展开，显式收起才折叠。
- **右键目标即父级**：在哪个文件夹上右键「新建文件夹」，输入框就出现在该行下方并缩进一级——创建的是子文件夹，落点可见。父级计数含整棵子树；删父级时子级上提一层。
- **列表行三层信息**：标题 + 状态徽标 / 元信息胶囊（分类·格式·大小·子路径，标签另色）/ 摘要或就地备注；右侧固定时间列（等宽数字）+ 备注按钮。备注存本地 `boke-kb-notes`（键 `group:key`），属个人批注，不进入事实源。
- **提示框唯一来源**：原生 `title` 无法圆角，之前「悬停瞬间移除」会漏掉动态渲染 / Vue 重新 patch 的节点。改为 MutationObserver 把 `title` 搬成 `data-tip` 并删除原生属性，从源头断掉系统方形提示。
- **歌单浮层常开**：不再依赖播放态；顶部切「本地 / 账号歌单」，底部循环 / 上一曲 / 播放暂停 / 下一曲 / 音量。
- **设置页少讲**：删除各页 `.sp-desc` 与「四图层速查」块，结构由分组与控件自己表达。
- **Agent 设计成文**：审计稿升级为设计文档 v1.1，新增五类 skill 的能力矩阵、六层架构、工具契约（`risk`/`scope`/确认）、状态机、上下文预算与权限成本模型。

**B. 前端改动**

- `utils/tooltip.ts`：整体重写（MutationObserver + `data-tip`；`closest` 判定；`scroll` capture / `resize` 隐藏）；`styles/app.css` 的 `.tip` z-index 200 → 10000；`kb/KbMid.vue` 删除词条按钮改 `.del-wiki`（`[title]` 选择器失效）。
- `stores/kb.ts`：`KbFolder.parentId`；`createFolder(..., parentId)`；`removeFolder` 子级上提；新增 `notes/loadNotes/setNote`；`createCollectFolder/createWikiFolder` 增 `parent` 参数。
- `kb/KbLeft.vue`：`opened/isOpen/toggleOpen`、`recRows`（parentId 拍平）、`dirRows`（路径拍平）、`adding*Parent`；三组模板改 `<template v-for>` + 行内子级输入；`.fdir-caret` 纯 CSS 三角；`.fdir-input/.fdir-add-btn` 重做（32px、10px 圆角、聚焦环）；删除弹窗计数含子树。
- `kb/KbExplorer.vue`：列表行重构（`.kbx-t/.kbx-mt/.kbx-side`、元信息胶囊、等宽时间、备注按钮）；三组就地备注；记录列表补一行摘要。
- `components/widgets/PlaylistPeek.vue`：`enabled: () => true`；歌单胶囊懒拉；底部控制条；暂停图标改双竖条（Icon 无 `pause`）。
- `components/Ui/SettingsPanel.vue`：删 6 处 `.sp-desc` 与「四图层速查」块。

**C. 文档**

- 新增 `docs/design/4-frontend/knowledge-base-design_v1.1.md`（设计文档）：定位 / 五原则（「层级即路径」取代「不超过两层」）/ 信息架构 / 三条流水线 / 数据索引 / 交互视觉 / **Agent 能力边界·矩阵·六层架构·工具契约·状态机·上下文与记忆·权限确认·可观测** / P0–P2 路线 / 已落地对照。
- 删除旧 `knowledge-base-design-audit_v1.0.md`；同步 `project-memory/01|02|03|INDEX`（ADR-56，硬约束 16–17）。

**验证**

- `npx vue-tsc --noEmit -p tsconfig.json` exit 0。
- `npx vitest run`：5 files / **53 passed**。
- `npx vite build` exit 0。
- 后端本轮零改动，未重跑 pytest。

**遗留 / 待确认**

- 记录备注与文件夹树均存 localStorage，不跨设备；若要同步需迁到 `doc_meta`。
- 未实机验收：树缩进观感、备注行高、歌单浮层控制条在窄屏的挤压。

## 2026-11-18 —— 第62轮：左栏收纳 / 右键备注 / 主题色返回 / 歌单浮层顶部化

用户 4 条（原文）：**① 左侧区域文件夹太高了，我需要已发布和未发布也需要能够展开收缩 ② 列表视图中间太空了，我需要能够右键添加备注，方便理解这个文件 ③ 博客文章和编写的返回按钮不够明显，按钮颜色改为主题色，博客文章的返回上不要写返回花园 ④ 播放列表上方存在显示 bug，顶部不需要文字提示了，把歌单切换就放在顶部；音量调节左侧加入一个打开播放器面板的按钮。**

**A. 决策（ADR-57）**

- **左栏改为 IDE 式紧凑列表**：文件夹行不再逐行套卡片描边，子文件夹 22px 行高、gap 0、缩进 12px，层级只靠缩进与竖向引导线；`已发布 / 未发布` 标题行补折叠箭头（默认展开）。目标是一屏能看全层级，而不是被两棵「卡片树」撑高。
- **备注入口右移**：列表行中部留白大，右键比「悬停找小图标」更符合文件管理器的直觉——记录右键菜单加「添加备注 / 编辑备注」，收集与词条右键直接进入备注编辑。
- **返回按钮统一主题色**：浅底描边在玻璃面上辨识度不足；`.back-btn` 改品牌实底白字，博客文章与博客主区返回改 `btn-primary`，文案统一「返回」。
- **歌单浮层顶部化**：标题行随长歌单名挤压胶囊导致错位；删除标题与计数，胶囊直接置顶；底部音量左侧补「打开播放器」，先收浮层再开面板（否则 `pk-lift` 会把浮层抬到面板之上）。

**B. 改动**

- `kb/KbLeft.vue`：区标题行 `.fdir-caret` + `v-show="isOpen('zone:'+z.key)"`；`.fdir` / `.fdir-head` / `.fzone-list` 压缩；`.fdir.sub` 仅 hover / 选中才出现底色。
- `kb/KbExplorer.vue`：`ctxNote` + 菜单项；`startNote` 事件参数改可选；收集 / 词条行 `@contextmenu.prevent.stop` 直接编辑备注。
- `styles/app.css`：`.back-btn` 品牌实底 + hover 更深 + 阴影。
- `views/PostView.vue`、`blog/BlogMain.vue`：`btn btn-primary`，文案「返回」。
- `components/widgets/PlaylistPeek.vue`：删 `.pk-h`；`.pk-pls` 置顶；`openPlayer()` 收起浮层后 `ui.openWidgetPopup('music')`。
- 设计文档 `knowledge-base-design_v1.1.md` 同步 §3.1 / §3.2 / §6；记忆库同步 01/02/03/INDEX（ADR-57，02 §2.1.5）。

**验证**

- `npx vue-tsc --noEmit -p tsconfig.json` exit 0。
- `npx vitest run`：5 files / **53 passed**。
- 后端零改动。

**遗留**

- 未实机验收：紧凑行在窄栏的缩进极限、右键备注在触控板上的可发现性、歌单浮层「打开播放器」与完整面板的衔接。

## 2026-11-18 —— 第63轮：左栏行高回归 / 备注同行 / 收集预览多格式

用户 3 条（原文）：**① 左侧区域是 bug，高度是之前的高度，但是出现了 bug ② 备注放到中间区域显示，不要另起一行 ③ 收集中的预览功能需要有更好的显示效果，做好多种文件类型的适配，可以去 GitHub 上找是不是有相关可以融合的。**

**A. 决策（ADR-58）**

- **左栏「巨大行距」不是间距，而是元素本身高 84px**：像素扫描显示每行 pitch 104–105px、选中卡 105px、非选中行透明——若是 gap/padding，未选中行也该占位可见。用无头 Edge 探针页量测：`sub heights = 24, 84, 84, 84, 84`，首行（`.fdir-caret.open`）24px，其余（`.fdir-caret.empty`）84px。
- **根因是类名冲突**：叶节点占位箭头写了 `class="fdir-caret empty"`，被全局空状态 `.empty{display:flex;flex-direction:column;gap:10px;padding:40px 16px}` 命中 → 箭头变 84px 高的纵向 flex 块。**scoped 只隔离样式作用域，不隔离类名**，故改名 `.blank`（不叫 `.empty-ph` 之类仍可能撞名的词）。
- **备注是「这条记录的信息」不是「第二段内容」**：独占一行会把整个列表行高从两行撑到三行，改为 `.kbx-mt`（元信息胶囊行）的最后一个 flex 项，左侧品牌细竖线 + 剩余宽度单行省略；编辑态 input 同样同行。
- **预览要「按类型分派」而不是「都转纯文本」**：纯文本堆叠丢失标题层级、表格与图片，长文档不可读。图片/音视频浏览器原生最合适；PDF 原生 iframe 保排版；HTML 用 `sandbox=""` iframe（保原页样式又隔离脚本/同源）；Office 走结构化提取（零依赖，离线可用），**不引入 docx-preview / SheetJS / pdf.js 等前端库**（体积与离线约束优先）。旧二进制保留下载出口。

**B. 改动**

- `kb/KbLeft.vue`：`fdir-caret empty` → `fdir-caret blank`（模板 + 样式选择器全量替换）。
- `kb/KbExplorer.vue`：三组（记录/收集/词条）的备注展示与编辑移入 `.kbx-mt`；`.kbx-note` 改 inline-flex（品牌竖线 + `flex:1 1 120px` + 省略），删除旧 `.kbx-note-ed`。
- **新增** `kb/CollectPreview.vue`：按 `kind` 分派渲染（`image` / `video` / `audio` / `pdf` / `html` / `docx` / `xlsx` / `pptx` / `web` / `text` / `binary`），自持 `collectApi.content()` 拉取（`seq` 竞态守卫）+ 页签 + 骨架屏；占满中栏剩余高度。
- `kb/KbMid.vue`：删旧 `.cf-preview` 整块与 `collectPreview*` 状态、`DOMPurify`/类型导入，改为 `<CollectPreview :file="selCollect" />`。
- `api/collect.ts`：`PreviewKind` 增 `image/audio/video/docx/xlsx/pptx` 与前端方言 `web`；新增 `DocxBlock`/`SheetData`/`SlideData`，响应体补 `kind/blocks/sheets/slides`。
- `server/app/knowledge/office_preview.py`：重写为结构化提取——`docx_blocks`（标题级别 / 段落 / 列表 / 表格，按 body 顺序）、`xlsx_sheets`（按 `r` 引用还原空列，400 行 × 40 列上限）、`pptx_slides`（分页标题 + 行）、`structured()` 统一入口，异常静默返回 `{}`。
- `server/app/knowledge/collect_service.py`：`_ALLOWED` 扩图片/音视频后缀；`read_preview` 按后缀定 `kind`（文本/HTML/PDF/媒体/Office/二进制）。

**验证**

- `npx vue-tsc --noEmit` exit 0；`npx vitest run` 53 passed；`npx vite build` exit 0。
- 后端：`python -m py_compile` 两文件通过；用真实 `mind.docx` 验证标题/列表/段落/表格结构正确，合成 xlsx/pptx 验证页签与分页解析（含空列补位）。
- 左栏行高：无头浏览器探针复测 `sub heights` 全部 24px。

**遗留**

- 超长 docx（>400 段）与超大 xlsx 受上限截断，未做「加载更多」。
- 旧版 `.doc` / `.ppt`（非 OOXML）仍为二进制下载兜底。
- 未实机验收：暗色主题下预览白纸对比、Word 表格列宽在窄栏的自适应。

---

## 第64轮：知识库行/栏/卡片规格统一 + 视图信息分层（ADR-59）

**A. 用户诉求**

- 左栏文件夹行高必须与「已发布 / 未发布」一致；当前点击/悬停没有区分度。
- 记录、收集、LLMwiki 的返回统一到顶部左上角；列表/网格/时间线高度尽量一致（具体问题具体分析）。
- 不同视图的信息重要性不同：网格里标签等低价值信息可去掉，大小、备注更重要；顶部功能按钮主要排左侧，高频的新建/返回/保存优先，布局本身要能解释功能并有视觉引导。

**B. 改动**

- `kb/KbLeft.vue`：区标题 / 文件夹 / 未归类 / 子级全部 **32px**（`.fdir-head` min-height 30 + 1px 边框）；三态固定（静止砖块 / hover 加深 / 选中品牌底 + 品牌边 + 2px 竖条），`hover` 不覆盖 `on`；区标题加 `zone-pub` / `zone-priv` 状态底；补 `.fdir.sub.drop` 与区标题 drop 覆盖；顺手修正遗留的 `.fdir-caret:not(.empty)` → `:not(.blank)`。
- `styles/app.css`：`.mid-top` 50→52px；新增 `.mt-cmd`（命令区）与 `.mt-div`；删除 `.kb-ed-head` / `.reader-top` / `.reader-ttl` / `.reader-met` / `.wr-head` / `.crumbs` 旧样式；`.reader-ic` 42→30；glass3 白名单同步移除旧头。
- `kb/KbTopBar.vue`：动作区移到最左（`.mt-cmd`），顺序按频率「上传/新建/导入」；新增 `detail` prop + `back` emit，详情态第一枚按钮为返回；工具区仍靠右。
- **新增** `kb/KbDetailBar.vue`：统一 52px 二级页头（back / actions / lead / title+subtitle / meta），替换记录编辑、记录阅读、收集预览、词条阅读四套自建头；wiki 双栏保留，但返回上移到页签栏最左（详情栏 `hide-back`）。
- `kb/KbMid.vue`：四处二级页改用 `KbDetailBar`；删除 `.cf-detail*`、`.cf-nm`、`.cf-mt` 与旧头选择器；新增 `.rd-ops` / `.wr-ops` 承接图标操作。
- `kb/KbExplorer.vue`：三组列表统一 56px；记录摘要改 `.kbx-ex-h` 横向占位（保留摘要但不加高）；网格卡片 118px 等高、备注 `.kbx-note-grid` 独占 2 行且点击可编辑；网格移除记录标签、收集路径/格式重复、词条来源名；收集格式后缀 `fmtBadge`/`.kbx-ext` 删除；DualTrack 纳入列表元信息行/网格 footer。

**验证**

- `npx vue-tsc --noEmit` exit 0；`npm test` 全部通过；`npm run build` exit 0。
- 未实机截图验收：窄栏下记录编辑栏 3 个按钮的换行、超长标题 `.kdb-ttl` 的省略、网格备注 2 行在暗色主题下的对比。

**遗留**

- 记录列表摘要在极窄中栏会被压到接近 0 宽（`flex:1 1 0` + 省略），后续可按容器宽度决定是否隐藏。
- 网格卡片固定 118px；若后续备注支持多行编辑，需要重新评估卡片高度。

## 第65轮：收集归一化 + 原料统一管线 + 网格/左栏二次修订（ADR-60）

**A. 用户诉求**

- 网格视图太高，备注不需要，标题应显示更多。
- 左栏文件夹之间区分度不高。
- 重新定义收集：收集与记录本质相同，都是 LLMwiki 的原料；收集要把他人/既有文档转成方便大模型读取的 Markdown，需区分「处理前原始文件」与「处理后 md」，再统一进入 RAG 与图谱。

**B. 关键决策（已与用户确认）**

- 归一化产物放独立镜像目录 `collect_md/`（可删库重建，不污染原始收集目录）。
- 转换时机：首次打开详情时懒转换；源文件 mtime 更新后自动重转。
- 「摄入 LLMwiki」同时开放给记录与收集，共用同一条管线。
- 收集详情用「原始预览 / Markdown」双页签呈现。

**C. 改动**

- **新增** `knowledge/normalize_service.py`：`state()` 只读状态（native/ready/missing/unsupported/error）、`ensure_markdown()` 懒转换写镜像、`preview()` 去 frontmatter、`markdown_body()` 供摄入；docx/pptx/xlsx 复用 `office_preview`，csv/html/weblink 标准库处理，pdf 用 pypdf；媒体与旧版 Office 明确不支持；空文本直接报错不落盘。
- `config.py`：新增 `collect_md_dir` 并纳入 `ensure_dirs()`；`requirements.txt` 增 `pypdf>=4.0`。
- `collect_service.py`：清单补 `md_status/md_size`；`import_to_kb` 与 `import_to_wiki` 都先归一化，raw 统一写 `<stem>.md`；双轨状态按 stem 对齐；移动/重命名/删除同步搬运镜像。
- `llmwiki_service.py`：`_origin_of` 按 stem 回找收集原始文件，返回真实相对路径（docx/pdf 转出的 md 也能回溯源头）。
- `routers/collect.py`：新增 `POST /kb/collect/normalize`；`schemas.CollectFile` 补 `md_status/md_size`。
- `KbMid.vue`：收集详情双页签 + 首次打开自动转换 + 状态提示；不支持格式禁用转存/摄入；记录阅读页新增「摄入 LLMwiki」。
- `KbExplorer.vue`：网格 118→84px、标题两行、备注移出网格；收集列表/网格增加归一化徽标。
- `KbLeft.vue`：子文件夹彩色方块改彩色文件夹图标；区子树改区色引导线内嵌面板；子级计数改小胶囊。
- **新增** `server/tests/test_collect_normalize.py`。

**D. 验证**

- `npx vue-tsc --noEmit` exit 0；`npm run build` exit 0；`npm test` 全部通过。
- 后端全量 `pytest` 通过；新增归一化单测覆盖 md/txt、html、csv、媒体、空文本、源文件更新重转。
- 手动冒烟：html/csv 转换、frontmatter 剥离、`collect_md/` 落盘、图片判 unsupported 均符合预期。

**E. 遗留**

- 扫描件 PDF 仍无法提取文本（需 OCR）；docx/pptx 的复杂版式（文本框、嵌套表）只能保结构、不保视觉。
- 列表 `md_status` 来自清单快照，转换完成后需重拉列表才刷新为「已转 MD」（当前详情页状态实时）。
- 同一 stem 的不同格式文件摄入后会共用 `<stem>.md`，极端同名场景需后续加路径哈希。

