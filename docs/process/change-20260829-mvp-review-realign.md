# 变更：MVP 复核需求重新对齐 v1.0

- 日期：2026-08-29
- 触发源：用户复核当前 MVP 效果，指出 8 处与已确认设计不符之处，需重新对齐后再实施。
- 模式：正式变更（涉及已确认设计文档中的核心决策：导航结构、设置页形态、组件系统）。
- 涉及模块：前端（TopBar / Desktop / Blog / Kb / SettingsView / Widgets / ShowcaseView / AboutView / app.css / stores/ui.ts）、后端（about 可编辑接口、seed 补充）。

---

## 一、本次对齐决策

| # | 问题（用户原话要点） | 对齐目标 | 验收标准 | 类型 |
|---|----------------------|----------|----------|------|
| 1 | 博客首页、展示、关于不应出现在知识库页面上方栏 | 博客导航（首页/展示/关于）**仅在 blog 模式**顶栏渲染；kb 模式顶栏隐藏这三个导航 | `mode=kb` 顶栏无博客导航；`mode=blog` 显示且可跳转 | 轻量 |
| 2 | 博客左区与中区间隔、右区与中间隔宽度不一致 | 博客左右侧与中栏的间隔/分隔条**左右对称等宽** | 视觉上左-中、中-右间隙一致 | 轻量 |
| 3 | 设置页应复用知识库三栏，非新开页面，右侧显示示例效果 | 设置页改为**三栏**：左=分类导航树，中=当前分类配置内容，右=**全局主题/布局实时预览缩略图**（随配置刷新） | 不再是全屏新页面；左侧可切换分类；右侧有实时预览 | 正式 |
| 4 | 知识库左右栏默认宽度一致未生效 | 左右栏默认**均 300px**，同步修正 CSS 令牌/初始值/restore 冲突 | 全新进入 kb 模式左右均为 300px；设置页「知识库布局」默认值一致 | 轻量 |
| 5 | 组件形式欠缺；每月活跃度要做成编程里月内活跃、颜色深浅 | 每月活跃度 → **GitHub 式贡献热力图**（近 12 个月按天分格，颜色深浅表当日发文量，数据来自文章真实发布时间）；补「内容形态」渲染分支 | 热力图数据真实；深浅分级；types 组件可渲染 | 正式 |
| 6 | 展示页和关于页没有内容 | 关于页数据存 **about.md**（作者可在设置里编辑），补默认内容；展示页本地项目卡片做丰富 | 打开关于/展示页有可见内容 | 正式 |
| 7 | 每个组件背后要有设置；内容形态可编辑、标签可编辑；分类有真实出处而非写死 | 每个 widget 有**配置面板**；分类/标签由公开文章（frontmatter）**真实聚合**；内容形态可增删改 | 分类/标签/形态数据来自真实文档非写死；每个组件有配置面板 | 正式 |
| 8 | 博客下滚时上边栏置顶但重叠、出空白；左栏上边与中/右未对齐 | 顶栏稳定置顶 + 内容不被过早截断、下沿无空白；博客三栏顶部齐平 | 滚动时三栏顶部对齐、无真空白条 | 轻量 |

## 二、实现方案要点

### 1. 导航分区（TopBar.vue）
- 将 `navs = [首页/展示/关于]` 的渲染包在 `ui.mode === 'blog'` 条件下；kb 模式不渲染。
- 博客导航跳转保持 `/`、`/showcase`、`/about`。

### 2. 博客左右间隔对称（BlogView.vue + app.css）
- 复核 `Split` 分隔条的 padding/占位宽度，令左右两处间隙等宽；`.layer-blog` 与三栏间距统一。

### 3. 设置页三栏 + 实时预览（SettingsView.vue 重构）
- 左栏：设置分类树（个性化 / 账号 / API 配置 / 博客 / 知识库）。
- 中栏：当前分类的配置内容（沿用现有控件）。
- 右栏：`SettingsPreview.vue`，用当前 `ui.*` 配置渲染一整套迷你预览（配色/密度/圆角/博客三栏/知识库左右栏宽），监听 ui store 实时刷新。
- store 保持 `mode='settings' + settingsTab` 驱动。

### 4. KB 左右默认宽度一致（app.css + stores/ui.ts）
- 将默认设计令牌中 `--bl`/`--br`（原本 335/248）统一为 **300px**；store 初始 `{bl:300, br:300}`；校验 restore 不移入旧值（版本号/覆盖逻辑保证全新默认生效）。

### 5. 每月活跃度热力图（WidgetBox.vue）
- 新增 `activity` 分支：近 12 个月按天网格，`published_at` 聚合当日发文数，映射 0/低/中/高 四档深浅；附月/周标签与图例。
- 补齐 `types`（内容形态）渲染分支。

### 6. 展示/关于页内容
- 后端：seed 生成默认 `about.md`；新增「更新关于文本」接口（作者层）。
- 前端：设置→博客 增加「关于文本」编辑；ShowcaseView 本地卡片补充完整描述与默认展示；AboutView 从 about.md 渲染。
- 展示页数据 M4 再接后端（本期不建项目数据模型）。

### 7. 组件配置后台 + 真实出处（registry.ts + WidgetBox + 设置→博客配置）
- 每个 widget 支持 `config`，设置→博客配置→侧栏组件选中组件弹出配置面板。
  - 分类 cats：由公开文章 frontmatter `category` 聚合（后端派生），可重命名/合并。
  - 标签 tags：由文章 tags 聚合，可重命名/增删。
  - 内容形态 types：类型清单可增删改（名称/图标），筛选作用于真实文章 `type` 字段。
- 候选前端聚合可先由 `/api/blog` 数据在 store 侧派生，后端聚合接口作为后续增强（本期不阻塞）。

### 8. 博客 sticky/对齐修复（app.css / BlogView）
- 厘清并修复顶栏置顶与内容滚动的重叠：确保内容区滚动不被顶栏遮挡、顶栏下沿无空白；三栏 `align-items` 与 padding 对齐顶部。

## 三、非功能要求
- 性能：热力图一次性由文章数据聚合，无循环内请求；预览卡轻量、随 store 变化轻度重算。
- 安全：about 编辑接口做路径/长度校验；上传沿用现有白名单。
- 一致性：数据（分类/标签/形态）自真实文章派生，杜绝写死。

## 四、回滚策略
- 前端改动以组件/样式隔离为主，可单独回退；store 默认值改动小；后端仅新增 about 接口与 seed 内容，不破坏既有 schema。

## 五、未决/后续
- M4：展示项目数据模型、AI 智能整理等留待用户决定是否启动。

## 六、实际改动摘要（实施完成）
- **问题1** `web/src/components/TopBar.vue`：博客导航（首页/展示/关于）增加 `v-if="ui.mode==='blog'"`，kb 模式不再显示。
- **问题2+8** `web/src/styles/app.css`：`.blog-side` 顶部 padding 归零，三栏卡片顶边与中栏 blog-main 齐平；左右 Split 保持对称。
- **问题4** `stores/ui.ts` + `app.css`：列宽持久化升级 schema v2（旧 v1 落空，保证全新默认对称 300px）；CSS 默认令牌 `--bl/--br` 全部统一 300px（含 1320px 响应式）。
- **问题5** `widgets/WidgetBox.vue`：每月活跃度改为 GitHub 式贡献热力图（近 24 周按天分格、颜色深浅 l0~l3）＋图例；内容形态改为读组件 config 的形态清单（可编辑）。
- **问题6** 后端 `routers/about.py`：GET 自动落地 `about.md`（单一事实来源）＋新增 `PUT /api/about` 更新接口（长度校验）；`cli/main.py` seed 调用 `ensure_about()`；前端 `api/about.ts` 增加 `update`；设置→博客配置新增「关于页」可编辑。
- **问题3** `SettingsView.vue` 重构为三栏：左=分类树、中=配置内容、右=**实时预览**（新增 `Ui/SettingsPreview.vue`，随 ui store 即时刷新）；保留原可拖拽/开关逻辑。
- **问题7** `widgets/registry.ts`：WidgetDef 增加 `defaultConfig`，新增 `DEFAULT_TYPES`；`WidgetConfig.vue` 提供组件配置面板（内容形态清单可增删改、分类/标签显示上限与角标、最新发表条数），设置→博客配置→组件「配置」按钮打开；分类/标签数据由公开文章经 `/api/blog` 真实聚合，非写死。
- **校验**：`vue-tsc --noEmit` 通过；`vite build` 成功（203 模块）；后端 about GET/PUT 冒烟通过；测试残留 `devdata/about.md` 已清理（下次 GET 自动重建默认）。

---

## 七、二次修订：顶栏图层覆盖 + 设置并入知识库三栏（2026-08-29）

- 触发源：用户复核上一轮 8 项修复后，提出两项仍不符（顶栏下沿空白未根治、设置页仍为全新页面）。
- 模式：正式变更。已与用户对齐两个决策：①顶栏玻璃覆盖**仅博客**生效、知识库保持悬浮不透明顶栏；②设置并入知识库、左栏左下角「完成设置」+ 再点一次设置可退出。

### 决策 1：博客顶栏图层覆盖（图层1=背景 / 图层2=内容 / 图层3=顶栏）

| 文件 | 改动 |
|------|------|
| `styles/app.css` | 博客 `--st-top:72px→0px`（内容区延展到顶栏后沿）；新增 `--tb-h:58px`、`--tb-glass`（亮/暗）；`.layer-blog` 博客下 `padding-top:var(--tb-h)`，静止时内容从顶栏下沿起，滚动时从顶栏底下滑过；`.topbar` 博客下改为玻璃（`backdrop-filter:blur` + 半透明）、去左右边框只留下沿细线；`z-index` 顶栏(6) > 内容，实现覆盖 |

- 知识库模式指标与样式保持不变（悬浮圆角顶栏）。
- 视觉效果：滚动时内容在玻璃顶栏里逐渐虚化，不再出现硬边空隙。

### 决策 2：设置并入知识库三栏（移除独立 settings 模式）

| 文件 | 改动 |
|------|------|
| `stores/kb.ts` | `KbGroup` 增 `'settings'`；新增 `prevGroup` 状态 + `openSettings / closeSettings / toggleSettings`（进入记原组、再点设置切回） |
| `stores/ui.ts` | `Mode` 移除 `'settings'`；删除 `openSettings / closeSettings`（改由 kb store 驱动）；保留 `settingsTab` 作分类 |
| `components/TopBar.vue` | 移除 settings 独立标题/「完成设置」分支；右上齿轮 `kb.toggleSettings()`，头像进入账号分类 |
| `views/Desktop.vue` | 移除 `mode='settings'` 条件渲染，始终渲染 Blog/Kb 双 layer |
| 拆 `SettingsView.vue` | 删除整页组件，拆为 `Ui/SettingsNav.vue`（左栏分类）+ `Ui/SettingsPanel.vue`（中栏表单，含账号/API/博客配置/知识库布局全部逻辑）+ 复用 `Ui/SettingsPreview.vue`（右栏实时预览） |
| `kb/KbLeft.vue` | k-nav 加「设置」选项卡；settings 组渲染 `SettingsNav`；底部 `k-foot` 变「完成设置」 |
| `kb/KbMid.vue` | 新增 settings 分支渲染 `SettingsPanel` |
| `kb/KbRight.vue` | settings 组渲染 `SettingsPreview`（替换 AI/目录）覆盖原右栏 |
| `styles/app.css` | 移除 `[data-mode=settings]` 背景/指标；补 `k-nav-btn[data-g=settings].active` 强调渐变 |

### 校验
- `vue-tsc --noEmit` 通过；`vite build` 成功（205 模块）。
- 行为确认点：`mode=blog` 顶栏玻璃 + 内容后滑；`mode=kb` 设置作为第四个分组在三栏内显示，右栏实时预览，左下角完成设置/再点设置可退出。<br>
  需用户清空 localStorage（`boke-cols` 旧 v1 不再采纳；`boke-ui` 无模式残留）后验证列宽与顶栏效果。

---

## 八、三次修订：间距/通透度/对称性 + 活跃度日历 + 页面内容（2026-08-29）

- 触发源：用户复核五处 ― ①顶栏与内容需间距、顶栏透明度可调且与其他区域统一；②博客左栏右间隔比右栏大；③知识库左栏「设置」按钮去除；④展示与关于页未编写；⑤每月活跃度改为单月并支持切月。

### 1. 顶栏间距 + 玻璃通透度（统一可调）
- `styles/app.css`：博客 `layer-blog padding-top: calc(--tb-h + --tb-gap)`（`--tb-gap:14px`，加回顶栏与内容间距）；顶栏 `background` 改 `color-mix(var(--paper) calc(--tb-a*100%))`，卡片/文章流 `.widget-c,.blog-main` 同用 `--surf-a` 建立统一通透；移除硬编码 `--tb-glass`。
- `stores/ui.ts`：新增 `glass`（0~80，默认22）；`setGlass` + 持久化 + 还原。
- `views/Desktop.vue`：`applyCssVars` 由 glass 输出 `--tb-a`（衰减快）、`--surf-a`（衰减慢，保可读）；watch 监听 glass。
- `Ui/SettingsPanel.vue`：个性化新增「玻璃通透度」滑杆。设为 0 即全不透明。

### 2. 博客左右间隔不对称
- 根因：左栏(`BlogLeft`)用 `.blog-side`（内边距14px），右栏(`BlogRight`)用 `.wstack`（无内边距）→ 左栏-中部间距 25px、中部-右栏 11px。
- `blog/BlogRight.vue`：根类补 `blog-side`，与左栏同尺寸内边距，两处间隔对称。

### 3. 知识库左栏去掉「设置」入口按钮
- `kb/KbLeft.vue`：删除 k-nav 中「设置」选项卡；进入仅保留顶栏齿轮（`kb.toggleSettings()`），底部「完成设置」仍可退出。

### 4. 展示 / 关于页内容
- `server/app/routers/about.py`：`_DEFAULT` 扩为完整中文介绍（是什么/技术栈/数据与隐私/可以做什么）。
- `views/ShowcaseView.vue`：项目扩至 4 个（花园主屏/Boke/收集夹/LLMwiki），多行描述支持「段落 + 要点(`- `)」渲染，新增 `.sc-p.bullet/.sc-dot` 样式。

### 5. 每月活跃度 → 单月热力图 + 切月
- `components/widgets/WidgetBox.vue`：24 周热力图改为单月；`monthCursor/year-month` 指针 + `shiftMonth(±1)` + 「本月」复位（非当前月时显示）；`monthGrid` 按周列铺当月（`startPad` 补齐、空位隐藏）、`monthTotal` 当月求和；新增 `.heat-head/.hh-btn/.hh-label/.hh-today/.hcell.blank` 样式。

### 校验
- `vue-tsc --noEmit` 通过；`vite build` 成功（205 模块）。
- 确认点：博客顶栏下方有间距且通透度可调并联动卡片；博客左右间隔对称；知识库左栏无「设置」按钮（靠顶栏齿轮进入）；展示页 4 个项目、关于页完整；活跃度组件单月可见可切月。