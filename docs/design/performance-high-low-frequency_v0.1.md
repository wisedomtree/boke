# 性能优化与「高/低频」功能划分 v0.1

> 状态：**待评审**（本文为优化方案，暂不含代码改动）。
> 关联：`deployment-and-performance-roadmap_v1.0.md`、`2-architecture/current-architecture_v1.0.md`。

---

## 1. 方法：按「使用频率」分层

核心原则：**高频路径极致轻量（首屏、每次交互都要快）；低频功能按需加载（点开才付代价）。** 把「常驻成本」从低频功能上卸下来，转嫁给首次打开。

| 分层 | 判定 | 策略 |
| :--- | :--- | :--- |
| **高频** | 每次访问/滚动/输入都触发 | 减常驻 DOM、去每帧重计算、合成层动画、避免大 watch |
| **中频** | 每次会话几次 | 懒挂载 + keep-alive 可选 |
| **低频** | 偶尔打开一次 | `defineAsyncComponent` 按需加载、延迟初始化、按需拉数据 |

---

## 2. 高频路径清单与当前开销

| 路径 | 位置 | 当前开销 |
| :--- | :--- | :--- |
| 主布局常驻渲染 | `views/Desktop.vue:109-133` | `TopBar/BlogView/KbView(作者态常驻)/BlogPanel/AuthGate/MyComments/Toast/WidgetStage` 同步引入并常驻挂载 |
| 视图/模式切换 | `views/Desktop.vue:61-84` | 监听 `ui.mode/blogView` 触发过渡态与埋点；模式切换涉及舞台 top/width 布局动画 |
| 全局 CSS 变量下发 | `App.vue:146-201` | `applyCssVars()` 依赖约 20 项 UI 状态的**大 watch 数组**，任一变化整批重设 CSS 变量 |
| 全局键盘 | `views/Desktop.vue:23-41` | 文档级 keydown 常驻 |
| 三栏滚动 | `blog/BlogView.vue` | Lenis 接管滚动（阻尼手感），属持续开销 |

> 注意到：**`KbView` 在作者登录后即使处于博客模式也常驻渲染**（`Desktop.vue:123`），而知识库是作者低频使用场景，这是「高频路径背负低频成本」的典型。

---

## 3. 低频功能清单与可懒加载性

| 功能 | 位置 | 现状 | 可优化 |
| :--- | :--- | :--- | :--- |
| 设置面板各页 | `components/Ui/SettingsPanel/SettingsBlog/SettingsDashboard/SettingsAdmin` | 面板内挂载 | `defineAsyncComponent` 按需加载各子页 |
| AI 设置 / Agent | `components/kb/AiPanel.vue`、`AiAdmin.vue`、后端 `routers/agent.py` | 常驻 | 延迟初始化 + 按需拉数据 |
| 检索与生成 | `components/Ui/RetrieveLab.vue` | 面板内 | 懒加载 |
| 知识编译 | `components/Ui/CompileSchema.vue` | 面板内 | 懒加载 |
| 数据后台 / 健康度 | `SettingsDashboard.vue`、`EvalDashboard.vue` | 面板内 | 懒加载 |
| 展示页 / 关于页 | `views/ShowcaseView.vue`、`AboutView.vue` | 路由懒加载 ✅ | 保持 |
| 编辑器大库 | `kb/KbMid.vue:20-23` | `EditorVditor` 已 `defineAsyncComponent` ✅ | 保持并推广 |

---

## 4. 加载策略现状

- `main.ts:2-13`：**同步**导入 `App.vue`、`router`、`highlight.js/styles/github-dark.css`（主题 CSS 同步阻塞首屏）。
- `router/index.ts:2-14`：页面级路由**已全部懒加载** ✅。
- `Desktop.vue:7-17`：主布局**同步**引入 8 个组件（含低频弹窗类）。
- `kb/KbMid.vue:20-23`：编辑器已异步 ✅。
- 打包：`docs/design/deployment-and-performance-roadmap_v1.0.md:114-125` 记录 —— Milkdown/Vditor 共存、`manualChunks` 未覆盖大库、hljs 全量主题 CSS 同步、无 preload/prefetch。

---

## 5. 后端启动与检索开销

- `server/app/main.py:26-49`：启动做 `init_db` + `ensure_dirs` + 清理 stats 明细 + `rebuild_on_startup` 触发**后台增量重建**。
- `config.py:91-93`：`BOKE_VECTOR_BACKEND=bruteforce`、`rebuild_on_startup=True`。
- SQLite：WAL + `synchronous=NORMAL` + `busy_timeout=5000`（roadmap `:24-30`）。
- 向量检索：**全量暴力扫描**，规模 >2w 需 ANN（roadmap `:154-158`）。
- 已知查询问题：缺二级索引、存在 N+1 / 全表扫描（roadmap `:137-152`）。

---

## 6. 优化清单（按「收益 / 风险」排序）

| # | 优化项 | 收益 | 风险 | 依据 |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **知识库按需挂载**：`KbView` 从「作者态常驻」改为「进入 kb 模式才挂载」（配合 keep-alive 保状态） | 高（卸掉低频大模块常驻） | 低 | `Desktop.vue:123` |
| 2 | **低频弹窗组件异步**：`BlogPanel/AuthGate/MyComments/Toast/WidgetStage` 改 `defineAsyncComponent` | 高（首屏 DOM/JS 减小） | 低 | `Desktop.vue:7-17` |
| 3 | **hljs 主题 CSS 异步/按需**：仅在渲染含代码块的详情时注入 | 中高（去首屏阻塞） | 低 | `main.ts:5-7` |
| 4 | **Vite `manualChunks` 分包**：Milkdown/Vditor/hljs/lenis 独立 chunk；补 preload | 中高（缓存与首屏） | 低 | roadmap `:116-125` |
| 5 | **拆分 `applyCssVars` 的 watch**：按「主题/布局/图层」分组，或改 `watchEffect` + 细粒度 | 中（减少全局重算） | 中（需回归测试） | `App.vue:146-201` |
| 6 | **启动重建策略**：`rebuild_on_startup` 改按需/延迟到空闲；开发期默认关 | 中（启动更快） | 中（索引新鲜度） | `main.py:41-48`,`config.py:91-93` |
| 7 | **SQLite 二级索引 + 批量化查询**（消灭 N+1/全表扫描） | 中（后端响应） | 中 | roadmap `:137-152` |
| 8 | **向量索引升级**（`sqlite_vec`/ANN，按规模触发） | 高（大规模检索） | 中高 | roadmap `:154-158` |
| 9 | **模式切换动画去布局抖动**：把舞台 `top` 位移改 `transform:translateY`（合成层，避免逐帧 layout） | 中（切换更顺） | 低 | `styles/app.css:238` |

---

## 7. 分阶段实施建议

- **阶段一（低风险、高收益，建议先做）**：#1 #2 #3 #4 #9。
- **阶段二（需回归测试）**：#5 #6 #7。
- **阶段三（规模驱动，暂缓）**：#8。

---

## 8. 度量与验收

- 首屏：`vite build` 产物体积、`performance` 首屏 JS 传输量、桌面首帧时间。
- 交互：模式切换帧率（`Performance` 面板，目标无长任务、无布局抖动）。
- 后端：启动到可用耗时、检索 P50/P95 延迟、`EXPLAIN QUERY PLAN` 确认走索引。
- 回归：`vue-tsc --noEmit`、`vitest`、`pytest`。

---

## 9. 待评审确认点

1. `KbView` 常驻改按需挂载会带来首次进入 kb 的一次加载，是否接受（用 keep-alive 可缓解）？
2. 是否同意「先做阶段一」的低风险批次，阶段二三另立任务？
3. 启动重建默认关闭是否影响你的索引新鲜度预期？