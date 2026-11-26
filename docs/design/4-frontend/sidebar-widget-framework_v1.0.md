---
title: 侧边栏组件框架 · v1.0
type: 设计文档
status: 生效
date: 2026-11-19
related: [page-structure-and-effects_v1.0.md, knowledge-base-design_v1.1.md, ai-agent-design_v1.0.md]
---

# 侧边栏组件框架（v1.0）

> 范围：博客页左右栏的「侧边栏组件」体系——注册表、数据流、布局持久化、配置草稿、弹窗舞台、内置组件与音乐子系统。
> 源码：`web/src/components/widgets/*`、`web/src/components/Ui/SettingsSidebar.vue`、`web/src/stores/ui.ts`、`web/src/stores/blog.ts`、`web/src/stores/player.ts`。

---

## 1. 设计目标

1. **注册表驱动**：组件是数据，不是硬编码分支；新增组件只改注册表与一个 `.vue`。
2. **页面方案隔离**：首页 / 详情 / 关于三套布局各自独立，互不干扰。
3. **统一交互**：所有组件共享同一套「放大 → 弹窗舞台」体验与同一套玻璃/主题规则。
4. **作者可编排、访客只消费**：布局与配置属于作者层，访客只看到最终结果。

---

## 2. 注册表（registry.ts）

### 2.1 WidgetDef

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `string` | 稳定标识，同时作为默认实例 id |
| `type` | `'system' \| 'plugin'` | 系统组件 / 插件型组件（当前音乐为 plugin） |
| `title` | `string` | 默认标题 |
| `slot` | `'left' \| 'right'` | 默认所在栏 |
| `defaultEnabled` | `boolean` | 默认是否启用 |
| `desc` | `string` | 设置面板中的说明文案 |
| `defaultConfig` | `Record<string, unknown>` | 组件私有默认配置 |
| `component` | `Component` | 统一接口 `defineProps<{ wid: WidgetItem }>()` |

### 2.2 系统组件清单

| id | 标题 | 默认栏 | 默认启用 | 默认 config | 说明 |
| --- | --- | --- | --- | --- | --- |
| `cats` | 分类 | 左 | 是 | `{max:12, showCount:true}` | 公开文章分类聚合 |
| `tags` | 标签 | 左 | 是 | `{max:24, showCount:true}` | 标签云 |
| `types` | 内容形态 | 左 | 是 | `{types: DEFAULT_TYPES}` | 形态筛选，清单可编辑 |
| `stats` | 文章统计 | 右 | 是 | — | 文章数 / 总字数 / 分类数 |
| `recent` | 最新发表 | 右 | 是 | `{max:8}` | 最近文章 |
| `activity` | 每月活跃度 | 右 | 是 | — | 发文 + 本人登录热力图 |
| `visit` | 访问统计 | 右 | 是 | — | 今日浏览 / 访客 / 全站浏览 + 7 日趋势 |
| `toc` | 目录 | 右 | 是 | — | 当前文章目录（仅详情页默认包含） |
| `music` | 音乐播放器 | 右 | 否 | — | 星系音乐播放器（plugin） |

### 2.3 默认布局

`defaultWidgetsFor(page)`：按 `SYSTEM_WIDGETS` 生成实例；详情页包含 `toc` 且 `order=-1`（置右栏首位），首页/关于页排除 `toc`。

### 2.4 新增组件的标准步骤

1. 新建 `components/widgets/XxxWidget.vue`，只声明 `defineProps<{ wid: WidgetItem }>()`，数据自取（store / api）。
2. 标题行复用 `.wt` 结构，并在标题右侧加 `.wt-exp` 放大按钮（`ui.openWidgetPopup('xxx')`）。
3. 在 `registry.ts` 追加一行 `WidgetDef` 并 `component: XxxWidget`。
4. 如需配置项，在 `defaultConfig` 中给默认值，并在 `WidgetConfig` 的字段分支中接入。
5. 视图层（`WidgetBox` / `WidgetStage`）零改动。

---

## 3. 数据流

```
blogLeft / blogRight（按 page + slot + enabled 过滤）
        │  <WidgetBox :wid="w" />
        ▼
WidgetBox → widgetDef(w.id)?.component → <component :is="def.component" :wid="w" />
        │
        ▼
组件内部取数：blog store（文章/分类/标签）/ player store（音频）/ stats api / props.wid.config
```

- **Blog store**：文章列表、分类/标签聚合、当前文章、筛选状态（分类/标签/形态）、TOC。
- **Player store**：全局唯一 `Audio` 实例、曲目、播放状态、音量、模式、歌词进度；多组件共享，天然互斥。
- **UI store**：组件实例清单、页面方案、弹窗开关、布局列宽、主题与外观。
- 组件不直接读写 localStorage；持久化统一由 `ui` store 的 `persist()/restore()` 负责。

---

## 4. 布局与持久化

### 4.1 实例模型（WidgetItem）

| 字段 | 说明 |
| --- | --- |
| `id` | 实例 id（系统组件默认等于 def.id，自定义为 `wg-<ts36>`） |
| `type` | `system` / `plugin` |
| `title` | 可改标题 |
| `slot` | `left` / `right` |
| `enabled` | 是否上架 |
| `order` | 同页排序（升序） |
| `page` | `home` / `detail` / `about` |
| `config` | 组件私有配置 |

派生：`pageWidgets = widgets.filter(page===widgetPage).sort(order)`；`widgetsOf(page)` 供左右栏渲染。

### 4.2 持久化

- 统一写入身份桶：登录用户 `boke-ui.<username>`，访客 `boke-ui`；字段 `widgets` 保存全部页面方案的实例数组。
- 栏宽单独存 `LS_COLS`（schema v2，左右默认各 300px）。
- 弹窗尺寸单独存 `boke.widgetstage.size.v1`（全屏状态不持久化）。
- 偏好仅本地，无服务端同步；换浏览器/清缓存会回到默认布局。

### 4.3 上架 / 下架 / 排序

- 设置 → 侧边栏：按页面方案（首页/详情/关于）分页签管理。
- 支持：添加（从注册表未使用项 / 自定义插件名）、换栏、上下移、显示开关、删除、配置。
- 修改立即 `saveWidgets()` → `persist()`；无「整页草稿」概念（配置字段除外）。

---

## 5. 配置与草稿

- `WidgetConfig.vue` 接收 `wid`，内部 `reactive` 草稿；`dirty = JSON.stringify(draft) !== JSON.stringify(wid.config)`。
- 暴露 `save()/revert()/dirty`；设置面板按实例持有 ref，逐项「保存/取消」。
- 「展开」为图层4 大窗编辑：同一时刻只挂载一个实例，展开/收起会丢弃未保存草稿（与显式保存口径一致）。
- 作者权限：设置入口本身受作者门禁；访客与 reader 不进入设置。
- 现状：只有 `types` 的 `config.types` 真正参与渲染；`cats/tags` 的 `max/showCount` 与 `recent.max` 为预留字段（见 §10）。

---

## 6. 弹窗舞台（WidgetStage）

| 能力 | 实现 |
| --- | --- |
| 开关 | `ui.widgetPopup = id` / `openWidgetPopup(id)` / 关闭置空 |
| 初始尺寸 | 880×620，最小 380×320，视口内夹取 |
| 尺寸记忆 | `boke.widgetstage.size.v1`（窗口模式才记忆） |
| 全屏 | 顶部按钮切换；FLIP 补间；关闭后回到窗口模式 |
| 内容缩放 | 非音乐内容 `zoom` 0.82~1.45 + 反向 width/height 补偿；音乐走容器查询 `cqi`，不二次缩放 |
| 最小化 | 收成右下角胶囊，点击恢复（不是关闭） |
| 退出 | ESC / 遮罩点击 / 关闭按钮；ESC 在最小化态先恢复 |
| 随页关闭 | 监听页面方案、博客视图、当前文章，切页即关闭 |
| 图层 | 卡片统一 `useLayerGlass(card,'l4')`；音乐墨黑舞台时按钮反色 |
| 音乐分支 | `isMusic` 时渲染 `MusicStage`，其余渲染注册表组件 |

弹窗内的 `wid`：优先复用当前页面方案中的真实实例（作者配置不丢失），缺失时用 `WidgetDef.defaultConfig` 合成。

---

## 7. 内置组件逐个

| 组件 | 数据来源 | 展示 | 配置 | 依赖 |
| --- | --- | --- | --- | --- |
| `CatsWidget` | `blog.categories` | 分类条 + 占比条，点击筛选/取消 | `max/showCount`（预留） | — |
| `TagsWidget` | `blog.tags` | 标签云，`v>=2` 高亮，点击筛选 | `max`（预留） | — |
| `TypesWidget` | `blog.filterType` + `wid.config.types` | 形态胶囊，点击筛选 | `types`（生效） | — |
| `StatsWidget` | `blog.recent` | 文章数 / 总字数 / 分类数 | — | 字数按摘要估算 |
| `RecentWidget` | `blog.recent` | 最近文章列表 | `max`（预留） | 点击目前只 toast，未打开文章 |
| `ActivityWidget` | `statsApi.activity` | 月历热力图（发文 + 本人登录） | — | 作者专属；失败回退本地发文 |
| `VisitWidget` | `statsApi.public/trend` | 今日浏览 / 访客 / 全站浏览 / 7 日趋势 | — | 需要访问统计服务 |
| `TocWidget` | `blog.currentPost.toc`（缺省解析正文） | 当前文章目录，点击定位 | — | 仅详情页 |
| `MusicWidget` | `player` store + `musicApi` | 播放器 + 曲目列表 + 管理面板 | 见音乐配置 | 音频、Web Audio、可视化 |

---

## 8. 音乐子系统耦合

```
player store（唯一 Audio 实例）
   ↑            ↑              ↑
MusicWidget   MusicStage   PlaylistPeek（浮层歌单/控制）
   │            │
GalaxyPlayer ── GalaxyDisc / TrackCover / LyricsStage / AudioReverb / sonicStage / starRiver
```

- `MusicWidget`：侧栏内播放器；作者可见管理（上传、编辑、删除、可见性、歌单来源）。
- `MusicStage`：弹窗内「视觉舞台 + 药丸控制栏」；可视化三选一（3D 声场地形 / 星河 / 音域回响），队列与 DIY 左右抽屉。
- `PlaylistPeek`：常驻浮层，可切歌单、控制播放、打开播放器。
- 登录账号歌单（酷狗扫码）作为播放来源；播放地址走同源代理 `/api/music/stream`。
- 图层：播放器与舞台分别挂 L2/L4 玻璃，通透度由外观令牌统一下发。

---

## 9. 样式与主题规则

- 组件容器统一 `.widget-c`；标题行统一 `.wt`（图标 + 标题 + 放大按钮），弹窗内隐藏 `.wt-exp`。
- 语义面料：`--surface-2/3/4` 对应 L2/L3/L4；组件卡走 L2。
- 玻璃：白名单机制，仅声明挂载的节点才启用；`styles/glass.ts` 只做 `blur/saturate/brightness`，不做 SVG 折射。
- 暗色：颜色一律走语义令牌与 `color-mix`，不写死十六进制；图表/渐变按主题分支。
- 响应式：左右栏宽度由 `ui.cols` 控制；组件内部用容器查询/百分比，避免依赖固定列宽。

---

## 10. 已知限制与演进项

1. **配置字段大量预留**：`cats/tags` 的 `max/showCount`、`recent.max` 未接入渲染，设置面板改了不生效。
2. **最新发表不可点开**：当前仅 toast；应接 `blog.openPost(id)`。
3. **仅本地持久化**：换设备/清缓存即丢布局；无导出/导入。
4. **组件无版本与迁移**：注册表 id 变更会让旧实例失去 `component`，需要手工清理。
5. **自定义组件是占位**：`type:'plugin'` 只存名称，没有实现体，渲染为空壳。
6. **UNI 接口未约束**：`wid` 是弱类型 `config: Record<string, unknown>`，各组件自行断言，缺 schema 校验。
7. **弹窗缩放用 `zoom`**：非标准但兼容性可接受；音乐面板走 `cqi`，两套尺寸体系需分别维护。
8. **统计类组件依赖作者权限**：`activity` 对访客静默回退，展示口径与作者不同。

---

## 11. 详情态设计：放大 = 信息层级跃迁（v1.1 · 2026-11-21）

> 本章回答一个问题：点「放大」之后，用户应该得到什么。
> 结论：不是更大的字号，而是**另一层信息**；不是更多数字，而是**能回答一个具体问题的证据**；不是第二套组件，而是**同一组件的另一个渲染分支**。
> 与 11-20 草案的差异：① 放弃事件表 `content_events`，改按日汇总 `writing_daily`；② 拆开「进程 uptime / 建站天数 / 会话时长」三个概念；③ 明确详情态**不做等比缩放**；④ 补权限分层与失败态；⑤ 用「主问题」约束每个组件的模块数量。

### 11.0 五个必须先想清的问题（思考点）

**① 指标的真实性有三个等级，必须显式区分**

| 等级 | 含义 | 处理 |
| --- | --- | --- |
| 真实 | 由事实源直接算出（文章数、字数、PV） | 正常展示，注明口径 |
| 近似 | 用代理量估算（按最后修改日推活跃） | 必须标注「近似」，并说明代理量是什么 |
| 不可得 | 没有采集、无法重建（历史击键量） | **不展示**，宁可少一个模块 |

现状反例（必须修掉）：`StatsWidget` 的总字数用 `excerpt.length * 20` 估算、空数据时 `|| 1200` 兜底；`VisitWidget` 的「本次运行」是前端计时器。详情态一旦把这些数字放大，就是在放大错误。

**② 「运行了多久」有三种语义，不能混用**

| 语义 | 事实来源 | 特点 | 放置 |
| --- | --- | --- | --- |
| 进程 uptime | 服务启动时间 | 重启归零，技术信息 | 详情页脚注 |
| 建站天数 | 最早一篇公开文章的 `created_at` | 稳定、用户真正关心 | 主 KPI |
| 本次会话时长 | 前端计时器 | 与站点无关，最易误导 | 删除 |

**③ 「编辑了多少字」也有三种语义**

| 语义 | 定义 | 可得性 | 用途 |
| --- | --- | --- | --- |
| 存量字数 | 当前公开文章字数之和 | 现在就能真实算 | 文章统计主 KPI |
| 净增字数 | 每次保存造成的字数净变化 | 需新增长期累计 | 「这一年写了多少」 |
| 击键量 | 编辑器里实际敲入的字符数 | 只能站内编辑时采集 | 不做，且不得冒充前两者 |

详情态默认展示「存量 + 自记录日起的净增」，历史净增不可得就不画曲线。

**④ 详情态的字号应该比「放大后的侧栏」更小**

现方案用 `zoom` 把 880 宽内容整体放大到 1.45×，结果一屏只有三个数字。详情态要的是**密度**：13px 基准字号 + 栅格 + 图表 + 分组，视觉重量靠层级而非字号。缩放只适合「同一份摘要看得更清楚」，不适合「换一套信息」。

**⑤ 状态保留要分类，不能全留也不能全弃**

- 必须保留：滚动位置、选中项、已取数据、筛选条件；
- 必须重置：入场动画、悬停态、错误重试计数；
- 应当暂停：完成后无意义的 rAF / 定时器。

---

### 11.1 四态定义与职责边界

| 状态 | 触发 | 内容 | 数据 | 生命周期 |
| --- | --- | --- | --- | --- |
| 内联 inline | 侧栏默认 | 摘要：标题 + 3~8 条 / 一个迷你图 | 只读已加载的 meta / currentPost | 常驻 |
| 窗口 window | 点放大 | 详情：KPI + 图表 + 分组 + 可操作 | 按需请求 + 60s 缓存 | 打开时挂载，关闭时卸载 |
| 全屏 fullscreen | 窗口内再全屏 | 同一套详情，栅格加列、时间轴加长 | 复用窗口态数据 | 不销毁，仅换布局 |
| 最小化 capsule | 窗口内最小化 | 收成胶囊，**保留 DOM 与滚动位置** | 不重新请求 | 保活 |

状态迁移：

```
closed ──open──▶ window ──fullscreen──▶ fullscreen
  ▲                │  ▲                     │
  │                │  └──────exit───────────┘
  │             minimize
  │                ▼  │
  └────close──── capsule ◀──restore──┘
```

职责边界（谁负责什么，不许越界）：

| 层 | 负责 | 不负责 |
| --- | --- | --- |
| `WidgetStage` | 外壳：尺寸、图层、ESC、全屏、最小化、焦点、切页关闭 | 任何业务内容与取数 |
| 组件（`mode`） | 内容：取数、五态、图表、交互 | 弹窗尺寸与层级 |
| `registry.ts` | 元数据：layout / 尺寸 / 权限声明 | 渲染逻辑 |
| `useWidgetDetail` | 数据：去重、缓存、取消、错误归一 | DOM 与布局 |

详情态与内联态**共享数据口径与格式化函数，不共享 DOM 与排版**。同一指标在两处出现时必须同源，否则用户会立刻发现「侧栏 42 篇、放大后 41 篇」。

---

### 11.2 框架层契约

#### 11.2.1 `WidgetDef.detail`

```ts
detail?: {
  layout: 'dashboard' | 'split' | 'list'  // 外壳给哪种栅格
  defaultSize?: { w: number; h: number }  // 首次打开尺寸
  minSize?: { w: number; h: number }
  access?: 'public' | 'author'            // 仅用于徽标/文案预判，鉴权仍在后端
}
```

`layout` 只决定容器栅格与默认尺寸，不决定内容：

| layout | 默认尺寸 | 最小尺寸 | 栅格 |
| --- | --- | --- | --- |
| `dashboard` | 1000×700 | 640×440 | 12 列，模块 `span 3/4/6/12` |
| `split` | 1080×680 | 720×440 | 左列表 38% + 右预览 62% |
| `list` | 760×760 | 420×420 | 单列，条目行高 34 |

#### 11.2.2 组件签名

```ts
defineProps<{ wid: WidgetItem; mode?: 'inline' | 'detail' }>()
```

- `WidgetBox` 不传 `mode`（默认 `inline`），侧栏、设置预览、设置侧栏三处行为不变；
- `WidgetStage` 传 `mode="detail"`；
- 音乐仍走 `MusicStage`，不进入通用栅格。

详情内容用 `v-if="mode === 'detail'"` 分支，**不新建第二套组件**。只有当某组件的详情逻辑超过约 80 行时，才把图表/子块拆到 `components/widgets/detail/`，主 SFC 保持可读。

#### 11.2.3 窗口尺寸：按 layout 记忆

现状所有组件共用一个 `boke.widgetstage.size.v1`。`dashboard` 与 `list` 的最佳尺寸差异很大，共用会让列表被撑成大片空白。

- 新键：`boke.widgetstage.size.v2.<layout>`；
- 首次读取回退 v1（迁移一次），再回退 `detail.defaultSize`，最后回退 880×620；
- 夹取逻辑沿用 `WidgetStage` 现有的视口夹取实现；
- 全屏状态不持久化（沿用现状）。

#### 11.2.4 详情态删除 `zoom`（关键）

`WidgetStage` 当前的缩放逻辑（0.82~1.45）会把非音乐内容整体缩放，再用 width/height 反向补偿。它解决的是「侧栏卡片放进窗口显得太小」，但详情态是**另一套排版**，继续缩放会出现「窗口越大、字号越大、一屏信息越少」。

改造：

1. 非音乐分支不再包 `.wstage-zoom`，改为 `.wstage-body`；
2. `.wstage-body{ container-type: inline-size }`，组件内部用 `cqi` 与断点做真响应式；
3. 详情态基准字号 13px，KPI 数字 24~28px，正文 13px，辅助 11px；
4. 音乐面板保持 `cqi`，不受影响。

风险：这是对第 47 轮「内容跟着窗口变大」观感的**有意推翻**，需要一次视觉验收；内联态不受影响。

#### 11.2.5 最小化保活

现状 `v-if="ui.widgetPopup && !mini"` 会卸载卡片，滚动位置、选中项与已取数据全部丢失。改为：

- 卡片容器用 `v-show`，最小化只改显隐；
- `useWidgetDetail` 不因最小化而取消（仅在关闭或切页时取消）；
- 不新增 `active` prop：现有定时器只有 Visit 的 1 秒计时，且详情页将删除该计时器；
- 关闭仍卸载；`useWidgetDetail` 的 60s 模块级缓存保证重开瞬时。

#### 11.2.6 五态：加载 / 就绪 / 空 / 错误 / 无权限

| 态 | 表现 | 作用域 |
| --- | --- | --- |
| loading | 骨架屏只占模块区域，不遮 KPI | 模块级 |
| ready | 正常内容 | — |
| empty | 一句解释 + 下一步动作（如「去写第一篇」） | 模块级 |
| error | 「重试」按钮 + 简短原因 | 模块级 |
| forbidden | 「仅作者可见」+ 登录入口，**不冒充空态** | 模块级 |

关键原则：**模块之间互不阻塞**。KPI 已到就渲染，趋势图失败只坏那一块。`forbidden` 必须是独立态——现状 `ActivityWidget` 对非作者静默回落到本地发文，会让访客误以为那就是全部数据。

#### 11.2.7 `useWidgetDetail`

```ts
function useWidgetDetail<T>(
  key: string,
  fetcher: (signal: AbortSignal) => Promise<T>,
  opts?: { enabled?: Ref<boolean>; ttl?: number },
): {
  data: Ref<T | null>
  loading: Ref<boolean>
  error: Ref<string>
  forbidden: Ref<boolean>
  reload: () => void
}
```

行为约定：

- 同 key 并发只发一次（inflight 去重）；
- `enabled=false`（内联态）不请求；
- 组件卸载 / 关闭弹窗时 `abort()`；
- 模块级 `Map<key, { at, data }>`，TTL 60s；
- 403/401 归一为 `forbidden`，不当作 error；
- 后端写入后通过 `bumpContentVersion()` 使 `blog:stats` 等 key 立即失效（避免「刚发完文章，面板还是旧数」）。

#### 11.2.8 焦点与键盘

- 打开时记录 `document.activeElement`（放大按钮），关闭后归还；
- 面板内 Tab 循环（focus trap），首焦点落在面板标题或第一个可操作项；
- ESC 层级不变：全屏 → 窗口 → 关闭；最小化态 ESC 先恢复；
- `split` 布局支持 `j/k` 切换、`Enter` 打开；其余布局不引入快捷键，避免冲突。

---

### 11.3 数据口径与后端契约

#### 11.3.1 口径单点

| 口径 | 唯一定义 | 禁止 |
| --- | --- | --- |
| 字数 | 后端 `markdown_util.word_count`（CJK 字 + 拉丁词） | 前端用 `excerpt.length` 估算 |
| 文章数 | `personal_service.list_docs(public_only=True)` 的长度 | 混入未公开 / 收集 / 词条 |
| 日期 | 服务端本地日期 `YYYY-MM-DD` | 浏览器时区自行切日 |
| 活跃日 | 当天发生「正文保存」的自然日 | 把浏览、登录、标签修改都算成写作 |

时间口径有一个隐藏前提：`created_at / updated_at` 必须落进 frontmatter。旧实现只写 `date`，重建索引时会把「读取时刻」当成创建时间，导致建站天数与按月字数整体漂移到今天。P0 起新写入的文件带完整时间戳；旧文件退化为 `date` 的日粒度（不伪造小时），下次保存即升级精度。

#### 11.3.2 接口清单

| 接口 | 权限 | 用途 | 计算 | 兼容策略 |
| --- | --- | --- | --- | --- |
| `GET /api/blog/stats` | 公开 | Stats 详情全部数据 | 一次遍历公开文档，按分类/标签/形态/月聚合 | 新增，不改 `/meta` |
| `GET /api/stats/activity/range?months=12` | 作者 | Activity 12 个月热力图 | `documents.updated_at` + `sessions` + `writing_daily` | 新增；`/activity?month=` 原样保留 |
| `GET /api/stats/writing?days=365` | 作者 | 净增字数曲线 | `writing_daily` 日汇总 | 新增 |
| `GET /api/stats/overview` | 作者 | Visit 看板 | 现有聚合 + 新增字段 | 只加字段，不删字段 |
| `GET /api/stats/public` | 公开 | 访客概览 | 现有三项 + 可选 7 日字段 | 只加字段 |

**不做** `/api/stats/realtime`：个人站 5 分钟在线数噪声大，且需要额外窗口维护；「有没有人看」用 7/30 日趋势回答更诚实。

#### 11.3.3 `/api/blog/stats`（新增，公开）

```json
{
  "total_posts": 42,
  "total_words": 128340,
  "avg_words": 3055,
  "read_minutes": 428,
  "categories": [{ "k": "技术", "posts": 20, "words": 68000 }],
  "tags": [{ "k": "RAG", "posts": 6, "words": 21000 }],
  "types": [{ "k": "article", "posts": 30, "words": 100000 }],
  "monthly": [{ "month": "2026-11", "posts": 3, "words": 8200 }],
  "first_published_at": "2025-03-02T10:11:12",
  "last_updated_at": "2026-11-20T21:03:00"
}
```

实现要点：

- `personal_service.list_docs(public_only=True)` 当前已读取并解析每个 `.md` 的正文，字数计算是同一趟遍历的顺带结果，**不新增 IO 轮次**；
- `monthly` 固定返回近 12 个月并补零，前端不再自己拼月份；
- `categories/tags/types` 全量返回（`/meta` 的 `tags[:24]` 截断不适用于详情态）；
- 60 秒进程内缓存 + 写入版本号失效；文档数超过 2000 时再考虑给 `documents` 加 `words` 列，现在不做。

文案约束：`first_published_at` 实际取「最早公开文章的 `created_at`」，界面必须写「建站天数（按最早公开文章创建日）」，不能写「上线时间」。

#### 11.3.4 `/api/stats/activity/range`（新增，作者）

```json
{
  "months": 12,
  "days": [
    { "date": "2026-11-20", "posts": 1, "logins": 2, "words": 1200, "source": "writing" }
  ],
  "totals": {
    "posts": 120, "logins": 210, "words": 90000,
    "active_days": 88, "current_streak": 3, "longest_streak": 11,
    "first_date": "2025-11-21"
  },
  "words_available": true
}
```

诚实性约束（必须写进 UI 说明）：

1. `documents.updated_at` 只保留**最后一次修改**，所以回退模式下「历史活跃日」是「最后修改日」，同一天多次编辑只计一次；
2. 修改标签、移动文件夹也会更新 `updated_at`（现状），回退模式会虚高；一旦 `writing_daily` 有数据，热力图切到 `source: "writing"`，只认正文保存；
3. `words_available=false` 时，字数相关图例显示「自 2026-11-21 起记录」，不画历史曲线。

#### 11.3.5 `writing_daily`：按日汇总，不用事件表

```sql
CREATE TABLE IF NOT EXISTS writing_daily (
  date    TEXT PRIMARY KEY,          -- 本地日期 YYYY-MM-DD
  added   INTEGER NOT NULL DEFAULT 0,
  removed INTEGER NOT NULL DEFAULT 0,
  saves   INTEGER NOT NULL DEFAULT 0
);
```

写入点：

- `personal_service.create_doc`：`added += word_count(body)`，`saves += 1`；
- `personal_service.update_doc`：仅在**正文变化**时计算 `delta = word_count(new) - word_count(old)`，正数进 `added`、负数进 `removed`，`saves += 1`；
- 只改标签/分类/域/公开状态时**不写**（否则「编辑字数」会被元数据操作污染）。

为什么是日汇总而不是事件表：详情态只需要「每天净增多少」，事件表会带来逐条写入、索引与清理成本，且个人站不需要按文章回溯。代价是丢失单篇明细——接受。

不做事后回填：把今天的总字数写成历史某天是伪造数据。`since` 字段如实返回首次记录日。

#### 11.3.6 uptime 与建站天数

- `server/app/knowledge/stats_service.py` 模块级 `PROCESS_STARTED_AT = time.time()`（避免 `stats_service → main` 的循环导入）；
- `/api/stats/overview` 增加 `uptime_seconds`、`started_at`、`first_published_at`、`site_days`；
- 多 worker 时 uptime 是「当前进程」，文案写「当前服务进程已运行」，不写「站点已运行」；
- `site_days = today - min(public documents.created_at)`。

#### 11.3.7 权限矩阵

| 模块 | 作者 | 访客 |
| --- | --- | --- |
| Stats 全部 | 全量 | 全量（公开数据） |
| Activity 热力图 / 连续天数 | 全量 | 不展示，模块显示「仅作者可见」 |
| Activity 本月发文（公开部分） | 有 | 可给「本月公开 n 篇」，不给登录数 |
| Visit 趋势 / 来源 / 设备 / 热门 | 全量 | 今日/全站 KPI +（待定）7 日总量 |
| Recent / Cats / Tags / Types / Toc | 全量 | 全量 |

规则：后端鉴权是唯一事实源；`detail.access` 只用于外壳提前显示徽标，**不得**用它代替分支渲染。

---

### 11.4 九个组件的详情信息架构

每个组件先定义「主问题」，模块数量硬上限 4，图表数量硬上限 2。答不上主问题的模块删掉。

#### Stats（文章统计）— `dashboard`

- **主问题**：我的内容盘子有多大、长成什么形状？
- **模块**：① KPI 6 格（公开文章 / 累计字数 / 平均字数 / 分类 / 标签 / 最近更新）；② 近 12 月发文柱 + 字数折线（两张独立小图，不做双轴）；③ 分类分布横向条形（篇数 + 字数占比）；④ 标签 Top12 条形。
- **数据**：`/api/blog/stats`。
- **交互**：点分类/标签 → 关闭面板 → 回博客首页并设置筛选。
- **空态**：无公开文章时给「还没有公开文章」；作者额外给「去知识库发布」。
- **改造重点**：内联态也改用真实总字数（`/blog/stats` 或 `meta` 补字段），删除 `excerpt.length*20` 与 `||1200`。

#### Visit（访问统计）— `dashboard`

- **主问题**：内容有没有被看到？从哪里来、被谁看？
- **作者模块**：① KPI 6 格（今日浏览 / 今日访客 / 7 日浏览 / 30 日访客 / 全站浏览 / 建站天数）；② 7/30 日 PV·UV 折线（同轴，可切换）；③ 来源 Top10 + 设备占比（桌面/移动/平板/爬虫）；④ 热门文章 Top10。
- **访客模块**：今日浏览 / 今日访客 / 全站浏览 / 建站天数 四格 + 一句明确的「趋势与来源仅作者可见」；**不开放逐日趋势**（已确认，避免扩大公开数据面）。
- **脚注**：当前服务进程已运行 `hh:mm:ss`（来自 `uptime_seconds`），与「建站天数」分两行，不合并。
- **数据**：`/api/stats/{overview,trend,top-posts,sources,devices}` + 新增字段。
- **交互**：热门文章点击 → 关面板 → 打开文章。
- **删除**：前端 `setInterval` 计算的「本次运行」。

#### Activity（每月活跃度）— `dashboard`

- **主问题**：这一年我到底有多勤？
- **模块**：① KPI 6 格（建站天数 / 累计活跃天数 / 当前连续 / 最长连续 / 本年发文 / 本年净增字数）；② 近 12 个月日历热力图（53 周 × 7 行，周一为首列），颜色 = 当日活跃强度，可切「发文 / 登录 / 综合」；③ 月度发文柱 + 净增字数折线（两张独立图）；④ 0–23 时段分布；⑤ 最近 5 个活跃日列表（日期 + 发文 + 登录 + 字数）。
- **数据**：`/api/stats/activity/range?months=12` + `/api/stats/writing?days=365`。
- **热力图交互**：单实例 tooltip（事件委托），格式「11 月 20 日 · 发文 1 · 登录 2 · 净增 1200 字」；点格子 → 下方列出当天文章标题（作者可点开）。
- **诚实说明**（图例旁固定一行）：历史数据按「文章最后修改日」统计；净增字数自 2026-11-21 起记录。
- **空态**：本月无活动 → 灰色空格 + 「本月还没有记录」，不画零值柱。

#### Recent（最新发表）— `split`

- **主问题**：最近写了什么？不跳走能看多少？
- **左列**：拉取 `GET /api/blog/posts?page_size=50`，按「今天 / 本周 / 本月 / 更早」分组；每项：标题、日期、形态、分类、字数（需列表项补 `words`，或在选中后懒取）。
- **右列**：选中项预览——标题、元信息、正文前 ~800 字（去 Markdown 标记的纯文本 + 基本段落）、标签、目录、`阅读全文`。
- **交互**：`j/k` 切换、`Enter` 打开；打开 = `closeWidgetPopup()` → `nextTick()` → `blog.openPost(id)`。
- **关键陷阱**：预览**不得**调用 `blog.openPost`。`WidgetStage` 监听 `blog.currentPost.id`，一旦赋值会立即关掉面板。预览必须在组件内用局部变量 + `blogApi.post(id)` 取数，并在切换选中时 `abort()`。
- **数据**：列表接口（公开，无需作者）；预览详情接口（公开）。
- **空态**：无公开文章 → 「还没有公开发布」。

#### Cats / Tags / Types — `list`

- **主问题**：我有哪些分类/标签/形态，分布如何？
- **模块**：搜索框 + 全量列表（名称、篇数、字数、占比条）+ 底部合计。
- **排序**：默认按篇数降序，可切「名称」。
- **交互**：点击项 → 关闭面板 → 回首页并设置筛选（`setCat/tag/type`）。
- **Tags 数据**：`/meta` 的 `tags` 被截断为 24 条，详情态改用 `/api/blog/stats.tags` 全量。
- **Types**：详情态**只读 + 筛选**；启用哪些形态仍在设置面板（`SettingsSidebar`）编辑，避免弹窗内出现未保存草稿。
- **空态**：无数据时给「还没有分类 / 标签」。

#### Toc — `list`

- **主问题**：这篇文章的结构是什么？我读到哪了？
- **模块**：完整 H1–H4 缩进树、当前标题高亮、阅读进度条、字数与预计阅读时长、回到顶部。
- **数据**：`blog.currentPost.toc`（缺失时 `parseToc(content)`）。
- **改造重点**：现 `TocPanel` 只有点击设置的 active，没有滚动联动，且只区分两级缩进；详情态需要 `IntersectionObserver` 监听标题元素做 scroll spy，并按 level 计算缩进。
- **空态**：无当前文章 → 「打开一篇文章后显示目录」（内联已有此文案）。

#### Music — 仍走 `MusicStage`

- 视觉舞台 + 药丸控制栏 + 队列/DIY 抽屉，不进入通用详情栅格；`mode` 不适用。

---

### 11.5 视觉与图表规范

- **图表基元只做三个**，放在 `components/widgets/detail/`：`SparkLine`（单折线 + 面积）、`BarList`（横向条形 + 数值）、`HeatCalendar`（年月历热力）。三处以上复用才允许新增基元。
- **不做双轴**：篇数与字数单位不同，画成两张小图；双轴会制造虚假相关性。
- **不做多切片饼图**：分类 > 6 时用条形；形态 ≤ 5 可用环形，但必须有图例和数值。
- **数字格式**：≥10000 显示「1.2 万」，保留一位小数；百分比保留整数；单位不省略（「篇 / 字」）。
- **颜色**：只走语义令牌（`--brand`、`--brand-2`、`--brand-3`、`--mint`、`--ink-3`）；热力 4 档用 `color-mix` 生成；暗色单独校验对比度。
- **动效**：KPI 数字一次性 count-up（复用 `StatsWidget` 现有的数字动画，`fxLevel==='low'` 直接落值）；图表入场只做 opacity + translateY，禁止逐点生长动画超过 300ms。

---

### 11.6 性能、响应式与可访问性

**性能预算**

- 打开详情到首屏可读 ≤ 300ms（本地服务）；请求并行发起，`Promise.allSettled` 保证单模块失败不拖垮；
- 单面板 SVG 节点 ≤ 1500；热力图 365 格用 CSS Grid（不用 365 个组件实例），tooltip 全局一个；
- 滚动容器只允许一个（`.wstage-body`），禁止模块内部再嵌滚动；
- `prefers-reduced-motion` 与 `fx=low` 下关闭所有入场动画与 count-up。

**响应式断点**（基于 `.wstage-body` 容器宽度）

| 宽度 | 行为 |
| --- | --- |
| < 560 | 强制单列；`split` 退化为「列表 → 点开预览」两屏，不并排 |
| 560–820 | 2 列；KPI 3 列 |
| > 820 | 3~4 列；`dashboard` 模块按 span 排布 |
| > 1400 且全屏 | 4 列；`activity` 热力图铺满，`visit` 来源与设备并排 |

移动端（< 640 视口）：窗口态默认改为全屏 sheet，避免 380×320 的可用区。

**可访问性**

- `role="dialog" aria-modal="true" aria-label` 沿用；
- 图表必须有文字等价：`aria-label` 给「近 7 天浏览：…」或提供表格化摘要；
- 颜色不是唯一编码：热力图格子同时有 `title`/tooltip 数值；条形图带数字；
- 键盘：面板可 Tab 遍历，`Enter` 激活，`Esc` 逐层退出。

---

### 11.7 风险与取舍

1. **历史不可重建**：`documents.updated_at` 只有最后修改时间，历史热力图必然低估；`writing_daily` 只能从上线日起记录。已确认**不用 git 历史回填**，历史区域如实标注「无记录」。
2. **元数据修改污染活跃度**：现状改标签/移动文件夹也会更新 `updated_at`。`writing_daily` 只认正文变化；在它生效前，热力图文案必须写明「按最后修改日」。
3. **权限分裂的维护成本**：作者/访客两套模块会双份测试。用「模块级能力声明 + 统一的 `forbidden` 组件」收敛，禁止在组件里散落 `auth.isAuthor` 分支。
4. **删除 zoom 的观感回退**：第 47 轮的「内容随窗口变大」是有意设计，本次推翻会改变肌肉记忆；必须单独做一次窗口/全屏视觉验收，并在变更记录里说明原因。
5. **全盘扫描成本**：`/api/blog/stats` 每次都要读全部 Markdown。当前量级可接受，且 `/meta` 已在做同样的事；设 60s 缓存与 2000 篇阈值，超过再上 `documents.words` 列。
6. **模块膨胀**：详情态最容易被加成一屏十几个图。硬约束「每组件 ≤ 4 模块、≤ 2 图表」，新增模块必须替换而不是追加。
7. **统计口径漂移**：详情态与内联态、`/blog/meta`、`/stats/*` 三处数字必须一致。用后端测试断言 `stats.total_posts === meta.total`、`sum(monthly.posts) === total_posts`、`total_words === Σ word_count`。
8. **预览接口误触发关窗**：`blog.openPost` 会触发 `WidgetStage` 的切页 watcher，这是最容易踩的实现陷阱（见 11.4 Recent）。
9. **尺寸记忆碎片化**：按 layout 记忆只有 3 个键，可接受；不要按 widget 记忆（9 个键且用户预期不一致）。
10. **「编辑字数」被误解为击键量**：净增字数会出现「改了一整天但净增 0」的情况，文案必须写「净增」，并在 tooltip 说明「同一段反复改写可能不增加净字数」。

---

### 11.8 分期与验收

按「先真实、再框架、后内容丰富」排序，避免在假数据上做漂亮图表。

| 阶段 | 内容 | 验收 |
| --- | --- | --- |
| P0 真实性基线（✅ 2026-11-21 已落地，ADR-63） | `/api/blog/stats`；`StatsWidget` 改真实数据并删除估算与 `||1200`；`/stats/overview` 增 `uptime_seconds/site_days/first_published_at`；`VisitWidget` 删除会话计时器 | 面板数字与接口一致；`stats.total_posts === meta.total`；新增后端单测通过（后端全量 199 passed；`vue-tsc` 通过） |
| P1 框架层（✅ 2026-11-21 已落地，ADR-64） | `detail` 元数据 + `mode`；去 `zoom`；按 layout 记忆尺寸；最小化改 `v-show`；五态组件；focus trap；`useWidgetDetail` | 以 Stats 为试点：窗口/全屏/最小化/关闭均正确；最小化恢复后滚动位置不丢（浏览器实测通过；`vue-tsc` + vitest 53 passed） |
| P2 三个仪表盘（✅ 2026-11-22 已落地，ADR-65） | Stats 详情、Visit 详情（含访客层）、Activity 详情（12 月热力 + 连续天数） | 一屏能回答该组件的主问题；作者/访客文案正确；无假数据（Stats 标签 Top 12、Visit 作者 6 KPI / 访客 4 KPI 分流、Activity 12 月热力 + 连续天数均浏览器实测通过；后端 203 passed、`vue-tsc` + vitest 53 passed） |
| P3a 记录与列表（✅ 2026-11-22 已落地，ADR-66） | Recent 双栏预览 + j/k；Cats/Tags/Types 全量搜索 + 条目文章列表；列表项补真实 `words`；按文章 ID 精确阅读数 | 可从面板内读完摘要并打开文章；标签全量不被 24 截断；访客不显示逐篇阅读数 |
| P3b 目录 scroll spy | Toc 跟随阅读页滚动高亮 | 待办（与阅读页滚动容器单独对齐） |
| P4 写作流水 | `writing_daily` 表 + 保存时净增计算 + `/stats/writing` + 活动页字数口径切换 | 净增字数在保存后 60s 内可见；元数据修改不计数；`since` 文案正确 |
| P5 可选 | 实时在线（访问趋势与 git 回填已明确不做） | 单独立项，不默认实施 |

依赖关系：P2 的 Activity 字数模块依赖 P4；若先做 P2，则字数区显示「自记录日起」空态，不画估算曲线。

---

### 11.9 已确认决策（2026-11-21）

| # | 决策 | 结论 |
| --- | --- | --- |
| 1 | 访客点开访问统计 | **只给总量**（今日浏览 / 今日访客 / 全站浏览 / 建站天数）+「趋势与来源仅作者可见」，不新增公开逐日数据 |
| 2 | 历史活跃与历史字数 | **不用 git 回填**；只从 `writing_daily` 首次写入日起记录，历史区如实显示「无记录」 |
| 3 | 详情窗口尺寸记忆 | **按 layout 记忆**（dashboard / split / list 三键） |
| 4 | Types 详情态 | **只读 + 筛选**，形态清单仍在设置面板编辑 |
| 5 | 实施起点 | **P0 数据真实性基线**：先让所有数字可信，再动框架与图表 |

---

### 11.10 第 72 轮修订：详情态视线与填充（2026-11-22）

P2 实测暴露的问题不是「数据不够」，而是**版面没有把注意力放在内容上**：内容与窗口按钮争抢右上角、图表靠上导致下方大片空白、图表只有刻度没有数值。P3 的 Recent / Cats / Tags / Types 也顺势补上「数据 + 文章」的主从结构。以下为落地口径。

#### ① 顶部安全区（全局，不改内容组件）

- `WidgetStage` 的非音乐内容区在**窗口态**固定留出 `34px` 顶部安全区（全屏 / <640 sheet 仍为 52px），与右上角「最小化 / 全屏 / 关闭」按钮带分离。
- 内容组件不再自己猜按钮位置；各详情的「刷新」仍在标题行右侧，但起点已低于按钮带，**不重合**。
- 原则：外壳负责「按钮占位」，组件负责「内容排版」；以后新增详情组件零成本继承。

#### ② Dashboard 纵向填充（Stats 为首个样板）

- 详情根节点 `height:100%`，主栅格 `flex:1`；KPI 与底部列表为 `auto`，**图表行 `minmax(220px, 1fr)`**——窗口变高时由图表吸收增量，而不是在底部留白。
- Stats 结构：KPI 6 格 → 近 12 月发文（整行、可伸展）→ 分类分布 / 标签 Top 12 并排。
- 图表可读性：柱顶直接标数值、月份写「11 月」、加 0 / 中值 / 峰值三条基准线；数值同时保留在 `title` 中，颜色不是唯一编码。
- Visit 趋势补起止日期与峰值标注，图高从 140 提升到 200；Activity 月度柱同样在柱顶标篇数。
- 不为了填满而新增假模块；内容不足时宁可让图表变大。

#### ③ Recent（最新发表）— `split`

- **左列**：`GET /api/blog/posts?page_size=50`，按「今天 / 本周 / 本月 / 更早」分组；行内显示标题、日期、形态、分类、字数（`DocListItem.words`，由后端按正文真实词数补齐）。
- **右列**：选中项预览——标题、日期、分类、标签、字数、预计阅读、**阅读数（仅作者）**、正文前 ~800 字纯文本、目录、`阅读全文`。
- 预览数据用**组件内局部变量 + `blogApi.post(id)`**，切换选中即 `abort()`；**禁止**在预览里调用 `blog.openPost`（会触发 WidgetStage 的切页 watcher 直接关窗）。
- 阅读数来自新增 `GET /api/stats/post-views?ids=`（作者专属）；访客预览不显示阅读数，不把「0」当成「没人看」。
- 键盘：`j/k` 切换、`Enter` 打开；仅在详情态、且焦点不在输入框时生效（不劫持方向键滚动）。
- `<560` 容器：退化为「列表 → 点开预览」两屏，预览顶部给「返回列表」。

#### ④ Cats / Tags / Types — `split`（由 `list` 升级）

- 为什么不保持单列：用户要在面板里同时看到「分布」与「具体文章」，单列只能二选一。
- **左列**：搜索框 + 排序（篇数 / 名称）+ 全量列表（名称、篇数、字数、占比条）。
- **右列**：选中项的概览（篇数 / 字数 / 占比）+ 最近 20 篇文章（标题、日期、形态、字数），点击直接打开阅读页。
- 数据：`/api/blog/stats`（分类/标签/形态全量，不截断）；文章列表按 `category / tag / content_type` 过滤，选中切换时 `abort()` 上一次请求。
- Types 仍**只读 + 筛选**；形态清单在设置面板编辑。
- 底部/头部提供「回首页筛选」：关面板 → 回首页 → 设置对应筛选；不静默改变用户当前列表。
- 三类共用 `GroupDetail.vue`（一份主从结构 + 三种数据适配），避免三份重复实现。

#### ⑤ 顺带明确

- 列表项 `words` 只在正文已加载时计算（`include_body=True` 的博客链路），后台管理列表不为此额外读盘。
- Toc 的 scroll spy 不并入本轮，单独作为 P3-b，避免与阅读页滚动容器耦合过深。
