# 前端动效与间距统一设计规范 v2.0

> 创建日期：2026-09-10 ｜ 修订：2026-11-02（v2.0 第59轮：Hero 三栏改纯位移零渐显、中区面恒不透明、侧栏换套动画优先级统一）
> 触发任务：README 之「5 项 UI/动效优化」——任务2（间距统一）、任务3a（抖动根治）、任务3b（本文档）；
> v1.1：需求2（时长/曲线精简为 3+2）、需求3（主区间距可调）
> v1.2：主区间距范围扩至 0.4~1.9；首页↔展示改为「分区编排」切换（左区自下方升入、中区横扩到右区）
> v1.3：第50轮需求4——补「全量动画清单」（位置/触发/属性/时长/曲线/降级/文件），
> 补「模式切换几何不变式」，并把遗留的自由时长（320/480/.44s）收编进三档 token。
> v1.4：第52轮用户 3 点——① 删除全站文字包边（与本文件无关，见 ADR-46）；② 博客首页 ↔ 知识库
> 切换重做：整层不再做 opacity（玻璃祖先不能透明）、三栏错半拍交叉淡入、顶栏描边改「颜色插值」、
> 顶栏导航与右簇不再 `v-if` 直切；③ 时长整体放慢并新增 `--dur-page`（跨模式/跨页大件位移），
> 明确「禁止硬切」与「玻璃元素不得有 opacity<1 的祖先」两条硬约束。
> v1.5：第53轮用户反馈「视图切换仍是换个页面」——改为**统一中间区域**：博客中区 / 关于卡 / 展示 frame / 知识库中栏
> 视为同一块「面」，只补间**矩形（宽 + 高）**，内容（`.mid-body`）只负责「先消失 → 矩形插值 → 再出现」；
> 左右侧栏改为**整栏画入/画出屏幕**，侧栏组件换套改 `TransitionGroup`（移出者滑出、其余上移补位、插入者延迟滑入）；
> 展示页改为「左列表 + 一条可拖拽分隔条 + 右 frame 即中区」；打开文章也走同一套中区补间。
> v1.6：第54轮用户 3 点——① **整栏移出必须是「屏幕外」而不是「舞台外」**：舞台居中定宽，`-100%` 只保证离开舞台，
> 残边会停在图层裁剪边界上（新增 `--edge-x` = 舞台左右边界到视口的距离）；② **内容在补间中途就淡回**
> （`--dur-fast` 隐去后立即以 `--dur-mid` 淡入，与矩形 0.72s 补间重叠），不再「变完再出现」；且**不得用「加载占位」当量测目标**
> （首页有数据时静默刷新、加载占位撑住信息流高度）；③ **过渡必须声明在基础规则里**（只在状态规则里声明，
> 退出该状态时规则失效 → 属性瞬间回弹，这正是「知识库三栏离开时上弹 90px」的成因）。
> v1.7：第55轮用户 4 点（截图圈出蓝框）—— ① **中区「面」的交接只能是「旧的立刻消失、新的从同一矩形长出来」**：
> 任何长度的淡出都会让旧内容透过还在半透明的新面显示（= 用户看到的「残影」）；② **新面入场压到 35% 不透明度**，
> 消灭「内容未回、面已是满不透明纸白」的纯白闪；三处修正中有一处是**选择器特异性**（`.mid-face.mid-morphing` (0,2,0)
> 永远输给 `.desktop[data-mode=kb] .k-mid` (0,3,0)，导致进入知识库时面从未变透明）；③ **裁剪盒必须恒等于视口**：
> `.layer-blog` 在 kb 态退回舞台宽 + `overflow-x:hidden` 会在视口内 89px 处切掉滑出中的整栏（= 用户圈出的蓝框），
> 同时 `.stage-wrap` 的 `bottom:22px` 让内容在距屏幕底边 22px 处就消失；④ scoped CSS 里用普通后代选择器命中
> 子组件的非根元素（`.sc-frame`）永远不生效，必须 `:deep()`。
> v1.8：第56轮用户 2 点——① **中区内容必须是「整块区域」渐隐渐显**：`BlogMain` 内的 `<Transition name="post">`
> 让新旧内容各隐各显，已删除；`useMidMorph` 在「新旧矩形相同」的分支也走 `.mid-body-fade`（内容整块先隐后显），
> 统一为唯一透明度入口；② **初始页 → 博客首页的三栏进入重新分工**：左右栏只渐显（去横移）、中区从下往上抬入（7vh），
> 且三栏显示层级必须压在银河之上（`.stage-wrap` z65 + `.layer-blog` 交还指针给封面）。
> 原则：动效是为「状态变化」服务的，不是装饰；时间长度与曲线统一成 token，避免各组件自造节奏。
> **v2.0：第59轮用户 5 点中的 3 点动效修正**——① **Hero 三栏进入不再有半透明中间态**：左右栏从**屏幕外**纯位移滑入（去 opacity）、中区自 `100vh` 抬入，分隔条以陡壁（`min(1, hp*20)`）等同硬切；
> ② **中区「面」永不改 opacity**：删除 `.mid-face.mid-morphing{opacity:.35}`——半透明白面会让舞台底色透上来，读作「背景变灰」；现在只有 `.mid-body` 内容显隐，背景色恒定；
> ③ **侧栏换套动画左右一致**：根因不是类名而是 **CSS 优先级覆盖**——`.widget-c` 后置的 `transition:transform --dur-fast`（0,1,0）压过更早的 `.wset-r-*`（0,1,0），右侧 move/enter/leave 变成 0.18s 且丢失 opacity；统一提升到 `.wgroup>:is(.wset-l-*, .wset-r-*)`（0,2,0），并删除低画质档 `html[data-fx=low] .widget-c{transition:none}`。

---

## 1. 两大动效曲线常量

页面/组件级过渡统一从以下两组曲线中选取，**不得新增其他 cubic-bezier**：

| 常量 | 曲线 | 用途 | 触感 |
| --- | --- | --- | --- |
| `--ease-out` | `cubic-bezier(.16, 1, .3, 1)` | 主用：进入、浮现、缩放、位移（面板进出、视图切换、弹窗） | 快出缓落，Apple 风格主要曲线 |
| `--ease-soft` | `cubic-bezier(.22, 1, .36, 1)` | 整块位移/浮现、宽度与样式渐变（三栏组装、顶栏改宽、面板展开） | 更温和的减速，无过冲 |
| `ease`（裸值） | `ease` | 仅用于 `opacity` / `blur` / 颜色，不做位移 | 纯淡入淡出 |

> 已废弃：`--ease-out-soft`、`--ease-spring`（原 v1.0 版本）。回弹感不再使用，靠「位移距离 + 减速曲线」表达层次。
>
> 在 `:root` 补充以下 CSS 变量，组件内直接引用，保证全局统一（见 `web/src/styles/app.css`）：
> ```css
> :root{
>   --ease-out:cubic-bezier(.16,1,.3,1);
>   --ease-soft:cubic-bezier(.22,1,.36,1);
>   --dur-fast:.18s; --dur-mid:.5s; --dur-slow:1.05s; --dur-page:.72s;
> }
> ```

## 2. 时长分级（四档）

| 级 | token | 时长 | 适用场景 |
| --- | --- | --- | --- |
| 快 | `--dur-fast` | 0.18s | hover、按压、选项切换、列表高亮、小图标变化、离场的淡出、交叉淡入的「错半拍」延迟 |
| 标准 | `--dur-mid` | 0.5s | 面板/内容切换、弹窗进出、中栏视图切换（首页↔关于）、首页↔展示、顶栏右簇交叉淡入 |
| 页级 | `--dur-page` | 0.72s | **跨模式/跨页面的整块位移**：博客↔知识库的两层淡出淡入、顶栏几何（top/width/radius/描边色/阴影）、舞台宽度、内容顶距、知识库三栏淡入 |
| 慢 | `--dur-slow` | 1.05s | 页面级编排：Hero 渐次入场与退出跃迁、整屏淡入、背景底色渐变 |

> 为什么新增 `--dur-page`：模式切换是「整块区域换位置」——顶栏从贴顶无圆角变成悬浮卡片、舞台从博客容量宽度扩到窗口宽。
> 这类大件位移若与弹窗共用 0.5s，观感仍是「滑过去但很快」；单独一档 0.72s 才能读成「推过去」。
>
> 为什么整体放慢：v1.3 的 `.4s + --ease-out` 前段速度极快（曲线在 20% 时间已完成约 60% 位移），
> 用户看到的实际是「一帧跳到位、后面只是收尾」，反馈是「都是硬切换」。现在 mid→0.5s、slow→1.05s，
> 并规定内容互换必须交叉淡入（见 §4.2）。
>
> 禁止再出现 `.2s/.22s/.25s/.28s/.3s/.32s/.34s/.44s/.55s/.85s/1s` 等自由数值；一律映射到四档之一。
> 历史遗留的 `.mid`（原 320ms）、`.bv-swap`（原 480ms）、滚轮触顶回弹（原 .44s）均已收编到 token。

## 3. 全量动画清单（v1.3 新增 / v1.4 更新模式切换与顶栏）

### 3.0 读表约定

- **位置**＝动画作用的 DOM 元素（CSS 选择器或组件内视图名）。
- **属性**只允许 `transform / opacity / filter / backdrop-filter / background-color`；出现 `width/height/top/left` 时必须是「几何不变式」要求的整块补间（见 §5）。
- **降级**：`html[data-fx=low]` 关闭装饰性动画；`prefers-reduced-motion: reduce` → 自动 `low` 档（`composables/fx/quality.ts`）。

### 3.1 初始页（Hero）：进度驱动，不是 transition

Hero 不使用 CSS 定时器，而由滚动/点击推进统一进度 `p`，逐帧写成 `html` 上的 `--hp-*` 变量，CSS 只做「子进度 → 位移/透明度」的线性映射（`blog/heroTiming.ts` + `blog/BlogHero.vue`）。

| 位置 | 触发 | 属性 | 时长（秒，名义） | 曲线 | 文件 |
| --- | --- | --- | --- | --- | --- |
| `.bh-txtin>*` 文案上浮 | 初始页挂载 | transform + opacity | `--dur-slow` | `--ease-out` | BlogHero.vue |
| `.bh-corner` 角标 | 初始页挂载（delay .4s） | transform + opacity | `--dur-slow` | `--ease-out` | BlogHero.vue |
| 左右文字 / 播放器移出 | 滚轮/点击推进 p | transform + opacity | 0.32 | `--ease-out` | HERO_SEQ.textOut |
| 01 地球 → 银河 成形 | 同上，并行 | opacity + scale | 0.40 | `--ease-soft` | HERO_SEQ.gfxMorph |
| 银河渐隐 | p ∈ [0.44, 0.96] | opacity | 0.52 | `ease` | HERO_SEQ.gfxOut* |
| 相机前推 / 视角归位 | p ≥ 0.36 | 相机位置（three） | ≈0.74 | 时间常数 | HERO_SEQ.camPushStart |
| 三栏进入（左） | p ∈ [0.44, 0.76] | translateX `(-100% - split-w - edge-x)` → 0（**纯位移，无 opacity**） | 0.32 | `--ease-soft` | HERO_RANGE.left |
| 三栏进入（右） | p ∈ [0.44, 0.76] | translateX `(100% + split-w + edge-x)` → 0（**纯位移，无 opacity**；与左栏**同起点**） | 0.32 | `--ease-soft` | HERO_RANGE.right |
| 三栏进入（中） | p ∈ [0.68, 1.06] | translateY `100vh` → 0（**从屏幕下方抬入，无 opacity**） | 0.38 | `--ease-soft` | HERO_RANGE.mid |
| 分隔条 | 随左栏进度 | opacity（陡壁 `min(1, hp*20)`，等同硬切） | 同左栏 | `ease` | BlogView.vue `.split` |
| 持续背景：星点/光标/轨道 | 常驻 | opacity / rotate | 1.05s / 3.2s / 20~60s | `steps` / `ease-in-out` / `linear` | BlogHero.vue |

> 名义总时长 `HERO_SEQ.total = 1.10s`：点击一键播完时进度在此刻收敛到 1；滚轮可 1:1 拖动、松手吸附两端。
> 常驻动画（星点闪烁、光标、轨道自转）不受 `data-fx` 影响（它们近乎静态，不产生位移噪声）。
>
> **v1.8（第56轮用户反馈）：三栏进入的分工固定为「左右栏只渐显、中区从下往上抬入」**。
> 左/右栏不再带 `translateX`（横移会让「栏目在动」抢走视线，而用户要的是「内容在原位浮现」）；
> 中区带 `translateY(calc(7vh * (1 - var(--hp-mid))))`（900px 高约 63px，是「抬入」而不是「轻浮一下」）。
> **层级硬约束**：hero 期间 `.stage-wrap{z-index:65}` 必须介于银河（`.blog-hero` z60）与顶栏（`.topbar.tb-hero` z70）之间，
> 且 `.layer-blog` 置 `pointer-events:none` —— 三栏要「浮在银河之上」显形，而滚轮/拖动/点击仍由封面接住。
> 中栏（`.b-mid`）依旧**不得常驻 `will-change:opacity`**（超长内容会炸合成层导致顿挫）。
>
> **v1.9（第57轮用户反馈「侧边栏左右的动画不一样」）：左右栏改为同一起点 `rightInStart = leftInStart = 0.44`**。
> 旧值 0.56 让右栏比左栏晚 0.12s（约 p 轴 11%），肉眼读作「左快右慢、两边不是同一个动画」；节奏从「左→右→中」改为「两翼同时 → 中心」。
>
> **v2.0（第59轮用户反馈）：三栏进入改为「纯位移、零渐显」**。旧方案左右栏只改 opacity（用户读作「渐显」），
> 中区 `7vh` 抬入同样带 opacity（三块都有「半透明中间态」）。现改为：
> - 左右栏 `translateX(±(100% + --split-w + --edge-x))` → 0：从**屏幕外**整栏滑入（`--edge-x` 保证离开的是视口而不是舞台）；
> - 中区 `translateY(100vh)` → 0：从**视口下方**抬入；封面期间（p < 0.68）它在视口外，因此不需要用 opacity 遮；
> - `.split` 用 `min(1, calc(var(--hp-left) * 20))`：进度过 5% 就满不透明，视觉等同硬切，避免细线淡入。
> 关键收益：三块内容的**最终不透明度恒为 1**，不存在「渐显」过程；也避免 `will-change:opacity` 在长内容上压合成层。
> **层级硬约束不变**：hero 期间 `.stage-wrap{z-index:65}` 介于银河（z60）与顶栏（z70），`.layer-blog` 仍 `pointer-events:none`。

### 3.2 视图 / 模式切换

| 位置 | 触发 | 属性 | 时长 | 曲线 | 文件 |
| --- | --- | --- | --- | --- | --- |
| 博客层（`.layer-blog`） | 顶栏模式切换 | **不做 opacity**（恒 1，离开只切 `pointer-events`），显隐下放到栏位与面自身 | 无 | 无 | app.css `.layer-blog` |
| 知识库左右栏（`.k-left/.k-right`） | 同上 | translateX ±(`100% + --split-w + --edge-x`) + opacity（**离开侧立即整栏滑出屏幕，进入侧延迟 `--dur-page*.26` 从屏幕两侧滑入**） | `--dur-page` | `--ease-soft` / `ease` | app.css `.k-left/.k-right` |
| 知识库中栏淡入（`.k-mid`） | 同上 | opacity（玻璃所在元素，进入侧延迟 `--dur-page*.2`；**width/height 必须一并声明**，否则整条覆盖面补间） | `--dur-page` | `ease` | app.css `.k-mid` |
| 博客左右栏（`.b-left/.b-right`） | 同上（反向镜像） | translateX ±(`100% + --split-w + --edge-x`) + opacity | `--dur-page` | `--ease-soft` / `ease` | app.css `.b-left/.b-right` |
| 知识库整层（`.layer-kb`） | — | **不做 opacity**（恒 1，只切换 `pointer-events`） | 无 | 无 | app.css `.layer-kb` |
| 顶栏几何（top / width / radius） | 同上 | top / width / border-radius | `--dur-page` | `--ease-soft` | app.css `.topbar` |
| 顶栏描边色（`--tb-edge-top`） | 同上 | border-top-color（**宽度恒 1px，只插值颜色**） | `--dur-page` | `--ease-soft` | app.css `.topbar` |
| 顶栏投影 | 同上 | box-shadow | `--dur-page` | `--ease-soft` | app.css `.topbar` |
| 顶栏博客导航收起（`.top-nav`） | 同上 | max-width / margin-left / opacity（配 `inert`，不再 `v-if` 直切） | `--dur-page` | `--ease-soft`（宽度）/ `ease`（透明度） | app.css `.top-nav` |
| 顶栏右簇互换（访客簇 ↔ 作者簇） | 同上（登录态） | opacity（`<Transition>` 交叉淡入；离场者绝对定位不占宽） | `--dur-mid` | `ease` | TopBar.vue `.tb-cluster-*` |
| 顶栏搜索范围徽标 | 模式切换（作用域变化） | background / color | `--dur-mid` | `ease` | app.css `.scope` |
| 模式开关滑块 | 点开关 | left / width（2px 级微位移） | `--dur-page` | `--ease-soft` | app.css `.mt-thumb` |
| 舞台宽度 `--sw` | 同上 | width | `--dur-page` | `--ease-soft` | app.css `.stage-wrap` |
| 知识库上留白（`.layer-kb` 的 `padding-top`） | 同上 | padding-top（**过渡与基础值都写在基础规则上**，退出 kb 时不失效 → 双向平滑；基础值＝博客内容顶距，两层三栏起点同高） | `--dur-page` | `--ease-soft` | app.css `.layer-kb` |
| 博客内容顶距 / 宽度 | 同上 | padding-top / width | `--dur-page` | `--ease-soft` | BlogView.vue `.bv-content` |
| 中区矩形（`.mid-face`：博客中区 / 关于卡 / 展示 frame / 知识库中栏） | 视图切换、打开/关闭文章、模式切换 | **width + height**（px→px 补间；见 §3.2.1）——**第59轮起不再有 opacity**（面恒不透明，避免白底透出变灰） | `--dur-page` | `--ease-soft` | composables/useMidMorph.ts + app.css `.mid-face` |
| 中区内容（`.mid-body`） | 同上 | opacity（以 `--dur-fast` 隐去 → **`--dur-fast` 之后立刻以 `--dur-mid` 淡回**，与矩形补间重叠，不等到补间结束） | `--dur-fast` / `--dur-mid` | `ease` / `--ease-out` | app.css `.mid-body` / `.mid-morphing` |
| 博客左右栏整块（`.b-left/.b-right`） | 三栏 ↔ 展示 | translateX ±(`100% + --split-w + --edge-x`) + opacity（fwd 离场滑出 / back 入场滑入，入场延迟 `--dur-page*.18`） | `--dur-page` | `--ease-soft` / `ease` | BlogView.vue `.bv-swap-*` |
| 展示页左列表（`.sc-side`） | 展示 ↔ 三栏 | translateX ±(`100% + --split-w + --edge-x`) + opacity（与左右栏方向镜像） | `--dur-page` | `--ease-soft` / `ease` | BlogShowcase.vue |
| 侧栏组件换套（`.wgroup`） | 首页 ↔ 关于（组件增减） | `<TransitionGroup>`：`move` 补位（FLIP）+ leave 留原槽位向同侧滑出 + enter 先占位、延迟 `--dur-page*.34` 同侧滑入；**transition 必须写在 `.wgroup>:is(.wset-l-*, .wset-r-*)`（0,2,0）**，否则被卡片自身的 `transition:transform`（0,1,0）覆盖 | `--dur-page` | `--ease-soft` | app.css `.wgroup` / `.wset-l/.wset-r` |
| 展示页分隔条（`.bv-sc` 内 `<Split>`） | 拖拽调整左列表宽度 | `ui.cols.sc_l`（180~420，`setCol` 落盘；独立于博客左栏）；拖动中无过渡 | 无（hover 用 `--dur-fast`） | 无 | BlogShowcase.vue + Ui/Split.vue |
| 背景底色切换（博客↔知识库） | 模式切换 | background | `--dur-slow` | `ease` | app.css `.bg-base` |
| 壁纸显隐 | 设置壁纸 | opacity | `--dur-mid` | `ease` | app.css `.bg-wall` |

> **切换编排逻辑（v1.5 重做）**：整层不再有透明度，切换是同一时间轴上的三件事并行：
> ① 离开侧的栏位与面**立即**向两侧滑出 / 缩小到目标矩形；② 进入侧的栏位**延迟一拍**（`--dur-page*.26`）从两侧滑入，
> 中区内容延迟 `--dur-page*.2` 显现；③ 中区矩形**两端同时**开始补间（`--dur-page`），新面以旧矩形入场再长到新矩形。
> 于是观感是「一块区域在变形、两栏从两侧进出」，而不是「淡出一页、淡入另一页」——后者无论多慢都会被读成换页。
> 顶栏几何、舞台宽度、内容顶距全部同为 `--dur-page`，只有一套时间轴，不出现「顶栏先到位、内容后追」。
>
> **v1.6 三条修订**：
> ① **出屏距离按「屏幕」算，不按「舞台」算**：`.stage-wrap` 居中定宽，舞台左右边界离视口还有 `--edge-x`
> （`calc((100vw - --sw) / 2)`，1440×900 实测 blog 态 16px、kb 态 89px）。只写 `-100%` 时栏的右边缘会停在
> 图层裁剪盒内侧，露出 4~5px 细条（实测：b-left 右边缘 93 / `.layer-blog` 左边界 89）。所有「整栏移出」
> 一律加 `± var(--edge-x,0px)`。
> ② **过渡声明写在基础规则上**：写在 `.desktop[data-mode=kb] .layer-kb` 里时，退出 kb 的瞬间这条规则消失 →
> `padding-top` 从 90 直接归 0，知识库三栏整体上弹 90px。现在 `.layer-kb` 基础规则自带
> `padding-top:calc(--tb-h + 16px*--mgap)` 与同一条过渡，kb 态只是覆盖数值（+16px），双向都平滑。
> ③ **内容与几何重叠，不串行**：`mid-morphing` 只在 `--dur-fast`（180ms）内压住内容，之后内容立刻以
> `--dur-mid` 淡回 —— 0.72s 的矩形补间里，内容大约在中段就已出现，不再「变完再啪地出现」。
>
> **v1.7 四条修订**（用户第 55 轮反馈：残影 / 纯白 / 蓝框裁切）：
> ① **旧面瞬失**：离开的「面」一律 `opacity … 0s linear`（`app.css` 的模式规则、`BlogView` 的 `bv-swap-leave-to` 同源），
> 只有「旧的立刻消失、新的从同一矩形长出来」才不会有双曝光。实测 0.18s 淡出已经足够让新旧内容同时可读。
> ② **新面 35% 起亮 → 第59轮撤销**：`.desktop .mid-face.mid-morphing{opacity:.35}` 已被删除（半透明白面会让舞台底色透上来，
> 用户读作「背景变灰」）。现在面恒不透明，只保留 `.mid-body` 内容显隐；选择器特异性问题随规则一并消失（详见 §3.2.1 #9 / #11）。
> ③ **侧栏淡出只留「看得见地滑到屏边」**：kb ↔ blog 的两栏淡出延迟到 62% 行程；唯一例外是展示方向（fwd）的右栏 ——
> 它曾被 35% 半透明的 frame 盖住而必须 `--dur-fast` 快淡。第59轮面恒不透明后该前提已不成立，这条快淡保留为保守值，
> 不再承担「防残影」职责（残影由「旧面瞬失」+ 内容 `opacity` 独立保证）。
> ④ **裁剪盒 = 视口**：`.layer-blog` 两种模式都 `width:100vw`（`margin-left:calc(50% - 50vw)`），
> `.stage-wrap` 的 `bottom` 归零；否则滑出中的整栏/超长内容会在舞台边界（kb 态视口内 89px）被切掉（详见 §5.2 #9）。

#### 3.2.1 统一中间区域（v1.5 新增）

「中间区域」不是某个组件的私有概念，而是一条贯穿博客与知识库的语义：**博客中区（`.blog-main`）/ 关于卡（`.ab-card`）/
展示 frame（`.sc-frame`）/ 知识库中栏（`.k-mid`）是同一块「面」的不同矩形**。

| 角色 | DOM | 标记 |
| --- | --- | --- |
| 博客中区 | `.blog-main` | `.mid-face[data-mid-face=blog]` |
| 关于卡 | `.ab-card` | `.mid-face[data-mid-face=about]` |
| 展示 frame | `.sc-frame` | `.mid-face[data-mid-face=showcase]` |
| 知识库中栏 | `.k-mid` | `.mid-face[data-mid-face=kb]` |

**机制（`web/src/composables/useMidMorph.ts`，全站唯一入口）**

1. **面只负责矩形**：`.mid-face` 只过渡 `width / height`（`--dur-page` + `--ease-soft`）。
2. **内容只负责显隐**：`.mid-body` 过渡 `opacity`；`.mid-morphing` 期间先以 `--dur-fast` 隐去。
3. **时序**：`rememberMid(旧面)`（pre-flush，此时 DOM 还是旧布局）→ `nextTick` → `morphMid(新面)`：
   - 清内联约束 → `withSettledGeometry` 量「终值矩形」→ 写回 `from` px（`flex:0 0 auto` + `overflow:hidden`）
   - 强制重排 → rAF 交回 CSS 过渡到 `to` px → 摘掉 `mid-morphing`（内容延迟显现）
   - `transitionend(height)` 或 `dur + 80ms` 兜底 → 释放全部内联，恢复 `auto / 100%`
4. **为什么必须「钉终值」量测**：切模式/切视图时祖先也在补间 —— `.stage-wrap` / `.bv-content` 的 `width`、
   `.layer-kb` 的 `padding-top` 都是 `--dur-page`。`nextTick` 里同步 `offsetWidth` 量到的是**起步值**，
   中区就会「补一半就停、结束时啪地跳」。`withSettledGeometry` 的做法是：临时把祖先 `transition:none`
   让它们跳到终值 → 量完 → 立即钉回「屏幕当前值」并恢复过渡。这一切在同一任务内完成、从未绘制帧，观感不变。
5. **不得用 `<Transition>` 包住面**：`enter-active / leave-active` 若只声明 `opacity`，会把 `.mid-face` 的
   `width/height` 过渡整条覆盖 → 补间退化为瞬间跳变（见 §4.1 第 4 行）。导航式切换时旧面直接卸载，
   新面以旧矩形入场即可，视觉上就是「同一块面在变」。
6. **异步内容必须预热**：目标高度在量测时就得是终态。`api/about.ts` 做模块级缓存 + `BlogView.onMounted` 预热，
   保证「关于」重复挂载首帧即终态（否则先补到「加载中的小高度」，正文到达后再长一次）。
7. **（v1.6）不得用「加载态」当量测目标**：首页信息流有两层防线 —— ① `BlogMain.onMounted` 在 `blog.items` 非空时
   走 `blog.load({ silent:true })`（保留列表渲染、不进 loading 态），重挂载瞬间量到的就是终态高度；
   ② `items` 为空时的占位（`.bm-loading`）撑住一块信息流的高度（`min(46vh,420px)`，实测 3 卡片网格 ≈ 416px @1440×900），
   而不是 30px 内边距的小 spinner（实测未加载时中区只有 176px，数据到达后一帧长到 790px）。
8. **（v1.7 确立、v2.0 修订）面的交接：旧面瞬失，新面恒不透明**。v1.6 写的是「离开的面淡出而不是瞬消」，
   实测这正是残影来源：旧面与新面同时处于半透明时，两层内容都可读。现在：
   - 离开的面由模式规则 / `bv-swap-leave-to` 置 `opacity:0` 且 `transition:…,opacity 0s linear`（宽高过渡保留）；
   - **第59轮删除「新面 35% 起亮」**：进入的面不再改 `opacity`，`mid-morphing` 只在其内补几何。
     半透明面会让舞台底色透上来，用户看到的是「切换时背景变灰」；面恒不透明才能做到「背景颜色不变，只改变内容」。
   - `.mid-body` 内容层仍是「先隐后显」，且是**全站唯一**的显隐入口。
9. **（v1.7）选择器约束（v2.0 后只剩 scoped CSS 一条仍有效）**：
   - **特异性**：v1.7 时 `.desktop .mid-face.mid-morphing`（0,3,0）才压得住 `.desktop[data-mode=kb] .k-mid`（v2.0 已无 opacity 规则，此约束自然解除）。
   - **scoped CSS**：`BlogView.vue` 的规则要命中 `BlogShowcase.vue` 内部的 `.sc-frame`（它不是子组件根元素，
     拿不到父组件的 scope id）必须写 `:deep(.sc-frame)`；否则离场 frame 永远停在 `opacity:1`，
     透过半透明的中区卡显示 iframe → 展示页残影。（子组件的**根**元素会自动带上父 scope id，故 `.blog-main` / `.ab-card` 不需要 `:deep()`。）
10. **（v1.8）内容显隐只有唯一入口，禁止组件级交叉淡入**：中区里也不得再套 `<Transition>`（如 `BlogMain` 早先的
    `name="post"`）。交叉淡入必然是「一半旧内容在淡出、一半新内容在淡入」，用户读到的就是「内容不是整块区域在变」。
    同时 `useMidMorph` 对**新旧矩形相同**的情况也不再早退：改为只挂 `.mid-body-fade`（内容整块 `--dur-fast` 隐去、
    几何不动、`--dur-mid` 后整块显形），保证「打开文章 / 关闭文章 / 同尺寸换页」也是同一套整块显隐语义。
11. **（v2.0）背景恒定不变，只有内容在变**：用户第59轮反馈「切换页面时中区背景变灰」——根因正是第 8 条的 35% 面透明度。
    现在`.mid-face` 的 `transition` 里**只允许出现 `width / height`**（`opacity` 一律不得进入面规则，也不得进入
    `.mid-morphing` 的面规则）。谁想「让空白期不显白」，只能改内容层（`.mid-body` / 内容占位），不能压面。
    这样无论切换多少次，舞台底色、面底色都不参与插值，背景色稳定；观感只剩「内容消失 → 矩形变形 → 内容出现」。

### 3.3 浮层（弹窗 / 菜单 / 抽屉 / 提示）

| 位置 | 触发 | 属性 | 时长 | 曲线 | 文件 |
| --- | --- | --- | --- | --- | --- |
| `WidgetStage` 遮罩 | 打开组件弹窗 | opacity | `--dur-mid` | `ease` | WidgetStage.vue `.wst-*` |
| `WidgetStage` 卡片 | 同上 | transform(scale+translate) + opacity | `--dur-mid` / `--dur-fast` | `--ease-out` | WidgetStage.vue |
| `WidgetStage` 全屏 ↔ 窗口 | 点右上按钮 | FLIP：translate+scale+borderRadius（420ms） | 自定义 420ms（WAAPI，非 CSS 时长档） | `--ease-soft` 同族 | WidgetStage.vue `toggleFull` |
| `WidgetStage` 最小化胶囊 | 点最小化 | opacity + transform | `--dur-mid` / `--dur-fast` | `--ease-out` | 同上 |
| `MusicStage` 队列 / DIY 抽屉 | 点按钮 | transform + opacity | `--dur-mid` | `--ease-out` | MusicStage.vue `.mpl-q-*` |
| `AiPanel` 检索侧滑 | 展开/收起 | transform + opacity | `--dur-mid` | `--ease-out` / `ease` | AiPanel.vue |
| `KbMid` 解析器面板 | 打开/关闭 | opacity（面板 transform） | `--dur-mid` / leave `--dur-fast` | `ease` / `--ease-out` | KbMid.vue `.mdh-*` |
| `BlogPanel` 博客面板 | 展开/收起 | width / height | `--dur-mid` | `--ease-soft` | BlogPanel.vue |
| `ReaderSettingsDialog` | 打开阅读设置 | opacity + transform | `--dur-mid` | `--ease-out` | ReaderSettingsDialog.vue |
| `Modal`（确认/绑定/管理/评论弹窗） | 打开 | opacity + transform | `--dur-mid` | `--ease-out` | ConfirmDialog / AccountBindModal / MyComments / SettingsComments |
| 下拉菜单（账户 / 知识库右键 / 搜索） | 打开 | opacity + transform | `--dur-fast`~`--dur-mid` | `--ease-out` | AccountMenu / KbLeft / KbSearchResult / TopBar `.hd-card` |
| `tooltip` `.tip` | hover | opacity + translateY(4px) | `--dur-fast` | `ease` | styles/tooltip.ts + app.css |
| `toast` | 提示触发 | opacity + translateY(20px) | `--dur-mid` | `--ease-out` | app.css `.toast` |

> 浮层统一「遮罩淡入 + 卡片上浮缩放」，不区分组件；全部只动 transform/opacity，避免触发布局。

### 3.4 组件内微交互（`--dur-fast` 为主）

| 位置 | 触发 | 属性 | 降级 |
| --- | --- | --- | --- |
| `.widget-c` / `.ab-card` / `.kcol` hover | 指针进入 | translateY(-1px) + box-shadow + border-color | `data-fx=low` 取消 hover 位移 |
| `.nav-item` / `.vctrl` / `.icon-btn` / `.btn` | hover / active | background + color + scale(.92~.97) | 无（基础可用性反馈） |
| `.switch` / `.seg-btn` / `.seg-btn.active` | 开关/选择 | background + transform | 无 |
| `.set-range` 滑杆 thumb | 拖动 / hover | transform scale + box-shadow | 无 |
| `.split` 拖拽条 | hover / 拖动 | background + box-shadow | 无 |
| `.top-nav a` / `.tb-right` 内按钮 | hover / 模式切换 | background + color + opacity（随 `.nav-off` 一起淡出） | 无 |
| `.scope`（搜索范围徽标） | 模式切换 / 点击 | background + color | 无 |
| `.reading-bar` | 进入文章 | opacity（.show）+ top（`--dur-fast`） | 无 |
| `.music .eq i` | 播放中 | opacity / height（eqb） | `data-fx=low` 停用 |
| `.orb` / `.particle` | 背景效果常驻 | transform（drift / floaty） | `data-bg-effect=off` 全停 |

### 3.5 音乐舞台（rAF 驱动，非 CSS）

| 位置 | 触发 | 说明 | 降级 |
| --- | --- | --- | --- |
| `stagePose` 世界姿态 | 拖拽/惯性/滚轮/双击 | 单 rAF 写 `--prx/--pry`，地形与星河共享 | `data-fx=low` 降粒子与帧率 |
| 歌词透视视差 | 姿态变化 | `perspective + rotateX/Y + translate` | low 档只做淡入 |
| 全屏 FLIP | 全屏切换 | WAAPI 补间（见 3.3） | 无 |
| 药丸控制栏 hover | 指针进入 | opacity / transform | 无 |

## 4. 触发原则（规范）

- **内容切换（两个不同内容互换）** → 优先「交叉淡入 + 离场者绝对定位」；确需 out-in 时，容器必须有保底高度。
- **同一实例的状态变化（展开/收起、高亮、开关）** → 用类/状态 `transition`，不用 `mode="out-in"`。
- **页面/面板进出** → 统一 `--ease-out` + `--dur-mid`；页级编排用 `--dur-slow`。
- **整块位移/宽度渐变** → 用 `--ease-soft`（减速、无过冲），避免"弹一下"的廉价感。
- **背景/色调渐变**（主题、模式底色）→ 用 `opacity` + `ease`（background 用 `--dur-slow`）。
- **列表动画** → 优先 `opacity + transform`，且必须只动画 GPU 属性（`transform/opacity/filter`），避免重排/重绘抖动。

### 4.1 禁止硬切（v1.4 新增，硬约束）

用户第52轮反馈「当前都是硬切换」。硬切的成因与替代方案：

| 硬切成因 | 表现 | 替代做法 |
| --- | --- | --- |
| 用 `v-if` 直接增删元素 | 元素一帧内出现/消失 | 常驻 + 类切换（`opacity` / `max-width`），或 `<Transition>` 交叉淡入 |
| `border-top: none ↔ 1px solid` | 边框不可插值，整条瞬间跳出 | 恒为 `1px solid`，只让 `border-top-color` 插值 |
| `width: auto ↔ 0` / `display: none` | 不可插值 | 换成可插值的确定值（`max-width: 240px ↔ 0`） |
| 同一属性用两个 `transition` 覆盖 | 后者覆盖前者，出现半截动画 | transition 列表一次写全，禁止分散定义 |
| `<Transition>` 的 `*-active` 只声明 `opacity`，包住一个正在补间宽高的元素 | 面的 `width/height` 过渡被整条覆盖，补间退化成瞬间跳变 | 包裹层不拦面的几何；面自己带 `.mid-face` 过渡（§3.2.1 #5） |
| 靠 `visibility` 隐藏玻璃元素 | 重新可见的帧丢失 `backdrop-filter` | 只用 `opacity` + `pointer-events`（见 §5.2 #4） |

> 例外：`inert` / `aria-hidden` / `pointer-events` 属于状态切换，无需过渡；`<Transition>` 的 `v-if` 在**组件内部**仍可用（由 Transition 负责过渡）。

### 4.2 抖动根治约定（任务3a 结论，v1.5 修订）

> 根因：中间列采用 out-in 切换，旧内容卸载瞬间中间列高度短暂归零导致整列高度突变；且 Lenis 滚动未复位残留滚动位置。
> 必守：
> 1. 切换 content 的容器设 `--mid-minvh` 保底高度（如 `min-height:calc(100vh - var(--tb-h) - 12px)`），避免 out-in 间隙塌陷。
> 2. `watch(view, resetScroll)` 在切换即归零滚动，杜绝滚动残留造成的跳动。
> 3. **（v1.5 改写）不再有「两层 out-in」**：中区内容不再套 `<Transition>`，改由 `useMidMorph` 直接补间矩形；
>    唯一保留的一层是 `.bv-swap`（三栏 ↔ 展示），它**没有 `mode="out-in"`** —— 两个视图同时在场，
>    入场视图 `position:absolute` 覆盖并只声明 `opacity` 过渡（属性值不变也要声明时长：Vue 靠它判定过渡时长，
>    才能在 720ms 内保持绝对覆盖，不会被提前拉回文档流把中区挤到第二屏）。
> 4. **（v1.5 新增）矩形补间期间不要读写内联几何**：`.mid-face` 在补间中途若被别的代码写了 `width/height`
>    （如旧的侧栏拖拽逻辑写内联 px），会直接覆盖补间端点。列宽一律走根变量（见 §5.4）。

## 5. 模式切换几何不变式（v1.3 新增）

第50轮用户反馈「博客首页 ↔ 知识库切换时区域跳动」。根因不是单一动画缺失，而是**两层内容在切换窗口内的顶端基准不一致 + 宽度补间缺失**。

### 5.1 定义

| 量 | 博客模式 | 知识库模式 |
| --- | --- | --- |
| 顶栏 `top` | `--tb-top = 0` | `--tb-top = 16px` |
| 顶栏高 | `--tb-h = 58px` | `--tb-h = 58px` |
| 内容顶端 | `--tb-h + 16px * --mgap` = 74px | `16px + --tb-h + 16px * --mgap` = 90px |
| 舞台 `--st-top` | `0` | `0`（**两种模式恒 0**） |

### 5.2 不变式（改任何一项都必须同步）

1. **舞台永不整体位移**：`--st-top` 两模式恒 0；知识库的上留白由 `.layer-kb` 的 `padding-top` 承担。
2. **两层在同一时刻下移同样的 16px**：`.layer-kb` 的 `padding-top` 与 `.desktop[data-mode=kb] .bv-content` 的 `padding-top` 使用同一表达式，且都补间 `--dur-page --ease-soft`。
3. **所有随模式变化的几何量必须有过渡，且时长同档**：`top / width / padding-top / border-radius / border-top-color / box-shadow` 六项一律 `--dur-page`；
   缺一即出现「某项先到、某项后到」的相对错位。**描边宽度必须恒为 1px，只改颜色** —— `none ↔ 1px` 不可插值，
   而且会带来 1px 的高度差（内容顶端跳动）。
4. **玻璃元素不得有 `opacity<1` 的祖先**（v1.4 实测结论）：`backdrop-filter` 的采样范围以「最近的 backdrop root」为界，
   而带 `opacity<1` 的元素会被 Chromium 当作 backdrop root —— 此时模糊只能采到该祖先的内部，外界背景被排除，
   观感就是「先出现一个不透明的板，动画结束后才变玻璃」。
   因此知识库 `.layer-kb` **整层 opacity 恒 1**（只切 `pointer-events`），显隐交给三栏（玻璃所在元素）自己淡入。
   > 补充实测：**元素自身** `opacity<1` 时模糊仍然正常（采样范围不变），只有**祖先**透明才会断模糊。
5. **层显隐只用 `opacity`**（配 `pointer-events`/`inert`），不得用 `visibility:hidden` / `display:none`：隐藏层若不在合成树里，重新可见那一帧会丢失 `backdrop-filter`。
6. **（v1.5 修订）两栏错半拍，中区不延迟**：离开侧栏位立即滑出，进入侧栏位统一延迟 `--dur-page*.26` 滑入；
   **中区矩形的补间两端同时开始**（它承担「同一块面在变形」的主叙事，不能被延迟打断）；
   同一栏内的多个元素（如左栏的两个组件）不再分档延迟 —— 栏必须作为「一块区域」整体到位。
7. **（v1.6）「整栏移出」的距离按屏幕算**：出屏位移必须是 `±(100% + --split-w + --edge-x)`，
   其中 `--edge-x = calc((100vw - --sw) / 2)` 是舞台边界到视口的距离。少这一项时栏只会离开**舞台**，
   半透明淡出期间残边会露在图层裁剪边界上（blog→kb 实测 b-left 右边缘 93 vs `.layer-blog` 左边界 89 = 4px 细条；
   kb→blog 反向 k-left 右边缘 5，`.layer-kb` 没有横向裁剪，会直接在视口左侧露出来）。
8. **（v1.6）随模式变化的属性，过渡必须声明在基础规则上**：只写在状态规则（如 `.desktop[data-mode=kb] .layer-kb`）
   里，退出该状态的那一帧规则消失 → 属性瞬间回弹（实测 kb→blog 时 `padding-top` 90 → 0，
   知识库三栏整体上弹 90px）。基础规则给出「博客态」的数值 + 同一条过渡，状态规则只覆盖数值。
9. **（v1.7）裁剪盒恒等于视口（用户圈出的「蓝框」）**：任何图层内的裁剪容器都不得把可移动内容关在自己的几何范围内。
   - `.layer-blog` 是**滚动 + 裁剪**容器（`overflow-y:auto; overflow-x:hidden`），它必须两种模式都 `width:100vw`
     （`min-width:100vw; margin-left:calc(50% - 50vw)`）。kb 态若退回舞台宽（1262），裁剪盒就变成
     `[89,0,1262,878]` —— 实测整栏滑出与超长首页内容都在这里被切掉（用户截图的蓝框就是它）。
   - `.stage-wrap` 的 `bottom` 必须为 0：`bottom:22px` 会让舞台比视口矮 22px，滚动容器因此在距屏幕底边 22px
     处就裁切，观感是「内容还没到显示边缘就消失」。底部留白改由 `.layer-blog{padding-bottom}` 承担。
   - 判定口径：`document.querySelector('.layer-blog').getBoundingClientRect()` 必须恒为 `[0,0,视口宽,视口高]`。

### 5.3 三栏居中不变式

- `.layer-blog` 是 `100vw` 的纵向滚动容器，**必须** `scrollbar-gutter:stable both-edges`。
- 原因：滚动条只在右侧占 8px 时，内容可用宽为 `100vw - 8px`，居中基准比视口中心左偏 4px；而顶栏用 `left:50%` 对齐视口中心 → 表现为「三栏偏左」。
- 两侧对称预留后内容中心恒等于 `50vw`，滚动条出现/消失也不再位移。
- 禁止用左右 padding 兜底：padding 仍落在「扣掉滚动条」的宽度内，对称性仍被破坏。

### 5.4 列宽来源唯一（v1.5 新增）

- 博客左右栏（`.b-left/.b-right`）与知识库左右栏（`.k-left/.k-right`）的宽度**只取根变量**
  `--b-l / --b-r / --bl / --br`；`theme/appearance.ts` 由 `ui.cols.*` 下发，`App.vue` 的 watch 已包含 `ui.cols.*`。
- **博客/知识库四栏禁止在组件里写内联 `width`**：宽度只由根变量承担（`theme/appearance.ts` 下发）；
  内联优先级会盖掉窄屏 `@media` 的 `--bl:0`（第53轮实测：删掉内联后中栏一度被挤到 34px ——
  因为 `app.css` 当时也没定义宽度，两侧栏不吃宽度）。
- **唯一例外**：展示页左列表 `.sc-side` 目前没有对应根变量（`--sc-l` 未下发），仍用内联
  `width: ui.cols.sc_l`；它的窄屏策略是 `@media{display:none}` 而非把宽度归零，故不会踩「内联盖 `@media`」的坑。
  若后续把 `--sc-l` 下放到根变量，直接删内联即可（口径与其余四栏一致）。
- 展示页左列表宽度用独立变量 `ui.cols.sc_l`（180~420，`Split` 通过 `ui.setCol('sc_l')` 持久化），
  不与博客左栏联动；拖拽期间不加过渡（否则跟手滞后）。
- 栏间缝隙仍只由 `--split-w` 提供（§6.1 #2），展示页 `.bv-sc` 因此**不能设 `gap`**，否则缝隙翻倍。

## 6. 间距 token 表（任务2 结论 + 需求3 主区间距）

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
| `--tb-h` | 58px | 顶栏高度基线（两模式一致） |
| `--tb-gap` | 14px | 顶栏下方间距（博客表达为内容区 padding-top） |

### 6.1 主区间距 `--mgap`（需求3，可调 0.4~1.9）

单一滑杆「系统设置 → 主区间距」（设置内标签为「区域间距」），**统一作用于主要大区域之间的间隔**，不影响卡片内部 padding：

| 派生量 | 定义 | 作用区域 |
| --- | --- | --- |
| `--mgap` | 0.4 ~ 1.9（默认 1），由 `ui.mainGap` 下发 | 全局倍率 |
| `--split-w` | `calc(11px * var(--mgap))` | **三栏之间唯一缝隙来源**（Split 拖拽条两侧），博客与知识库共用 |
| 知识库内容顶端 | `calc(16px + var(--tb-h) + 16px * var(--mgap))` | `.layer-kb` padding-top |
| `.bv-content` padding-top | `calc(var(--tb-h) + 16px * var(--mgap))`（KB 模式下额外 +16px） | 博客顶栏 ↔ 内容区 |

> **统一原则**：
> 1. 同类区域间隔必须引用同一 token；主区域间隔一律乘 `--mgap`。
> 2. 栏间缝隙的**唯一来源**是 `--split-w`——侧栏（`.blog-side`/`.kcol`）不允许再留水平 padding。
> 3. 卡片内部 padding 不受 `--mgap` 影响，保证「只调区域、不挤内容」。

## 7. 降级矩阵（v1.3 新增）

| 条件 | 行为 | 落点 |
| --- | --- | --- |
| `prefers-reduced-motion: reduce` | 自动质量档 → `low`；粒子/星河/地形降档 | `composables/fx/quality.ts` |
| 用户手动档 `low` | `html[data-fx=low]`：关闭 hover 位移、次级高光、部分装饰动画（**只关「悬停反馈」的 `transform`，不得把卡片 `transition` 整体设为 `none`**——否则 `TransitionGroup` 的换套动画会被覆盖成硬切，见 §3.2 表） | app.css / 各组件 |
| 背景效果关闭 | `html[data-bg-effect=off]`：`.orb`/`.grid-overlay` 停止 | app.css |
| 掉帧持续 | 运行时只降不升（`reportFrame`） | quality.ts |
| 玻璃关闭 | `--glass-filter:none`，`data-glass3/4=off`；面仍按 `--surface-*` 通透 | appearance.ts + app.css |

## 8. 动效审查自查（新增/改动动效时）

- [ ] 曲线是否为 `--ease-out` / `--ease-soft` / `ease` 三者之一？
- [ ] 时长是否落入 `--dur-fast` / `--dur-mid` / `--dur-page` / `--dur-slow` 四档之一？
- [ ] 是否存在硬切（`v-if` 直切、`none ↔ 1px` 描边、`width:auto ↔ 0`、`display:none`）？见 §4.1
- [ ] 内容切换是「交叉淡入 + 离场绝对定位」还是 out-in（后者是否有保底高度）？
- [ ] **（v1.5）跨页面/跨模式的「中区」是否走了 `useMidMorph` 的统一矩形补间**（而不是各页各自做淡入淡出）？见 §3.2.1
- [ ] **（v1.5）补间的目标矩形是否在「祖先已就位」的状态下量测**（`withSettledGeometry`），而不是补间途中同步 `offsetWidth`？
- [ ] **（v1.5）是否有 `*-active` 类或其它规则只写 `opacity`、把 `.mid-face` 的 `width/height` 过渡整条覆盖**？见 §4.1
- [ ] **（v1.6）「整栏移出屏幕」是否带了 `--edge-x`**（只写 `-100%` 会停在图层裁剪边界上，留 4~5px 细条）？见 §5.2 #7
- [ ] **（v1.6）随模式/状态变化的属性，过渡是否声明在基础规则上**（而不是只写在状态规则里，否则退出时瞬跳）？见 §5.2 #8
- [ ] **（v1.6）中区内容是否在补间中途就淡回**（`mid-morphing` 只压 `--dur-fast`），不是等 `transitionend` 才显形？
- [ ] **（v1.6）量测目标矩形时，内容是否已是终态**（首页 `silent` 刷新 / 加载占位撑住信息流高度）？见 §3.2.1 #7
- [ ] **（v1.7）离开的「面」是否是 `opacity 0s` 瞬失**（任何淡出都会与新面双曝光＝残影）？见 §3.2.1 #8
- [ ] **（v1.7→v2.0 已撤销）进入的「面」是否被压到 35%**？**否——禁止**：面必须恒不透明，空白期交给内容层。见 §3.2.1 #11
- [ ] **（v1.7）裁剪盒是否恒等于视口**（`.layer-blog` 两模式都 `100vw`、`.stage-wrap{bottom:0}`）？见 §5.2 #9
- [ ] **（v1.7）scoped 样式命中子组件的非根元素时，是否用了 `:deep()`**？见 §3.2.1 #9
- [ ] **（v1.8）中区内部是否还套了 `<Transition>` 做交叉淡入**（应删除，内容显隐只走 `.mid-body`）？见 §3.2.1 #10
- [ ] **（v1.8）hero 期间三栏是否压在银河之上**（`.stage-wrap` z65，且指针交还封面）？见 §3.1 v1.8 注
- [ ] **（v2.0）Hero 三栏进入是否还有 `opacity`**（应为零：左右栏屏幕外纯位移、中区 `100vh` 抬入）？见 §3.1 v2.0 注
- [ ] **（v2.0）`.mid-face` 的 transition 是否只含 `width/height`**（出现 `opacity` 就会在切换时让背景变灰）？见 §3.2.1 #11
- [ ] **（v2.0）`TransitionGroup` 的 transition 是否写在 `.wgroup>:is(.wset-*)`（0,2,0）**，且低画质档没有把子卡片 `transition` 设为 `none`？见 §3.2 表「侧栏组件换套」
- [ ] 是否只动画 GPU 属性（transform/opacity/filter）？
- [ ] 玻璃元素（`backdrop-filter`）是否有 `opacity<1` 的**祖先**？有则模糊会断 —— 见 §5.2 #4
- [ ] 跨模式一起动的几何量是否同用 `--dur-page`（顶栏 / 舞台 / 内容顶距 / 三栏）？
- [ ] 是否引用了间距 token（`--sp-*` / `--mgap`）而非裸像素？
- [ ] 主区域间隔是否乘了 `--mgap`？栏间缝隙是否只由 `--split-w` 提供？
- [ ] 是否满足 §5 的模式切换几何不变式（六项几何都有过渡 + 两层顶端同源）？
- [ ] 新增浮层是否已进入 `data-glass3/4` 白名单（见 app.css）？
- [ ] 动效是否**完全**不读图层 alpha（文字不得随通透度变化，见 appearance.ts 铁律）？
- [ ] 文字是否**没有**依赖 `text-shadow` 之类的「包边」来保证可读性？（第52轮已撤销包边，可读性由图层 alpha 不进文字 + 玻璃只压背景保证）
