# 前端 5 项 UI/动效优化实施计划

## Context（为什么做）

用户提出 5 项优化需求，目标：统一布局间距规范、精简拖拽条视觉、根治页切换抖动、重构音乐组件布局、让初始页透出图层1壁纸。为多文件、跨层的 UI 重构任务。

已通过 AskUserQuestion 确认的关键决策：
- **任务5**：采用「Hero 透出全局壁纸」，复用现有设置面板「壁纸不透明度」(`ui.bgImageOpacity`)，不新增独立控件。
- **任务4**：「音乐列表按钮」复用现有 `openWidgetPopup('music')` 弹窗入口。
- **任务3**：产出一份独立动效设计文档（`docs/design/` 下），并同步 `project-memory`。
- **任务3 抖动**：根治 + 启动本地环境实测验证。

---

## 任务 1 — 三栏调节条改为 200px 短竖条

**现状**：`web/src/styles/app.css` L259-261 `.split` 为 `align-self:stretch`（全高），`::after` 竖条 `top:10px;bottom:10px` 贯穿全高。博客(4处 Split 中的中间两处)与知识库同用此 class。

**方案**：保留 `.split` 本体（11px 全高热区）确保拖拽功能不变，仅把可见竖条改为约 **200px**、垂直居中：
```css
.split::after{content:'';position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);
  width:3px;height:200px;border-radius:99px;background:transparent}
.split:hover::after,.split.drag::after{background:rgba(94,92,230,.35);width:5px}
```
- 改动单一文件：`app.css`（`.split::after`）。
- 博客与知识库统一生效，无需改 .vue。

**验证**：拖拽中间条仍可前后缩放左右栏；静止时只见 200px 居中短竖条。

---

## 任务 2 — 全局间距统一

**现状间距（各文件，均已读取）**：
| 位置 | 当前位置 | 文件 |
| --- | --- | --- |
| 博客三栏间 | `.split` 11px，`.bv-cols{gap:0}` | app.css L259 / BlogView.vue L126 |
| 三栏与顶栏垂直间隔 | `.bv-content{padding-top:calc(var(--tb-h) + 6px)}` | BlogView.vue L123 |
| 博客顶栏侧留白 | `--side-pad:16px` | app.css L218 |
| widget 组件间 / 内部 | `--sp-3` / `--sp-4`（`.wstack`/`.widget-c`） | app.css L242-243 |
| 知识库舞台留白 | `--side-pad:var(--pad)`(默认100)、`--gap:12px` | app.css L24-28,219 |
| 知识库顶栏/舞台顶部 | `--tb-top:16px`、`--st-top:90px` | app.css L219,229 |
| 知识库栏内 padding | `kbar-scroll{padding:8px 10px 12px}`、kcol 边框 | app.css L273 |
| 知识库栏间 | `.split` 11px，`--gap*2` 计入舞台 | app.css L219 |

**方案**：统一为现有间距 token（`--sp-1~5`），拆两档做：
1. **博客**：确认三栏水平间隔 = split 竖条间距；三栏与顶栏垂直间隔统一为 `--sp-3`(12px)；widget 内/间沿用 `--sp-4`/`--sp-3`。将 `.bv-content` 的 padding-top 从硬编码 `6px` 改为 token 兜底。
2. **知识库**：整页区域间隔统一为一个值——将 `kbar-scroll` 各处 padding 与 `kcol` 内边距收敛到同一 token，栏间分隔统一为 split，消除散落的 `8/10/12px`。

> 说明：博客 16px 与知识库 100px（可调 `--pad`）属于设计差异**不强行合并**；统一目标是「同类区域间隔一致、数值可被 token 管理」。

**改动文件**：`app.css`（间距 token 收敛）、`BlogView.vue`（padding-top 改 token）、`KbView.vue`/知识库栏内 padding 所在组件。

---

## 任务 3 — 抖动根治 + 动效设计文档

### 3a. 根治首页→关于页抖动
**根因**：`web/src/blog/BlogView.vue` 中
- 中间区用 `<Transition name="mid" mode="out-in">`，`BlogMain`(信息流，可超长) ↔ `BlogAbout`(卡片，较短) 切换，out-in 间隙中间栏高度短暂归 0 → 整列高度突变；
- Lenis 滚动未被复位：切 view 时滚动位置保留，内容高度骤变 → 视觉"莫名抖动"。

**方案**：
1. 中间栏切换时设 `min-height` 锁定：给 `.b-mid` 内包裹该 Transition 的容器在切换时维持一个合理最小高度，避免塌陷/跳动（`min-height` 取首页信息流常见高度或 `calc(100vh - var(--tb-h) - 常数)`）。
2. `view` 变化时 `resetScroll()`：在 `watch(view)` 中于切到 about/showcase 前把 Lenis 滚动归零，确保从顶部进入、无残留滚动跳动。
3. **实测验证**：启动本地 `vite`（dev），在浏览器切 首页↔关于 若干次确认无抖动后再结束。

> 说明：`transition .bv`(整视图) 与 `.mid`(中间区) 两层叠加、`cubic-bezier(.16,1,.3,1)` 平移+缩放，是次要因素；主因是高度塌陷+滚动残留。

### 3b. 动效设计文档（交付物）
新建 `docs/design/4-frontend/motion-design.md`（若目录不存在则新建），内容：
- **动效素材清单**：列出现有所有页面级过渡（`.bv`/`.mid`/`.bv-content` 组装/`.layer-kb`/Hero 入场出场）的触发条件、时长、曲线。
- **间距 token 表**：`--sp-1~5`、`--pad`、`--gap`、`--tb-h/--tb-gap/--st-top` 的语义与适用场景。
- **动效规范**：统一过渡曲线常量（`cubic-bezier(.16,1,.3,1)` 主用 / `.22,1,.36,1` 位置 / `.22,1.38,.36,1` 回弹）、时长分级（快≤0.3s / 标准0.5s / 慢0.9s+）、触发原则（内容切换用 out-in、同实例动画用状态类切换）。
- **间距统一原则**：同类区域间隔使用同一 token。
- 同步更新 `project-memory/INDEX.md` 新增该设计文档索引，并在 `03-决策记录.md` 追加 1 条决策记录。

---

## 任务 4 — 音乐组件左右两栏重构

**现状**：`web/src/components/widgets/GalaxyPlayer.vue` 已为左右结构，但「上/下一曲、循环、音量」控件堆在**左列圆盘正下方** `.gp-disc .gp-ctrl`（L64-74）；右列 `.gp-side` 只有曲目名+歌词/5×5+柱状。用户要求：
- 左列 = 圆盘 + 播放/暂停；
- 右列 = 5×5律动/歌词 + 依次排列（循环切换图标、音乐列表按钮、音量）；
- 不 1:1，按内容重要性分配空间（右侧为主）。

**方案**（重构 `GalaxyPlayer.vue`）：
1. **左列 `.gp-disc`**：仅保留 `GalaxyDisc` + 播放/暂停按钮，移除上/下一曲、循环、音量。
2. **右列 `.gp-side`**：在歌词/网格 + 柱状之下新增一行 `.gp-actions`：
   - 循环切换**图标**按钮（点击 `ps.toggleMode()`），由原文字 `.gp-mode` 改为图标（当前模式用 active 高亮指示）；
   - **音乐列表**按钮 → `openWidgetPopup('music')`（复用现有 `MusicWidget` 标题栏的 `wt-exp` 所触发的 `ui.openWidgetPopup('music')`，`player.ts` store 单例保证弹窗可续控）；
   - **音量** range（`v-model="vol"`）。
   - 上/下一曲并入该行（用户左侧仅要求"播放/暂停"，切歌与循环同属抽控）。
3. **比例**：`.gp` 用 flex，左列圆盘 `--gs:116px→` 收缩（compact 更小），右列 `flex:1` 占比更大，避免 1:1。
4. **hero 模式**（BlogHero 精简）：维持现状（无圆盘、仅右面板），script 中保持 `!hero` 分支控制，避免影响初始页播放器。

**改动文件**：`GalaxyPlayer.vue`（模板+样式）、`MusicWidget.vue`（若保留/移除标题栏 wt-exp 保持一致）。

**验证**：侧栏音乐组件在纯音乐显示 5×5、有歌词显示歌词，右键控件（循环/列表/音量）均在右侧且可用；弹窗列表可打开续控。

---

## 任务 5 — 初始页 Hero 透出图层1壁纸

**现状**：壁纸在 `web/src/views/Desktop.vue` L80 的全局 `.bg-wall`(z-index:0)（app.css L187），`BlogHero` 是全屏封面盖在其上，`.blog-hero.bh-dark/.bh-light`（不透明渐变，BlogHero.vue L377-390）与 `.bh-fade`(`--app-bg`) 完全不透明 → 初始页看不到壁纸。

**方案**【用户已确认：Hero 透出全局壁纸，复用现有 `ui.bgImageOpacity`】：
1. `BlogHero.vue` 中将 `.blog-hero`（`.bh-dark/.bh-light`）背景改为**半透明/透明**，透出 `Desktop .bg-wall` 壁纸；`.bh-fade`（纯色底）改为透明，保留边缘渐隐用半透明。
2. 为维持初始页文字可读性（壁纸为图片时），在 Hero 顶部或文字区叠一层极轻的品牌色半透明罩（仅作可读性衬垫，不遮挡壁纸观感）。
3. 设置面板「图层1 · 背景壁纸」的**壁纸不透明度**（`SettingsPanel.vue` L520-523，绑 `ui.bgImageOpacity`）即为此图层控制入口，无需新增控件，仅把 hint（L528）措辞更新为"初始页 Hero 亦透出壁纸"。

**改动文件**：`BlogHero.vue`（hero 背景透明度）、`SettingsPanel.vue`（hint 文案）、`app.css`（如需统一 hero 背景 token）。

**验证**：上传壁纸后进入初始页 Hero，应看到壁纸透出；调"壁纸不透明度"实时影响初始页壁纸浓淡；文字仍可读。

---

## 涉及文件汇总
- `web/src/styles/app.css`（任务1/2/5 共享：split、间距 token、bg 背景）
- `web/src/blog/BlogView.vue`（任务2/3：padding-top token、视图切换 min-height、resetScroll）
- `web/src/blog/BlogHero.vue`（任务5：hero 背景透明化）
- `web/src/components/widgets/GalaxyPlayer.vue`（任务4：左右栏重构）
- `web/src/components/widgets/MusicWidget.vue`（任务4：入口一致）
- `web/src/components/Ui/SettingsPanel.vue`（任务5：hint 文案）
- 新增 `docs/design/4-frontend/motion-design.md` + `project-memory/INDEX.md`、`03-决策记录.md`（任务3b）

## 验证方式
1. **静态**：启动 `vite` dev，逐项检查 5 项效果；任务3 抖动需在本地浏览器反复切换 首页↔关于 确认。
2. **类型**：`web/` 目录 `npx vue-tsc --noEmit`（此前受沙箱 npm 缓存日志写入限制，若仍受阻则说明并改用 IDE 诊断）。

## 风险与注意
- 任务5 透明化后的文字可读性、任务4 左列收缩后圆盘观感，属视觉细节，需实测微调。
- 动效文档为独立交付物，属结构性文档，需同步项目记忆。