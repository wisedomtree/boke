# 外观补正方案 v1.0（第51轮：玻璃去折射 / 暗色彩块 / ~~文字包边~~ / 主题方案）

> 日期：2026-11-01　性质：**已实施并验证**（对应 ADR-45；文字包边于第52轮撤销，见 ADR-46）
> 范围：`web/src/styles/glass.ts`、`web/src/composables/useL2Glass.ts`、`web/src/theme/appearance.ts`、
> `web/src/blog/PostCard.vue`、`web/src/styles/app.css`、`web/src/stores/ui.ts`、`web/src/components/Ui/SettingsPanel.vue`
> 页面结构文档见同目录 [page-structure-and-effects_v1.0.md](./page-structure-and-effects_v1.0.md)

---

## 0. 需求与结论

用户上传两张截图后逐字提 5 点，其中 3 点在本轮落地（第 4 点为结构文档，第 5 点为主题方案）：

| # | 用户原话 | 结论 | 落地位置 |
| :-- | :--- | :--- | :--- |
| 1 | 优化玻璃效果，不需要折射和偏色（当前出现彩色条纹） | 整条 SVG 折射管线删除，玻璃 = 模糊 + 轻微提亮 | `styles/glass.ts`、`useL2Glass.ts`、设置页文案 |
| 2 | 暗色主题下的配色颜色不好看 | 只治「高饱和彩块」：卡片头分类色 + 彩色徽标（用户选定 a 方案） | `PostCard.vue`、`app.css` 的 `.pill-*` 暗色分支 |
| 3 | 给所有文字都加入包边，使不同环境下都可读 | **第52轮已撤销**：全站包边会削弱字形干净度、且与玻璃叠加发糊；可读性改由「图层 alpha 不进文字 + 玻璃只压背景」保证（见 ADR-46） | 第51轮：`appearance.ts` → `--text-halo` / `app.css` body；第52轮：全部删除 |
| 4 | 理清页面结构和所施加的效果，给出文档 | 见 `page-structure-and-effects_v1.0.md` | 同目录文档 |
| 5 | 设置中需要有一个保存主题，一键切换不同配置 | 「主题方案」快照，只存外观层，不动阅读布局（用户选定 A 方案） | `stores/ui.ts` + `SettingsPanel.vue` |

---

## 1. 玻璃：删除折射（需求 1）

### 1.1 根因

旧管线（`styles/glass.ts`）不是普通 `backdrop-filter`，而是一条自制色散管线：

```
feImage(canvas 位图) → 三份 feDisplacementMap(scale 180/170/160) → feOffset(dx = -90 ± spread)
→ feColorMatrix(取单通道 R/G/B) → feMerge(screen) → feGaussianBlur
```

三个通道用了**不同的位移尺度**，物理上等价于「棱镜」：任何高频边缘（文字、卡片描边、图标）都会被拆成红/蓝边，
也就是截图里的**彩色条纹**。`useL2Glass` 当时固定传 `scale:12, chroma:30, saturate:1.2`，所以调哪个设置项都只是
「色差大小」，**不存在无色差的中间态**——这条路线本身就不可能既保留折射又没有偏色。

### 1.2 新管线

```ts
// styles/glass.ts
export interface GlassParams { blur: number; saturate: number; sheen: number }
applyGlass(el, p) → el.style.backdropFilter = `blur(${p.blur}px) saturate(${p.saturate}) brightness(1.07)`
```

- 参数唯一来源：`ui.fx.l2GlassBlur`（设置页「模糊强度」）与 `ui.fx.l2GlassSheen`（内高光，走根变量 `--glass-glow`）；
  `saturate` 固定 1.25（让底层壁纸通透而不发灰，不产生色边）。
- 同时删除：`supportsGlassRefract`、`buildMap`、`ensureScene`、`createFilter`、`syncNode`、`dropNode`、`AREA_LIMIT`、
  `--l2-sat`，以及 `useL2Glass` 里的 `ResizeObserver`（不再需要逐元素重采样）。
- 收益：隐藏 `<svg>` 场景、每元素 `<filter>`、逐帧采样全部消失；`data-l2-glass="blur"` 只作调试标记。
- 降级：不再区分「大面/低档」，所有档位都是同一条 `backdrop-filter`——纯模糊本身没有高成本语义，
  质量档只影响 three.js 特效（`data-fx`），与玻璃无关。

> 维护铁律：**玻璃只允许 `blur + saturate + brightness`。** 任何「位移/通道分离/色差」写法都会重新引入彩边。

### 1.3 文案同步

设置页三处「折射玻璃」改为「区域面模糊」；玻璃参数 hint 明确写「第51轮起只做模糊 + 轻微提亮，折射管线已移除」。
`app.css` 里图层3/图层4 白名单的注释也去掉「SVG 折射」字样（`data-glass4` 仍保留，作为纯模糊的开关标记）。

---

## 2. 暗色配色：只治高饱和彩块（需求 2）

用户明确「只治高饱和彩块，不动暗色纸面 / 底色 / 光斑」，因此改动面严格限制在两类元素：

### 2.1 卡片头分类渐变（`blog/PostCard.vue`）

| 主题 | 旧值 | 新值 |
| :--- | :--- | :--- |
| 深色 | `color-mix(base 56%, #…)` / 34% | **先降饱和** `dim = color-mix(base 45%, #7A8094)`，再 `dim 12%` / `6%` 混 `#12131A` / `#0B0C11` |
| 浅色 | 14% / 7%（第50轮已降） | 不变 |

- 为什么先混中性灰：`#0A84FF`（分类「技术」）与 `#FF9F0A`（「生活」）是高饱和原色，**即使占比很低**，
  在近黑底上也会显出「脏蓝 / 土黄」；先把原色与灰混合到 45% 去掉色度，再以 12% 洗染，才得到「可辨色相、不成块」的结果。
- 有封面的卡片走 `backgroundImage`，不受影响（真实图本身就是内容）。

### 2.2 彩色徽标（`styles/app.css`，`.pill-*` 暗色分支）

浅色分支保持原样；暗色统一「alpha 减半 + 文字提亮」：

```css
:root[data-theme=dark] .pill-blue {background:rgba(130,128,255,.16); color:#B9B7FF}   /* project 紫 */
:root[data-theme=dark] .pill-green{background:rgba(48,209,88,.15);  color:#7BE39B}
:root[data-theme=dark] .pill-warm {background:rgba(255,159,10,.15); color:#FFC46B}
:root[data-theme=dark] .pill-pink {background:rgba(255,55,95,.16);  color:#FF8DA3}
:root[data-theme=dark] .pill-mint {background:rgba(48,209,88,.15);  color:#7BE39B}
:root[data-theme=dark] .pill-teal {background:rgba(100,210,255,.16);color:#8FDDFF}
:root[data-theme=dark] .pill-gray {background:rgba(255,255,255,.08);color:var(--ink-2)}
```

- 深色底上的「品牌色文字 + 低 alpha 品牌底」对比度不足，故改成**同色相的浅色文字**（明度抬到 70~80%）+ 更低的底色 alpha。

### 2.3 明确不动的部分

暗色 `--paper` / `--app-bg` / `--line` / 背景光斑（`.orb` / `.bg-base`）/ 卡片正文底色都不在本轮范围内。
理由：用户已确认「暗色整体观感问题先只解决最刺眼的彩块」，避免牵动第50轮刚定稿的预设令牌。

---

## 3. 全站文字包边（需求 3，用户选定 A）—— **第52轮已撤销**

> 本节为第51轮的历史记录，保留以说明「为什么当初这么做」；**当前代码里已不存在**该机制。
> 撤销原因：包边在玻璃面上会与模糊叠加成「糊边」，且弱化字形干净度；用户第52轮明确要求去除。
> 替代方案：可读性由「图层 alpha 绝不进文字 + 玻璃管线只压背景」保证（ADR-39 / ADR-45 / ADR-46）。

### 3.1 设计（历史）

- 变量：`--text-halo`，由 `theme/appearance.ts` 第 6 节输出（第52轮起该节已删除，并有 spec 断言「不再下发」）。
- 浅色：`0 0 1px rgba(255,255,255,.92), 0 0 2px rgba(255,255,255,.55), 0 1px 2px rgba(16,20,36,.12)`
- 深色：`0 0 1px rgba(0,0,0,.95), 0 0 2px rgba(0,0,0,.60), 0 1px 2px rgba(0,0,0,.38)`
- 关闭：`none`

为什么用同色系（浅色白 / 深色黑）而不是固定描边：光晕的作用是「把文字从背景里分离」，
同色系光晕只会压住背景杂色，不会改变字的观感饱和度；最后一层 1px 投影只补一点前后层次。

### 3.2 生效方式（历史）

```css
/* app.css —— 第52轮已删除这两行 */
body{ text-shadow: var(--text-halo, none) }
```

`text-shadow` 可继承：只要写在 `body` 上一次，全站（顶栏、三栏、卡片、菜单、弹窗、编辑器预览、知识库）
所有未显式覆盖的文字都会带上这层光晕。`iframe`（展示页）天然不受影响。

### 3.3 开关与持久化（历史，已全部移除）

- `ui.textHalo: boolean`，默认 `true`；设置页「显示 → 文字包边 → 全站文字光晕」（第52轮整块删除）。
- 写入三层偏好（作者桶 / 已登录会话 / 访客 `sessionStorage`）—— 第52轮已从三处写入与恢复中移除。
- 主题方案快照会连 `textHalo` 一起存（见 §4）—— 第52轮已从 `ThemeSnapshot` / `normalizeSnapshot` / `applyTheme` 移除。

---

## 4. 主题方案（需求 5，用户选定 A）

### 4.1 数据结构（`stores/ui.ts`）

```ts
interface GlassSnapshot { l2: boolean; l3: boolean; l4: boolean; blur: number; sheen: number }
interface ThemeSnapshot {
  theme; stylePreset; accent; accentCustom; textColors; radius; density; fs;
  pad; mainGap; bgStrength; bgEffect; bgImage; bgImageOpacity; bgBlur;
  l2Opacity; l2Tint; l3Opacity; l4Opacity; glass
}
interface SavedTheme { id: string; name: string; at: number; snapshot: ThemeSnapshot }
```

> 第52轮：`textHalo` 已从 `ThemeSnapshot`、`normalizeSnapshot()`、`captureTheme`/`applyTheme`/`restore` 全链路移除。
> 旧快照里残留的 `textHalo` 字段会被 `normalizeSnapshot()` 忽略，不需要迁移。

- **边界（用户选定 A）**：只存「外观层」。列宽（`cols.*`）、博客容量（`blogCap`）、布局（`layout`）、
  行号（`docLineNos/docLineStep`）、侧栏组件、初始页开关都不进快照——切主题不得打乱阅读位置。
- 上限 `THEME_LIMIT = 12`，名称最长 24 字。
- `normalizeSnapshot()` 对每个字段做类型 + 数值钳制（`clampN`，保留 2 位），`normalizeSavedThemes()` 丢弃无 id/无名称的坏条目，
  restore 时对损坏的 localStorage 保持容错（已用单测钉住）。

### 4.2 行为

| 动作 | 语义 |
| :--- | :--- |
| `saveTheme(name, overwrite=false)` | 同名且未 overwrite → `{ok:false, reason:'exists'}`；超过 12 套 → `reason:'limit'`；新项 `unshift` |
| `applyTheme(id)` | 逐字段写回 store（含 `fx` 四项玻璃参数），**一次** `persist()`；列宽等布局字段不动 |
| `deleteTheme(id)` | 直接删除并持久化 |
| `themeMatches(t)` | 两侧 `normalizeSnapshot` 后 JSON 比较，用于列表「当前」高亮，无需额外状态 |

- 设置页交互：输入名称 → 保存（同名弹 `ConfirmDialog` 二次确认覆盖）；列表行点名称即应用，
  右侧「应用」按钮与删除图标；当前项有 `active` 边框 + 「当前」小标签。

### 4.3 存储

- 访客：`sessionStorage['boke-ui-session']`（退出即弃）。
- 已登录读者：`localStorage['boke-ui.<username>']` 的会话层字段。
- 作者：`boke-ui` 作者桶。`savedThemes` 参与各层合并/覆盖（`textHalo` 第52轮已移除）。

---

## 5. 验证

### 5.1 第51轮（外观补正）

| 项 | 结果 |
| :--- | :--- |
| `npx vue-tsc --noEmit` | exit 0 |
| `npx vitest run` | 5 files / **49 passed**（新增 `ui.spec.ts` 3 条主题方案 + `appearance.spec.ts` 1 条包边） |
| `npm run build` | ✓（仅既有 chunk 体积/动态导入警告） |

CDP 实测（Edge headless + `Emulation.setDeviceMetricsOverride` 1512×900，注入 pinia 进入博客）：

- 玻璃：`svg=false`、`anyUrlFilter=false`、样本 `backdropFilter = "blur(11px) saturate(1.25) brightness(1.07)"`、`[data-l2-glass]` 10 个；
  开关前后截图均**无彩色条纹**。
- 包边：浅色 `--text-halo` 为白晕三段、`body.textShadow` 同步继承；切暗色后变为黑晕三段。（第52轮已撤销）
- 暗色卡片头：`background: linear-gradient(135deg, color-mix(in srgb, color-mix(in srgb, rgb(10,132,255) 45%, rgb(122,128,148) 55%) 12%, rgb(18,19,26) 88%), … 6%, rgb(11,12,17) 94%)`；
  徽标 `rgba(130,128,255,.16)` / `rgb(185,183,255)`；截图里「亮蓝 / 土黄」大色块消失。
- 主题方案：`saveTheme('夜读·墨黑')` → `setAccent('rose')` → `applyTheme` 后 `accent` 回到 `violet`，
  `matched=true`、列表 1 项。
- 设置面板：主题列表 1 行、输入框存在、当前项 1 个、开关文案「全站文字光晕」。（第52轮该开关已删除）

### 5.2 第52轮（去包边 + 模式切换重做）

| 项 | 结果 |
| :--- | :--- |
| `npx vitest run` | 5 files / **49 passed**（`appearance.spec.ts` 包边用例改为断言「不再下发 `--text-halo`」；`ui.spec.ts` 主题方案用例改用 `setL2Opacity`） |
| `npx vue-tsc --noEmit` | exit 0 |
| `npm run build` | ✓（仅既有 chunk 体积警告） |

CDP 实测（同一 1512×900 视口 + 作者登录 + L2 玻璃开，抓模式切换三个时刻）：

| 时刻 | `tbTop` | `tbWidth` | `tbBorderTopColor` | `tbRadius` | `navMaxWidth` | `kbPadTop` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 切换前（博客） | 0px | 1480px | `rgba(0,0,0,0)` | `0 0 12px 12px` | 240px | 0px |
| 切换帧 | 1.647px | 1464.97px | `rgba(0,0,0,.008)` | `1.235px 1.235px 12px 12px` | 215.294px | 9.265px |
| 稳定后（知识库） | 16px | 1334px | `rgba(0,0,0,.08)` | `12px`（四角） | 0（`opacity:0`） | 90px |

- 中间帧各项均为**非整值插值**，证明 top / width / radius / 描边色 / 导航收起 / 上留白都在补间，不是硬切。
- `.layer-kb` 的 `opacity` 全程恒为 **1**；`.k-mid` 从 0 → 1，其 `backdrop-filter` 在 `opacity` 尚未到 1 时**已经生效**（模糊不再「进入后才加载」）。
- 对照实验（`tmp-cdp` 截图，验证后已删）：元素**自身** `opacity:.5` → 条纹仍被模糊；**祖先** `opacity:.5` → 条纹清晰无模糊。
  这就是 `.layer-kb` 不能整层透明的直接证据。

截图产物见本轮临时目录（验证后已删除），关键帧为：浅色首页 / 开启区域面模糊 / 暗色首页 / 设置面板（显示 tab）。

---

## 6. 风险与遗留

1. **无自动化视觉回归**：本轮依赖 CDP 截图人眼复核，后续改动玻璃/暗色令牌仍建议跑一次同款脚本。
2. ~~**文字包边的累积效应**~~：第52轮已撤销包边，本条作废。可读性不再依赖 `text-shadow`，
   若未来觉得某处文字在壁纸上不清，应优先调「文字色档位 / 壁纸遮罩」，不要重新引入全站包边。
3. **主题快照不覆盖布局**是有意取舍：用户如需「连布局一起存」，应新增第二类快照（`LayoutSnapshot`）而不是放开现有字段。
4. **暗色彩块**只治了两类高频元素；若后续新增分类色/新徽标，需要同步补暗色变体，否则会重新出现亮块。
5. **玻璃祖先透明度极易复发**：任何人给 `.layer-kb` 或三栏的**上层容器**加 `opacity` / `filter` / `transform`
   都会破坏 `backdrop-filter` 采样（见 motion-design.md §5.2 #4）。改动模式层结构时必须复核这条。

## 7. 纸本化改版（第103轮，用户选定方向：编辑部纸本 + 朱砂）

### 7.1 结论

去掉「紫强调 + 多色相光斑 + 渐变字」的 AI 生成观感，改为**暖白纸面 + 墨色层级 + 一处朱砂 + 标题衬线**。

### 7.2 具体规则（现行）

- **强调色**：新增印刷色板 `vermilion / ink / pine / ochre / graphite`（`theme/appearance.ts`），默认 `vermilion #B23A2E`；
  旧键 `violet/sky/emerald/rose/amber` 在 `stores/ui.ts` 迁移到最近油墨色（避免选着紫、显示成红）。
- **自选色**：只做同色相深浅推导（`shade`），不再沿色环推相邻色相，`shiftHue/HSL` 已删除。
- **背景**：`.bg-base` 只留墨色径向晕（`color-mix(--ink 5%/3%)`）；`.orb` 统一为墨色低透明；
  网格遮罩改墨色；删除深色专用彩色光斑规则。任何页面不得再引入 2 个以上色相的装饰渐变。
- **字体**：新增 `--font-display`（Georgia / Songti SC / SimSun / Noto Serif），只作用于 `h1–h4`；
  正文与控件保持系统无衬线。标题个性来自字面与字号，不靠颜色。
- **默认风格预设**：`pearl`（暖白 #F1F0EB 纸面），原默认 `apple`。
- **渐变清理**：Hero 主标题/副标题改纯色墨字；服务徽标、头像环、按钮、进度条、RetrieveLab 图例、
  通知/AI 面板、展示项目封面、知识图谱节点与文件夹色板全部改为纯色或单色混合。
- **`--accent` 别名**：`computeAppearance` 输出 `--accent = --brand`，修复工作台长期落到
  `var(--accent,#3B82F6)` 兜底蓝的问题（全站紫色 `rgba(94,92,230,α)` 也已批量改为
  `color-mix(in srgb,var(--brand) α,transparent)`）。

### 7.3 验收

- Lighthouse/浏览器实测（沙箱 8766 + 生产构建）：body 背景 `rgb(241,240,235)`，`background-image` 的装饰层均为墨色低透明；
  Hero 标题为纯色衬线；工作台选中态 `rgb(178,58,46)`；控制台无报错。
- `vitest 84` / `vue-tsc` / `build` 通过；`appearance.spec.ts` 与 `ui.spec.ts` 已同步新色键。

### 7.4 防回流

- 禁止再用「两个以上色相」的装饰渐变（含 `linear-gradient` 双彩、彩色 conic 环、彩色光斑）。
- 强调色一律取 `--brand / --brand-2 / --brand-3`；不得写死 `#5E5CE6/#0A84FF` 等旧紫蓝，也不得依赖未定义变量的兜底色。
