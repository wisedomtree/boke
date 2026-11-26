# 页面结构与效果清单 v1.0（顶栏 / 三栏 / 知识库 / 浮层 / 设置项映射）

> 日期：2026-11-01（v1.1 同步：2026-11-02）　性质：结构说明（随代码维护，第51轮整理 / 第52轮补正 / 第57轮知识库三级导航 + 同轮补正：中栏统一顶栏 `KbTopBar`、设置子页签上移 `SettingsTopBar` / 第58轮：三栏改「框」区分、删除 `ui.kbDepth`、已发布时间线、LLMwiki 时间线删除 / **第59轮：左栏恢复「已发布 / 未发布」两区、三栏边界三层令牌、Hero 纯位移零渐显、中区面恒不透明**）
> 目的：回答「项目到底有哪些页面、每一层谁盖谁、每个设置项最后作用在哪」。
> 关联：[appearance-overhaul_v1.0.md](./appearance-overhaul_v1.0.md)（第51轮外观补正 · 第52轮撤销包边）、ADR-39（四图层）、ADR-44（外观令牌单一入口）、ADR-45（玻璃纯模糊）、ADR-46（第52轮）、ADR-51（第57轮知识库文件夹/三级导航）

---

## 0. 速览

```
App.vue（横切：写根变量 / 滚动条 / 读者设置弹窗）
└─ router-view
   └─ Desktop.vue          单桌面，data-mode = blog | kb
      ├─ 图层1  背景      bg-wall（壁纸，可选）/ bg-base（底色渐变）/ grid-overlay / orb ×3
      ├─ 顶栏    TopBar    z6（Hero 态 z70）
      ├─ 舞台    .stage-wrap  （居中定宽，宽度 = --sw）
      │   ├─ BlogView（layer-blog）  Hero / 三栏 / 展示
      │   └─ KbView  （layer-kb）    三栏
      └─ 浮层：BlogPanel / AuthGate / MyComments / Toast / PlaylistPeek / WidgetStage
```

- 两套「模式」不是两个页面：**单桌面 + 就地切换**（ADR-01），靠 `ui.mode` + `data-mode` 控制几何与图层显隐。
- 路由只有 4 条（`web/src/router/index.ts`）：`/`（Desktop）、`/post/:id`、`/showcase`、`/about`；
  日常阅读/写作都在 Desktop 内就地发生，其余三条是深链/独立渲染兜底。

---

## 1. 全局骨架

### 1.1 根元素变量与属性（`App.vue` + `theme/appearance.ts`）

| 类别 | 内容 |
| :--- | :--- |
| 属性 | `data-theme`（light/dark）、`data-bg-effect`（on/off）、`data-fx`（quality 档）、`data-glass3` / `data-glass4`（on/off） |
| 颜色 | `--brand` / `--brand-d` / `--brand-2` / `--brand-3`、`--paper` / `--paper-sheen`、`--ink`~`--ink-4`、`--line`、`--app-bg`、`--ctrl*`、`--hover`、`--code-bg`、`--tag-bg`、`--paper-shadow` |
| 形状/密度 | `--r` / `--r-sm` / `--r-card` / `--r-wid`、`--gap`、`--sp-1`~`--sp-5`、`--pad`、`--mgap` |
| 字号 | `--fs` 与派生 `--fs-xs/sm/lg/title/xl/2xl`（基准 5 档 12~18px） |
| 图层 alpha | `--l2-a` / `--l3-a` / `--l4-a`，顶栏别名 `--tb-a`，博客区域面历史别名 `--surf-a`；**alpha 只进 background/border/shadow，绝不进文字** |
| 玻璃 | `--g-blur`、`--g-sat`、`--glass-edge`、`--glass-glow`（内高光三环）、`--glass-bg`（面料基色） |
| 布局 | `--bl` / `--br`（知识库左右列）、`--b-l` / `--b-r`（博客左右栏）、`--blog-cap`（博客容量上限） |

- 写入入口只有一个：`computeAppearance(ui, fxLevel)` 返回 `{vars, attrs}`，`App.vue` 的 `applyCssVars()` 逐条 `setProperty`。
  新增外观维度只改 `appearance.ts` + `stores/ui.ts` 类型，**不得在组件里另推一套**。
- `App.vue` 还负责：`data-theme` 归属守卫（`MutationObserver` 复位外部注入）、`useScrollbarAutoHide()`、`<ReaderSettingsDialog />`。

### 1.2 图层与语义面料（ADR-39 / ADR-44）

| 图层 | 语义 | 典型元素 | 面料变量 |
| :--- | :--- | :--- | :--- |
| L1 | 背景 | `bg-wall` / `bg-base` / `grid-overlay` / `.orb` | 无（自绘渐变，受 `--bg-str` 与 `ui.bgImage*` 控制） |
| L2 | 区域面 | 顶栏、知识库三栏 `.kcol`、博客卡片 `.widget-c` / `.blog-main` / `.ab-card` | `--surface-2`（= `--l2-a`） |
| L3 | 容器面 | 卡片内区块、输入框、选项、按钮底 | `--surface-3` |
| L4 | 浮层 | 弹窗、菜单、下拉、tooltip | `--surface-4` |
| 文字 | 永不透明 | `--ink*`、组件 `opacity` 一律不参与通透度 | — |

### 1.3 几何（两种模式的差异都在变量里）

| 变量 | 博客 | 知识库 |
| :--- | :--- | :--- |
| `--tb-top` | 0 | 16px |
| `--tb-h` | 58px | 58px |
| `--tb-radius` | `0 0 var(--r) var(--r)` | `var(--r)`（四角） |
| `--tb-edge-top`（顶栏上描边色） | `transparent` | `var(--line)`（= `--line`；**宽度恒 1px，只插值颜色**） |
| `--side-pad` | 16px | `--pad`（10~190，可调留白） |
| `--sw`（舞台宽） | `min(--blog-cap, 100vw - 32px)` | `--x + 左右列宽 + 两条拖拽条` |
| 内容顶端留白 | `.bv-content` → `calc(var(--tb-h) + 16px * var(--mgap))` | `.layer-kb` → `calc(16px + var(--tb-h) + 16px * var(--mgap))` |

- `.stage-wrap`：`absolute; left:50%; translateX(-50%); top:0; bottom:22px; width:var(--sw)`，宽度补间 `--dur-page`。
- `--st-top` 两种模式都保持 0：知识库上留白由 `.layer-kb` 的 `padding-top` 承担，**切换模式时舞台不上下移动**（ADR-44 决策6）。
- `.layer-blog` 用 `100vw` 铺满并 `scrollbar-gutter:stable both-edges`，保证三栏中心恒等于视口中心（修「三栏偏左」）。
- 模式切换的所有几何量（顶栏 top/width/radius/描边色/阴影、舞台宽、内容顶距、三栏淡入）统一用 `--dur-page`（0.72s）+ `--ease-soft`，见 `motion-design.md` §3.2 / §5。

---

## 2. 顶栏（`components/TopBar.vue`）

| 区域 | 博客模式 | 知识库模式 |
| :--- | :--- | :--- |
| 左 | 模式滑动开关（`boke` / `知识库`，带滑块 thumb） | 同左 |
| 中左 | 导航：首页 / 关于 / 展示 | 无（导航让位给搜索） |
| 搜索 | 占位「搜索公开博客…」，范围徽标「公开」，⌘K 聚焦 | 占位「搜索知识库（全部）…」，范围徽标 = 当前域/全部，结果面板 `KbSearchResult`(z80) |
| 右 | 后端健康点（绿/红/灰，红可点开重试卡 z90）、主题亮暗切换、字号 5 档快捷段、齿轮（个性化浮层）、账号菜单（z90） | 健康点、AI 默认服务胶囊、作者/阅读者徽标、右栏收缩按钮、亮暗切换、设置齿轮（进入知识库设置视图）、账号菜单 |

- 顶栏是图层2：底色 `color-mix(--glass-bg, --tb-a)`，描边 `--glass-edge`，阴影 `--tb-shadow, --glass-glow`。
  上描边为 `1px solid var(--tb-edge-top)`：博客模式取 `transparent`、知识库模式取 `var(--line)`，**宽度恒 1px，只插值颜色**（避免 `none ↔ 1px` 的硬跳与 1px 高度差）。
- 模式切换时顶栏与内容同步：`top / width / border-radius / border-top-color / box-shadow` 全用 `--dur-page`（0.72s）+ `--ease-soft`。
- 博客导航（`.top-nav`）不再用 `v-if`：常驻 + `.nav-off`（`max-width:0 / margin-left:0 / opacity:0`，配 `inert`），
  与左栏「让位给搜索」的过程是补间而非消失。
- 顶栏右簇（访客簇 ↔ 作者簇）用单个 `<Transition name="tb-cluster">` 交叉淡入（`--dur-mid`），离场者绝对定位、不占宽度。
- **Hero 态**（初始页未进入时）：`ui.heroOn` → `.tb-hero` 抬到 `z70`、透明化并浮于封面上；Hero 退场后回落。

---

## 3. 博客层（`blog/`）

### 3.1 初始页 / Hero（`BlogHero.vue`，z60）

- 全屏可交互封面（`position:fixed; inset:0`），**进度驱动**：`--hp-*`（left/right/mid/文字）由滚轮 1:1 拖动或点击播放，
  总时长 `HERO_SEQ.total = 1.10s`；三栏在封面之后按进度就位（`.bv-live`）。
- 内含银河/星场渲染（`composables/fx/starRiver`）与精简音乐组件（`GalaxyPlayer hero`）。
- `ui.heroOnce` 记录「已进入过」，刷新不再重复播放。

### 3.2 三栏（`BlogView.vue` → `bv-root bv-cols`）

| 栏 | 宽度 | 内容 | 效果 |
| :--- | :--- | :--- | :--- |
| 左 `BlogLeft` | `--b-l`（默认 300，可拖 110~340） | 个人名片（头像/昵称/简介/社交链接）+ 左槽组件（分类 / 标签 / 内容形态） | 名片 `.lcard` 与组件 `.lcard` 均属 L2；可挂 L2 玻璃 |
| 中 `BlogMain` | 自适应（`flex:1`） | 首页信息流：精选项目卡（`ui.showHomeProject`）、类型页签、布局切换（单列/双列瀑布）、卡片栅格、分页；打开文章时就地渲染详情（标签/标题/元信息/正文 + 行号/点赞/评论） | `.blog-main` 属 L2；文章正文 `max-width:860px`；行号受 `docLineNos` / `docLineStep` |
| 右 `BlogRight` | `--b-r`（默认 300，可拖 130~360） | 右槽组件按页面（home/detail/about）各一套：文章统计 / 最新发表 / 每月活跃度 / 访问统计 / 目录 / 音乐 | `.widget-c` 属 L2，`useL2Glass` 逐卡挂玻璃 |

- 列间只有拖拽条 `Split`（11px），无额外 gap；列宽写回 `ui.cols.b_l / b_r`（v2 schema）。
- 展示页（`BlogShowcase`）是第三种中栏形态：整体交叉淡入，不再横向展开。

### 3.3 卡片（`PostCard.vue`）

- 卡片头：有封面显示封面图；无封面走分类渐变（第51轮：深色降饱和 + 12%/6% 近黑洗染，浅色 14%/7% 彩纸）。
- 卡片体：类型徽标 + 分类徽标、标题、摘要、日期/公开性/点赞/评论；支柱圆角 `--r-card`。
- 作者悬停出现铅笔按钮 → 直达知识库编辑态（未登录先抬 `AuthGate`）。

### 3.4 其它视图

- 关于（`BlogAbout`）：中栏卡片 `.ab-card`（L2）。
- 展示（`BlogShowcase`）：iframe 同源呈现单文件 HTML 展板。

---

## 4. 知识库层（`kb/`）

### 4.1 三栏（`KbView.vue`）

| 栏 | 宽度 | 内容 |
| :--- | :--- | :--- |
| 左 `KbLeft` | `--bl`（默认 300，可拖 179~380） | 分组导航（记录 / 收集 / LLMwiki / 设置，第58轮维持现状）+ 域切换器（全部 / 未归类 / 各域 / 虚线候选域 / ＋新建）+ **记录＝「已发布 / 未发布」两区（第59轮恢复）：每区区标题行＝总览大文件夹（`REC_ALL` + `recState`），区下缩进列出本区文件夹 + 竖向引导线）+ 固定「未归类」**；收集/LLMwiki＝真实子目录 + 固定「未归类」+ 底部主操作（新建文档 / 上传 / 导入） |
| 中 `KbMid` | 自适应 | **三级**：未选文件夹＝引导空态；选中文件夹＝统一顶栏 `KbTopBar`（面包屑/计数/搜索/排序/视图/组内动作）+ 列表体 `KbExplorer`（只渲染条目；记录已发布可用时间线）；点条目＝二级页（记录 编辑器/阅读器、收集 预览、LLMwiki 词条阅读/知识地图）；设置（`SettingsTopBar` 子页签 + `SettingsNav` + `SettingsPanel` + `SettingsPreview`） |
| 右 `KbRight` | `--br`（默认 300，可拖 200~420） | 页签：目录 / 关联（域归属·出链·入链·标签）/ AI 对话 / 推荐（仅编辑态） |

- 右栏可整体收缩（顶栏按钮 → `ui.kbRightCollapsed`），此时中栏吃掉右列宽度。
- 三栏 `.kcol` 均是 L2 面料 + `useL2Glass`；`.layer-kb` 隐藏时只降 `opacity` 并用 `inert` 移出交互（保玻璃预热）。
- **三栏边界三层令牌（第58轮起，第59轮加强）**：三栏底色统一 `--surface-2`（不改面板颜色），边界分三层表达——
  - `--kb-frame`（`color-mix(--ink 20%)`，栏与栏的边界）：`.kcol` 1px 描边 + 贴地影 / 长投影，把「导航 / 内容 / 详情」抬开；
  - `--kb-inner`（`--ink 9%`，栏内区块边界）：`.mid-top` 底边、`.k-nav` 底边、`.sec-lab` 上边；
  - `--kb-tile`（`--ink 3.5%`，可点击块极浅底）：`.fdir` / `.kbx-item` / `.rel-sec`，让「块」在白面板上立得住。
  三者全部与 `--ink` 混合，随亮/暗主题自动适配。`ui.kbDepth` 与 `--kb-depth-l/r` 已整体删除（设置项「知识库三栏层次」一并移除）。
- **可点击性**：文件夹行 `.fdir` 静止即有 1px 实线框，hover 加深，选中用品牌描边 + 左侧品牌竖条；
  左栏可点按钮统一 `:focus-visible` 品牌焦点环。
- 知识库是作者专属：`KbView` 只在 `auth.isAuthor` 时挂载；读者点「知识库」会抬登录门禁。

### 4.2 文件夹语义（ADR-51）

| 分组 | 文件夹来源 | 归属字段 | 移动时的代价 |
| :--- | :--- | :--- | :--- |
| 记录 | 前端本地元数据 `localStorage['boke-kb-folders']`（`KbFolder{id,name,color}`） | `documents.doc_meta.folder`（经 `kbApi.update` 回传整个 `doc_meta` + `domain/domains/related`） | 无（不改 `rel_path`） |
| 收集 | `settings.collect_dir` 下的**真实子目录**（`collect_service.list_folders()` 递归扫描） | 文件的磁盘路径（`CollectFile.folder` 为相对目录） | 文件移动，同名自动加 ` (2)` |
| LLMwiki | `settings.llmwiki_raw_dir` 下的**真实子目录**（`llmwiki_service.list_wiki_folders()`） | 同上（`WikiDoc.folder`） | 文件移动 → `doc_id` 由绝对路径派生而变化，后端 `_migrate_doc_id` 同步迁移 chunks / 词条 frontmatter / FTS / manifest |

- **固定「未归类」**：任何无归属条目（含删除文件夹后残留的历史 id）都落到这里，保证条目不丢、都能点开；「未归类」不可删、不可改名。
- **第59轮恢复已发布 / 未发布两区（取代第58轮「唯一文件夹列表」）**：左栏按状态分两区，区标题行＝总览大文件夹（`REC_ALL` 哨兵 + `recState='pub'|'priv'`，跨所有文件夹聚合），区下缩进列出本区文件夹（`.fzone` / `.fzone-list` 2px 竖向引导线）。点区下文件夹时 `recState` 也取该区，计数显示本区条数；同一文件夹在两区内各自出现一次，同区内不重复。固定「未归类」独立一行，仍为「已发布 / 草稿」双计数。
- **拖拽归类**：中栏 `KbExplorer` 的条目 `draggable`，拖到左栏 `.fdir` 即调用 `moveDocFolder / moveCollect / moveWiki`；只允许同组落点（跨组给提示，不做静默移动）。
- 上传 / 导入落在**当前打开的文件夹**（未归类＝根目录），新条目无需二次搬运。

### 4.3 中栏统一顶栏（`kb/KbTopBar.vue`，第57轮）

- **文字描述不进顶栏**：记录 / 收集 / LLMwiki 的标题与说明块全部删除，顶栏只承载可操作项：
  面包屑 + 条目计数 → 组内页签（仅 LLMwiki：阅读 / 知识地图 / 时间线）→ 搜索 → 排序 → 列表/网格 →
  组内动作（记录新建 / 收集收藏 URL·上传 / LLMwiki 导入）。
- 搜索 / 排序 / 视图偏好按组独立存在 `kb.browse[group]`（`q / sort / view`）；计数取**过滤后**
  的 `recFolderDocs / collectFolderDocs / wikiFolderDocs`，因此搜索或格式筛选生效时数字与列表始终一致。
- 收集的格式筛选从「列表上方胶囊行」收进顶栏下拉（`collectFilter`），保持顶栏单行。
- LLMwiki 进入词条阅读 / 地图 / 时间线时隐藏浏览器工具（`browsable=false` → 只留页签与导入）。
- 记录二级页（编辑器/阅读器 `.kb-ed-head`）、收集预览 `.cf-detail`、wiki 阅读 `.wr-head` **保持原状**
  （自带返回与内容操作，不属于「浏览器顶栏」）。

---

## 5. 浮层体系（弹窗 / 抽屉 / 菜单）

| 浮层 | 组件 | z-index | 触发 | 形态与效果 |
| :--- | :--- | :--- | :--- | :--- |
| Hero 封面 | `blog/BlogHero.vue` | 60 | 首次进入 / 未 `heroOnce` | 全屏 fixed，进度驱动退场 |
| 顶栏浮于 Hero | `TopBar.vue` `.tb-hero` | 70 | `ui.heroOn` | 透明化浮层 |
| 博客个性化浮层 | `Ui/BlogPanel.vue` | 43 | 顶栏齿轮 / 账号菜单「个性化设置」 | 右上 `top:66px; right:14px; width:282px`，L3 面料，Esc/遮罩关闭 |
| 提示气泡 | `utils/tooltip.ts` + `app.css .tip` | 200 | 任意 `title` 接管 | 毛玻璃小气泡，跟随指针 |
| 搜索建议 | `Ui/KbSearchResult.vue` | 80 | 知识库搜索输入 | 绝对定位下拉，L4 |
| 顶栏健康卡 / 账号菜单 | `TopBar` `.hd-card` / `Ui/AccountMenu.vue` | 90 | 点健康点（离线时）/ 点头像 | 下拉卡，L4 |
| 左缘歌单队列 | `widgets/PlaylistPeek.vue` | 94（抬升 100） | 播放中光标靠近左缘 | 左缘滑出抽屉 |
| 组件统一弹窗 | `widgets/WidgetStage.vue` | 96（最小化胶囊 97） | 组件标题「放大」 | 居中 880×620 卡片（可缩放/记忆/全屏 FLIP）；音乐走 `MusicStage` 舞台 |
| 博客侧栏管理弹窗 | `Ui/SettingsBlog.vue` `.wdm` | 98 | 侧栏「管理」 | 全屏遮罩大窗 |
| Toast | `Ui/Toast.vue` | 99 | `ui.toast()` | 底部居中，自动淡出 |
| Markdown 速查 | `kb/KbMid.vue` `.mdh-mask` | 1000 | 编辑器工具条 | 模态遮罩 |
| 读者设置弹窗 | `Ui/ReaderSettingsDialog.vue` | 480 | 账号菜单「个性化设置」 | `min(560px,92vw) × min(640px,86vh)`，左 150px 导航 + 面板列（`SettingsTopBar` 子页签 + `SettingsPanel`） |
| 我的评论 | `MyComments.vue` | 480 | 账号菜单 / 评论入口 | 模态遮罩 |
| 登录 / 注册门禁 | `Ui/AuthGate.vue` | 500 | 访客进入知识库或作者操作 | 模态遮罩；关闭时清 `ui._pendingKb` |
| 数据后台弹窗 | `Ui/SettingsAdmin.vue` `.ad-mask` | 500 | 数据后台详情/编辑 | 模态遮罩 |
| 确认框 | `Ui/ConfirmDialog.vue` | 520 | `ui.cnf(...)` | 通用二次确认（覆盖主题、删除等） |
| 评论管理弹窗 | `Ui/SettingsComments.vue` `.cm-mask` | 520 | 评论管理 | 模态遮罩 |
| 账号绑定（酷狗扫码） | `widgets/AccountBindModal.vue` | 540 | 音乐来源配置 | 模态遮罩 |
| 设置内预览 | `Ui/SettingsPanel.vue` `.wprev-mask` | 60 | 「预览」 | 局部遮罩 |
| 编辑器选择工具条 / 右键菜单 | `Editor*` / `kb/KbLeft.vue` `.ctx-menu` | 9999 | 选中文字 / 右键 | 固定定位浮层 |

**互斥与堆叠规则**：

- 所有模态（z480+）打开时，底下浮层不拦截：遮罩 `@click.self` 关闭、Esc 关闭（各组件 `watch` / keydown）。
- Toast 固定在 z99：盖得住普通浮层，但压不过模态——模态里的操作反馈仍会在模态之上可见（同一 z 轴 stacking context 内按层级判断）。
- 顶栏下拉（z90）刻意低于模态：模态打开时下拉随遮罩一起被盖住。
- 图层4 玻璃：`data-glass4=on` 时白名单浮层（`cd-card` / `rsd-card` / `mc-card` / `am-card` / `ksr` / `hd-card` / `ctx-menu` / `plus-menu` / `cm-modal` / `ad-card` / `wprev`）走 `backdrop-filter`；大卡片（如音乐舞台）由 `useLayerGlass` 写内联。

---

## 6. 设置入口与面板

| 入口 | 权限 | 打开方式 | 内容 |
| :--- | :--- | :--- | :--- |
| 博客顶栏齿轮 | 访客与读者 | `ui.blogPanel = true`（浮层） | 主题、强调色、字号、三栏宽上限、侧栏组件开关 |
| 账号菜单「个性化设置」 | 读者（访客走浮层） | `ui.readerSettings = true`（弹窗 z480） | `SettingsNav`（角色过滤后：个性化 / 账号）+ `SettingsTopBar`（子页签）+ `SettingsPanel` |
| 账号菜单「个性化设置」 | 作者 | `ui.goMode('kb')` + `kb.openSettings()` | 直接进入知识库设置视图 |
| 知识库顶栏齿轮 | 作者 | `kb.toggleSettings()` → 中栏设置视图 | `SettingsTopBar`（子页签）+ `SettingsNav` + `SettingsPanel` + `SettingsPreview`（实时预览） |

`SettingsNav` 的 12 个 tab：访问看板 / 个性化 / 博客配置 / **侧边栏管理** / 账号 / 评论管理 / AI 设置 / 检索与生成 / 知识编译 / 基础设施 / 健康度看板 / 数据后台
（作者专属 tab 由 `SettingsPanel` 呈现层矫正：读者误入时回落到「个性化」，不改 store 语义）。

- 第56轮结构调整：**侧边栏管理**从「博客配置」的子页签提级为顶级 tab，位置固定在「博客配置」与「账号」之间
  （组件已抽出为 `SettingsSidebar.vue`，右侧预览同步展示该方案在博客中的排序与组合）。
- 个性化内部 3 个子 tab：**初始页 / 显示 / 图层**；第51轮在「显示」顶部新增**主题方案**；
  第52轮「文字包边」整块撤销（可读性改由「图层 alpha 不进文字 + 玻璃只压背景」保证，见 ADR-46）；
  第57轮在「显示」新增**知识库三栏层次**（`ui.kbDepth`，左栏冷色深浅）；第58轮按用户要求**整体删除**（三栏改用框区分，见 §4.1）；第59轮把「框」升级为三层边界令牌（`--kb-frame` / `--kb-inner` / `--kb-tile`）；
  第56轮「知识库布局」子 tab 撤销，其两项配置（两侧留白 + 左右栏宽）迁入「博客配置 → 博客」的**知识库舞台**区块。
- **第57轮：设置子页签统一上移到中栏顶栏**（`components/Ui/settingsTabs.ts` 为唯一定义源，
  `SettingsTopBar.vue` 按当前顶级分类渲染对应一组；内容面板不再自建 `.set-subtabs` 块，也不再 sticky）。
  覆盖全部带子页签的分类：个性化（初始页/显示/图层）、AI 设置（Boke Agent/DeepSeek 官网/Harness）、
  博客配置（博客/展示/关于）、侧边栏管理（首页/详情/关于）；账号 / 检索 / 编译 / 基础设施等无子页签的分类
  不渲染顶栏（零高度）。读者设置弹窗同样使用 `SettingsTopBar`，避免「弹窗里没有子页签」。删除第56轮
  `.set-subtabs{position:sticky}` 方案。

---

## 7. 设置项 → 变量 → 生效位置（效果清单）

| 设置项 | store 字段 | 产出变量 / 属性 | 生效位置 |
| :--- | :--- | :--- | :--- |
| 亮/暗主题 | `ui.theme` | `data-theme` + 预设中性色 | 全站（`appearance.ts` 按主题选 `PRESETS` 亮/暗令牌） |
| 风格预设 | `ui.stylePreset` | `--paper` / `--ink*` / `--line` / `--paper-shadow` | 全站 |
| 强调色（6 选 + 自选） | `ui.accent` / `ui.accentCustom` | `--brand` / `--brand-d` / `--brand-2` / `--brand-3` | 按钮、选中态、徽标、图表 |
| 文字颜色四档 | `ui.textColors`（按亮/暗分存） | 覆盖 `--ink`~`--ink-4` | 全站文字（作者专属入口） |
| 圆角 | `ui.radius` | `--r` / `--r-sm` / `--r-card` / `--r-wid` | 卡片、按钮、弹窗 |
| 密度 | `ui.density` | `--gap` / `--sp-1`~`--sp-5` | 组件内间距 |
| 界面字号 | `ui.fs` | `--fs*` | 全站字号（顶栏快捷段也改它） |
| 知识库留白 | `ui.pad` | `--pad` → `--side-pad`（kb） | 知识库舞台两侧 |
| 主区间距 | `ui.mainGap` | `--mgap` | 顶栏↔内容间距（两模式同源） |
| 背景强度 | `ui.bgStrength` | `--bg-str` | `.bg-base` 光斑浓度 |
| 背景动效 | `ui.bgEffect` | `data-bg-effect` | `.orb` 浮动 / `grid-overlay` 显隐 |
| 壁纸 / 透明度 / 模糊 | `ui.bgImage*` / `ui.bgImageOpacity` / `ui.bgBlur` | `.bg-wall` 内联 | 图层1 |
| 图层2 通透度 / 染色 | `ui.l2Opacity` / `ui.l2Tint` | `--l2-a` / `--tb-a` / `--surf-a` / `--l2-tint` | 顶栏、三栏、博客卡片 |
| 图层3 通透度 | `ui.l3Opacity` | `--l3-a` | 面板内区块、输入、选项 |
| 图层4 通透度 | `ui.l4Opacity` | `--l4-a` | 弹窗、菜单、下拉 |
| 知识库三栏边界 | `--kb-frame` / `--kb-inner` / `--kb-tile`（均 `color-mix` 自 `--ink`，随主题） | `.kcol` 1px 描边 + 投影 / 栏内区块分界 / 可点块极浅底 | 知识库三栏（第58轮替代已删除的 `ui.kbDepth` / `--kb-depth-l/r`；第59轮扩到三层） |
| 玻璃开关（2/3/4 层） | `ui.fx.l2/l3/l4GlassEnabled` | `data-glass3` / `data-glass4` + `--glass-edge` / `--glass-glow` | 图层2/3/4 |
| 玻璃模糊强度 | `ui.fx.l2GlassBlur` | `--g-blur` + 元素内联 `backdrop-filter`（`applyGlass`） | 图层2/3/4（第51轮起纯模糊） |
| 玻璃边缘高光 | `ui.fx.l2GlassSheen` | `--glass-glow`（三层 inset，暗色 ×0.55） | 同上 |
| 列宽 | `ui.cols.*` | `--bl` / `--br` / `--b-l` / `--b-r` | 三栏 + 拖拽条 |
| 博客容量 | `ui.blogCap` | `--blog-cap` → `--sw` | 博客舞台宽度上限 |
| 布局模式（单/双列） | `ui.layout` | 组件内 class | 卡片栅格 |
| 行号 | `ui.docLineNos` / `docLineStep` | 组件内 class/步长 | 文章正文 |
| 侧栏组件方案 | `ui.widgetsOf(page)` | 组件渲染列表 | 左右栏按 home/detail/about |
| 主题方案 | `ui.savedThemes` | `applyTheme()` 写回上表字段 | 一键切换整套外观（不含列宽/布局/组件） |

---

## 8. 维护约定

1. **新增浮层**：先定 z-index 分档（普通浮层 <100 / 模态 480~540 / 工具级 1000+），再决定是否登记到 `data-glass4` 白名单，最后补「遮罩/Esc 关闭」。
2. **新增外观设置项**：字段进 `stores/ui.ts` 类型与默认值 → 在 `appearance.ts` 产出变量 → 组件只消费变量 → 补 `appearance.spec.ts`。
3. **新增可保存的外观维度**：同步加进 `ThemeSnapshot` + `normalizeSnapshot()` + `applyTheme()`，否则主题方案会「存了但切不回来」。
4. **不改 alpha 进文字**：任何文字相关变量都不得读 `--l2-a/--l3-a/--l4-a`；需要可读性请换文字色档位（第52轮已撤销 `--text-halo` 包边，见 ADR-46）。
5. **玻璃只做模糊**：`blur + saturate + brightness` 是唯一允许的管线（见 ADR-45），禁止重新引入位移/通道分离。
6. **玻璃元素不得有 `opacity<1` 的祖先**：祖先透明会被 Chromium 当作 backdrop root，模糊采样被截断（观感「进入后才加载」）。模式层 `.layer-kb` 恒 opacity 1，由三栏自己淡入（见 motion-design.md §5.2 #4）。
