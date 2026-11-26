# 变更：设置页右侧差异化预览 + 博客配置子标签重构 + 展示/关于导航修复

- 日期：2026-08-29
- 触发源：用户两点反馈
  1. 设置页右侧区域应针对不同功能显示不同内容（如 API 配置显示累计 token/费用/日志）；博客配置中间区域上方可切换（博客／侧边栏管理／展示／关于）；侧边栏可对组件配置并**添加组件**；排序时右侧直接直观展示效果。
  2. 博客首页「展示」「关于」点击后没有跳转页面。
- 模式：正式变更（涉及已确认设置页形态与导航结构核心决策）。
- 涉及模块：web/src（App.vue / Desktop.vue / stores/ui.ts / components/TopBar.vue / Ui/SettingsPanel.vue / Ui/SettingsPreview.vue / widgets/registry.ts / views/ShowcaseView.vue）。

---

## 一、问题根因分析

| # | 现象 | 根因 |
|---|------|------|
| 2 | 「展示」「关于」点击不跳转 | **App.vue 直接渲染 `<Desktop />`，组件树中没有 `<router-view>`**。虽然注册了 `/showcase`、`/about` 路由，但 `router.push()` 只改变路由对象，没有 `router-view` 触发重渲染，故页面纹丝不动。 |
| 1a | 设置右侧内容固定 | KbRight 在 `kb.group==='settings'` 时固定渲染 `SettingsPreview`，而后者仅展示主题/宽度预览，未按 `settingsTab` 差异化。 |
| 1b | 博客配置为单长页 | `SettingsPanel` 的 `tab==='blog'` 是"关于文本 + 三栏舞台 + 侧栏组件"大段混排，没有子标签切换。 |
| 1c | 侧边栏只能改现有组件，不能新增/删除 | 组件清单由注册表一次性生成，缺"添加组件 / 删除"入口。 |
| 1d | 排序无直观预览 | 预览面板不感知侧栏组件排序结果。 |

## 二、对齐目标与验收标准

- **导航**：`/showcase`、`/about`、`/post/:id` 可正常路由跳转；独立页保持主题（强调色/圆角/密度/暗色）。
- **设置右侧差异化**：
  - `personal` → 主题预览（配色/圆角/密度/字号/玻璃/背景）；
  - `account` → 博客左侧名片卡预览（头像/名称/简介/社交链接）；
  - `api` → 数据卡（累计 Token / 本月费用 / 调用次数）＋ 最近调用日志；
  - `blog` → 三栏宽度预览；当子标签为「侧边栏管理」时切换为**左右栏实时排序预览**（随上移/下移/换栏即时刷新）；
  - `kb` → 知识库左右栏宽度预览。
- **博客配置子标签**：博客／侧边栏管理／展示／关于，中间区域顶部可切换；每个子标签内容独立。
- **侧边栏**：可对每个组件上移/下移/换栏/启停/预览/配置；可**删除**；可**添加组件**（从注册表补齐或新建自定义组件）。
- **展示页配置**：提供开关（显示 GitHub 链接、显示下载按钮），作用于展示页按钮显隐。

## 三、实现要点

1. **App.vue**：改为 `<router-view />`；把 Desktop 中的主题变量应用（ACCENTS/RADII/DENSITIES → 根 CSS 变量）、`ui.restore()`、`account.load()` 上移到 App，保证独立页也拿到主题与账号。
2. **Desktop.vue**：删除主题变量逻辑，仅保留视图编排与 `:data-mode`。
3. **stores/ui.ts**：新增 `blogTab: 'blog'|'sidebar'|'showcase'|'about'` 与其 setter `setBlogTab`；`showcaseGithub`/`showcaseDownload` 作者层开关（持久化）；`addWidget`/`addCustomWidget`/`removeWidget` 动作。
4. **Ui/SettingsPanel.vue**：`tab==='blog'` 顶部渲染子标签条；内容按 `blogTab` 拆分存储（博客含三栏舞台；侧边栏含组件列表＋添加/删除；展示含开关；关于含 about.md 编辑）。侧栏「添加组件」调出注册表补齐面板＋自定义创建。
5. **Ui/SettingsPreview.vue**：按 `settingsTab` 分支渲染差异化预览；`blog`＋`sidebar` 子标签渲染左右两栏实时排序的迷你组件块。
6. **views/ShowcaseView.vue**：按钮按 `showcaseGithub`/`showcaseDownload` 显隐。

## 四、回滚策略

- 导航修复为最小改动（App/Desktop 拆层），可单文件回退。预览与子标签为组件内改动，隔离。
- 新增 store 字段均为向后兼容（新字段有默认值），旧 localStorage 不受影响。

## 五、非功能要求

- 预览不发起请求、无循环内网络；API 统计用演示数据，避免阻塞真实后端。
- 添加组件/排序实时反映，均在作者层 `persist()`。

## 六、实际改动摘要（实施完成）

- **修复导航**：
  - `App.vue`：改为 `<router-view />`，并把 Desktop 中的主题变量应用（ACCENTS/RADII/DENSITIES → 根 CSS 变量、`ui.restore()`、`account.load()`）上移至此 → 展示/关于/文章详情可正常跳转，独立页保留主题。
  - `Desktop.vue`：删除主题逻辑，仅保留视图编排与 `:data-mode`。
- **设置右侧差异化预览**（`Ui/SettingsPreview.vue` 重构）：
  - 个性化：窗口缩略 + 配色/形态 chips + 背景氛围条；
  - 账号：博客名片卡预览（头像/名称/简介/社交链接）；
  - API 配置：累计 Token / 本月费用 / 调用次数统计卡 + 最近调用日志（演示数据）；
  - 博客：三栏宽度条；当子标签为「侧边栏管理」时切换为左右两栏实时排序预览（随上移/下移/换栏即时刷新）；
  - 知识库：左右栏宽度条。
- **博客配置子标签**（`Ui/SettingsPanel.vue`）：新增顶部子标签条（博客 / 侧边栏管理 / 展示 / 关于）：
  - 博客：三栏舞台（总宽/左右宽）+ 分类/标签显隐；
  - 侧边栏管理：组件列表（上移/下移/换栏/启停/预览/配置/删除）＋ 添加组件面板（从注册表补齐 + 新建自定义组件）；
  - 展示：GitHub / 下载 按钮开关；
  - 关于：about.md 文本编辑（原逻辑迁移）。
- **store**（`stores/ui.ts`）：新增 `blogTab` 与 `setBlogTab`；`showcaseGithub`/`showcaseDownload`（作者层持久化）；`addWidget`/`removeWidget` 动作。
- **展示页**（`views/ShowcaseView.vue`）：按 `showcaseGithub`/`showcaseDownload` 控制按钮显隐。

### 校验
- `vue-tsc --noEmit` 通过；`vite build` 成功（205 模块，各独立路由 chunk 正常产出）。
- 注意事项：历史 localStorage 中旧组件清单若缺自定义字段均向后兼容；若设置列宽/子项显示异常，可清空 `boke-ui`/`boke-cols` 后刷新。

---

## 七、追加变更（同日第二轮，用户三项反馈）

- **请求源**：
  1. 博客配置上方的功能上方不要有文字了，四个按钮做的一样大。
  2. 侧边栏管理，中间显示每个组件的完整形态，且伴随设置直接显示；右侧区域上方可切换左栏/右栏，右侧显示博客的真实显示状态，并可直接拖拽调整上下位置。
  3. 展示页仅保留顶栏 + 左侧区域（与博客左栏差不多大和位置），主要显示区为中栏与右栏同宽；关于直接在中栏展示。（用户确认为**真实展示页/关于页**）

### 实现
- **req1** `Ui/SettingsPanel.vue`：删除博客配置子标签上方的标题/说明文字；`.set-subtabs` 改为等宽分段条（`flex:1`，4 按钮一致大小），active 为悬浮白胶囊。
- **req2 中间区**：侧边栏管理改为逐组件大卡片（`wd-card`）——头部（名称/类型/换栏/上移下移/删除/启用开关）＋**完整形态**（`WidgetBox` 实渲染）＋**伴随设置内联**（`WidgetConfig` 直接展示）。移除原「预览/配置」弹窗遮罩（`wprev-*`）。
- **req2 右侧预览** `Ui/SettingsPreview.vue`：顶部新增「左栏/右栏」切换（`pvCol`）；下方渲染所选栏的真实 `WidgetBox` 组件列表，支持**HTML5 拖拽排序**；落地到 `ui.reorderColumn(slot, from, to)`（重排后归一化 order 并持久化）。剔除旧的简易色块预览。
- **req3 展示页** `views/ShowcaseView.vue`：接入 `TopBar`；舞台改三栏 `var(--b-l) 1fr 1fr`——左栏项目导航、中栏 hero+详情、右栏「项目信息」卡片＋（boke 的）about 文本；中/右等宽；GitHub/下载按钮收敛到右栏。页面自带 `--tb-*`/`--sw` 变量与玻璃顶栏样式，避免独立页顶栏塌陷。
- **req3 关于页** `views/AboutView.vue`：接入 `TopBar`，内容居中于中栏。
- `TopBar.vue`：`onHome` 判定，独立页隐藏「个性化」齿轮。
- `stores/ui.ts`：新增 `reorderColumn`。

## 八、追加变更（同日第三轮，需求对齐后实施）

- **请求源**（经确认）：
  1. 展示页/关于页改为在现有**三栏布局骨架**上组合：展示页左列 = 项目选择栏，**中列+右列合并为一整个区域**（hero 顶部通栏，下方正文居左、项目信息靠右；经确认）。关于页复用三栏，**左右列渲染真实博客侧栏组件**，中列放「关于」卡（经确认）。
  2. 博客配置：保存/取消移到**组件卡片顶部栏**（逐组件独立保存；经确认）；右侧预览区背景增加区分度、上下间距拉大；**伴随设置可收缩**。

### 实现
- **req1 展示页** `views/ShowcaseView.vue`：舞台 `sc-stage-w` 改为两列 `var(--b-l) 1fr`（左=选择栏，右=合并区）。合并区内 `.sc-hero` hero 通栏；`.sc-split` 网格 `1fr minmax(260px,38%)`——正文居左、右侧「项目信息」卡（豆卡片，含 GitHub/下载/标签/说明/关于本项目）靠右并 sticky。右列由独立 `sc-aside`（原三栏第三列）改为合并区内的信息卡；响应式：≤1100px 隐藏信息卡、split 单列；≤800px 只显示合并区。
- **req1 关于页** `views/AboutView.vue`：重写为三栏 `var(--b-l) minmax(0,1fr) var(--b-r)`——左右列 `<BlogLeft/>`/`<BlogRight/>`（真实侧栏），中列 `.about-card`（关于卡）。响应式：≤1100px 隐藏右栏、≤800px 仅留中栏。
- **req2 保存/取消上移 + 逐组件独立保存**：
  - `widgets/WidgetConfig.vue`：移除底部大按钮；新增 `dirty`（草稿 vs 已存），`save()`/`revert()`；`defineExpose({ save, revert, dirty })`。
  - `Ui/SettingsPanel.vue`：`wcRefs`（按组件 id 收集 `WidgetConfig` 实例）+ `openSet`；`wd-head` 顶部栏插入紧凑 `.btn.mini`「保存/取消」（未改动时 disabled），`saveWidgetConfig`/`revertWidgetConfig` 调用对应实例方法实现**逐组件独立保存/还原**；组件间加 `.wd-div` 分隔。
- **req2 伴随设置可收缩**：`wd-set` 增加 `open` 态，`wd-set-t` 改为可点击按钮，展开方向箭头旋转指示；折叠时隐藏 `WidgetConfig`；有未保存改动时显示「待保存」胶囊（`wd-dirty`）。默认展开。
- **req2 右侧预览区** `Ui/SettingsPreview.vue`：`.pv-sidecard` 改为斜纹渐变底色 + 虚线边框（与内部白卡区分），`gap:1px→12px`、内边距 `9px→14px`、与顶部切换栏间距 `0→16px`；`.pv-rcard` 加边框/内边距/投影以醒目区分。

### 校验
- `vue-tsc --noEmit` 通过；`vite build` 成功（205 模块，ShowcaseView/AboutView/BlogRight 独立 chunk 正常）。
- 兼容性：本轮仅布局与组件内改动，不改接口/数据模型/主题变量；无新增 localStorage schema，旧缓存不受影响。