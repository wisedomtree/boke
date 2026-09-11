# 前端动效与间距统一设计规范 v1.2

> 创建日期：2026-09-10 ｜ 修订：2026-09-11（v1.2 视图切换分区编排 + 主区间距扩幅）
> 触发任务：README 之「5 项 UI/动效优化」——任务2（间距统一）、任务3a（抖动根治）、任务3b（本文档）；
> v1.1：需求2（时长/曲线精简为 3+2）、需求3（主区间距可调）
> v1.2：主区间距范围扩至 0.4~1.9；首页↔展示改为「分区编排」切换（左区自下方升入、中区横扩到右区）
> 原则：动效是为「状态变化」服务的，不是装饰；时间长度与曲线统一成 token，避免各组件自造节奏。

---

## 1. 两大动效曲线常量

页面/组件级过渡统一从以下两组曲线中选取，**不得新增其他 cubic-bezier**：

| 常量 | 曲线 | 用途 | 触感 |
| --- | --- | --- | --- |
| `--ease-out` | `cubic-bezier(.16, 1, .3, 1)` | 主用：进入、浮现、缩放、位移（面板进出、视图切换、弹窗） | 快出缓落，Apple 风格主要曲线 |
| `--ease-soft` | `cubic-bezier(.22, 1, .36, 1)` | 整块位移/浮现、宽度与样式渐变（三栏组装、顶栏改宽、面板展开） | 更温和的减速，无过冲 |
| `ease`（裸值） | `ease` | 仅用于 `opacity` / `blur`，不做位移 | 纯淡入淡出 |

> 已废弃：`--ease-out-soft`、`--ease-spring`（原 v1.0 版本）。回弹感不再使用，靠「位移距离 + 减速曲线」表达层次。
>
> 在 `:root` 补充以下 CSS 变量，组件内直接引用，保证全局统一（见 `web/src/styles/app.css`）：
> ```css
> :root{
>   --ease-out:cubic-bezier(.16,1,.3,1);
>   --ease-soft:cubic-bezier(.22,1,.36,1);
>   --dur-fast:.16s;  --dur-mid:.4s;  --dur-slow:.9s;
> }
> ```

## 2. 时长分级（仅三档）

| 级 | token | 时长 | 适用场景 |
| --- | --- | --- | --- |
| 快 | `--dur-fast` | 0.16s | hover、按压、选项切换、列表高亮、小图标变化、离场（leave） |
| 标准 | `--dur-mid` | 0.4s | 面板/内容切换、弹窗进出、视图切换、侧滑展开 |
| 慢 | `--dur-slow` | 0.9s | 页面级编排：三栏组装、Hero 渐次入场与退出跃迁、整屏淡入 |

> 禁止再出现 `.2s/.22s/.25s/.28s/.3s/.32s/.34s/.5s/.55s/.85s/1s` 等自由数值；一律映射到三档之一。

## 3. 页级过渡清单（现状实录）

以下为当前已实现的页面/面板级过渡，作为规范基线（节拍已全部 token 化）：

| 过渡 | 文件 | 触发 | 时长 | 曲线 | 说明 |
| --- | --- | --- | --- | --- | --- |
| 首页 ↔ 展示「分区编排」 | BlogView.vue + BlogShowcase.vue | 视图切换 | 去展示：离场 `--dur-fast` 中栏内容先隐 / 入场 `--dur-slow` 编排；回首页：离场 `--dur-mid` 逆向 / 入场 `--dur-mid` 淡入 | `--ease-soft`（位移/宽度）、`ease`（内容显影） | 过渡名按方向切换（`bv-in-sc`/`bv-in-home`），显式 `:duration` 控制 out-in；左区 `translateY(110%)` 自下方升入，右区 `margin-right` 由 `--b-r + --split-w` 收至 0 实现「中区横扩到右区」，iframe 延迟 `--dur-mid` 显影 |
| `.mid`（博客中间列切换） | BlogView.vue | 信息流 ↔ 关于 | `--dur-mid`（离场 `--dur-fast`） | `--ease-out` | `mode="out-in"`，中间列上浮进入 |
| `.bv-cols` 组装淡入 | BlogView.vue | Hero 退场交叉 | `--dur-slow` opacity（.14s delay） | `ease` | 三栏整体浮现 |
| `.bcol` 左右中列入场 | BlogView.vue | 首帧组装 | `--dur-slow`（delay .05/.14/.22s） | transform `--ease-soft` / opacity `ease` | 三栏从各方向飞入聚拢（无回弹） |
| `.layer-blog` / `.layer-kb` 模式切换 | app.css | 顶栏切换 | `--dur-mid`（opacity+transform+visibility） | `--ease-out` | 博客淡出、知识库上浮淡入 |
| `.k-left/.k-right` KB 侧栏入场 | app.css | 进入知识库 | `--dur-mid`（delay .05s） | transform `--ease-soft` / opacity `ease` | 侧栏上浮 |
| `.k-mid` KB 中栏入场 | app.css | 进入知识库 | `--dur-mid`（.08s delay） | `ease` | 中栏纯淡入 |
| Hero 入场 `.bh-txtin/.bh-corner` | BlogHero.vue | 初始页挂载 | `--dur-slow`（corner .4s delay） | `--ease-out` | 文字/角标自下而上渐次浮现 |
| Hero 跃迁退场 `.bh-out` | BlogHero.vue | 滚动进站 | `--dur-slow` 整体 | 主体 `--ease-out`；光带 `--ease-soft`；二进制 `ease` | 变亮放大→光带→文字漂出→淡出 |
| 弹窗 `WidgetStage` | WidgetStage.vue | 弹窗开合 | 遮罩 `--dur-mid` / 卡片 `--dur-mid` + opacity `--dur-fast` | `--ease-out` | 遮罩淡入 + 卡片缩放浮现 |
| 模式面板 `mdh`（KbMid） | KbMid.vue | 解析器面板 | 进入 `--dur-mid` / 离场 `--dur-fast` | `--ease-out` | 面板位移 + 淡入 |
| 检索侧栏 `slide`（AiPanel） | AiPanel.vue | 侧滑展开 | transform/opacity 均 `--dur-mid` | transform `--ease-out` / opacity `ease` | 平移 + 淡入 |
| 认证遮罩 `authFade/authUp` | AuthGate.vue | 登录浮层 | `--dur-mid` | `--ease-out` | 遮罩淡入、卡片上浮 |
| 确认弹窗 `cd-mask` | ConfirmDialog.vue | 二次确认 | `--dur-mid` | `--ease-out` | 遮罩淡入 |
| 阅读设置 `rsd-mask/rsd-card` | ReaderSettingsDialog.vue | 打开设置 | `--dur-mid` | `--ease-out` | 遮罩淡入 + 卡片弹出 |
| 博客面板 `blog-panel` | BlogPanel.vue | 展开/收起 | `--dur-mid` | `--ease-soft` | 宽度/高度渐变 |
| 展示卡片 `sc-card/sc-mini` | BlogShowcase.vue | hover / 选中 | `--dur-fast` | 默认 | 微交互反馈 |

## 4. 触发原则（规范）

- **内容切换（两个不同内容互换）** → 用 Vue `<Transition mode="out-in">`，旧内容先出、新内容后入，避免同栈重叠。
- **同一实例的状态变化（展开/收起、高亮、开关）** → 用类/状态 `transition`，不用 `mode="out-in"`。
- **页面/面板进出** → 统一 `--ease-out` + 标准时长（`--dur-mid`）；页级编排用 `--dur-slow`。
- **整块位移/宽度渐变** → 用 `--ease-soft`（减速、无过冲），避免"弹一下"的廉价感。
- **背景/色调渐变**（主题、模式底色）→ 用 `opacity` + `ease`。
- **列表动画** → 优先 `opacity + transform`，且必须只动画 GPU 属性（`transform/opacity/filter`），避免触发重排/重绘抖动。

### 抖动根治约定（任务3a 结论）
> 根因是：中间列采用 out-in 切换，旧内容卸载瞬间中间列高度短暂归零导致整列高度突变；且 Lenis 滚动未复位残留滚动位置。
> 必守：
> 1. 切换 content 的容器设 `--mid-minvh` 保底高度（如 `min-height:calc(100vh - var(--tb-h) - 12px)`），避免 out-in 间隙塌陷。
> 2. `watch(view, resetScroll)` 在切换即归零滚动，杜绝滚动残留造成的跳动。
> 3. 两层 `<Transition>`（整视图 + 中间列）务必各自 `mode="out-in"`，互不叠加 live 状态。

## 5. 间距 token 表（任务2 结论 + 需求3 主区间距）

统一用现有间距 token，禁止裸露像素数字：

| token | 值 | 语义 / 适用 |
| --- | --- | --- |
| `--sp-1` | 4px | 细密间距（图标内距、紧凑行） |
| `--sp-2` | 8px | 常规内边距（组件内部、小间隔） |
| `--sp-3` | 12px | 标准间隔（widget 间、栏内段距） |
| `--sp-4` | 16px | 组件外边距、面板内边距 |
| `--sp-5` | 24px | 区块级留白、大分段 |
| `--pad` | (可调) | 知识库舞台左右留白，默认 100px；博客用 `--side-pad:16px` |
| `--gap` | 12px | 知识库栏间/舞台附加间距 |
| `--tb-h` | 58px 等 | 顶栏高度基线（各模式覆盖） |
| `--tb-gap` | 14px | 顶栏下方间距（博客表达为内容区 padding-top） |

### 5.1 主区间距 `--mgap`（需求3，可调 0.4~1.9）

单一滑杆「系统设置 → 主区间距」（设置内标签为「区域间距」），**统一作用于主要大区域之间的间隔**，不影响卡片内部 padding：

| 派生量 | 定义 | 作用区域 |
| --- | --- | --- |
| `--mgap` | 0.4 ~ 1.9（默认 1），由 `ui.mainGap` 下发 | 全局倍率 |
| `--split-w` | `calc(11px * var(--mgap))` | **三栏之间唯一缝隙来源**（Split 拖拽条两侧），博客与知识库共用 |
| `--st-top` | `calc(74px + 16px * var(--mgap))` | 知识库舞台顶距（顶栏 ↔ 三栏） |
| `.bv-content` padding-top | `calc(var(--tb-h) + var(--sp-2) * var(--mgap))` | 博客顶栏 ↔ 内容区 |

> **统一原则**：
> 1. 同类区域间隔必须引用同一 token；主区域间隔一律乘 `--mgap`。
> 2. 栏间缝隙的**唯一来源**是 `--split-w`——侧栏（`.blog-side`/`.kcol`）不允许再留水平 padding，
>    否则固定 padding 会叠加在拖拽条两侧，且不受滑杆控制（v1.1 修复的「首页三栏间距偏大」根因）。
> 3. 卡片内部 padding 不受 `--mgap` 影响，保证「只调区域、不挤内容」。

## 6. 动效审查自查（新增/改动动效时）

- [ ] 曲线是否为 `--ease-out` / `--ease-soft` / `ease` 三者之一？
- [ ] 时长是否落入 `--dur-fast` / `--dur-mid` / `--dur-slow` 三档之一？
- [ ] 内容切换是否用了 `mode="out-in"`？
- [ ] 是否只动画 GPU 属性（transform/opacity/filter）？
- [ ] 是否引用了间距 token（`--sp-*` / `--mgap`）而非裸像素？
- [ ] 主区域间隔是否乘了 `--mgap`？栏间缝隙是否只由 `--split-w` 提供？
