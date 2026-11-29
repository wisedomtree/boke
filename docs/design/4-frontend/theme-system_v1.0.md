# 主题系统 v1.0

> 状态：现行（第 104 轮，ADR-101）
> 适用范围：`web/` 全站外观（博客 / 知识库 / 工作台 / 设置中心）
> 代码事实源：`web/src/theme/appearance.ts`、`web/src/theme/presets.ts`、`web/src/theme/tokens.ts`、`web/src/styles/app.css`

## 1. 目标与边界

主题系统只解决「看起来是什么样」，不解决「内容怎么排」：

- **管**：明暗、纸面/墨色/描边/阴影、强调色、文字色、圆角、密度、字号、主区间距、背景氛围、图层通透度、玻璃。
- **不管**：列宽、博客容量、行号、侧栏组件、阅读位置。这些属于阅读布局，切主题不得打乱。
- **唯一入口**：所有颜色与几何计算集中在 `theme/appearance.ts`，组件只消费 CSS 变量，禁止在组件里另造色值。

## 2. 五层模型

```
① 语义输入        ui store（theme / stylePreset / accent / textColors / radius / density / fs / pad / mainGap / bg* / l2..l4 / fx）
      ↓
② 计算层          appearance.ts（纯函数 computeAppearance）+ presets.ts（4 套中性色）+ tokens.ts（圆角/密度）
      ↓
③ CSS 变量层      App.vue 把计算结果写到 <html>（--paper / --ink* / --brand* / --surface-* / --r* / --sp-* …）
      ↓
④ 语义面料        --surface-2 / --surface-3 / --surface-4（区域面 / 容器面 / 浮层）
      ↓
⑤ 组件消费        组件只写 background:var(--surface-N)、color:var(--ink*)、border:1px solid var(--line)
```

铁律：**越靠下越只读**。组件不允许跳过 ②③ 直接写十六进制颜色；新增颜色必须先进入 ① 或 ②。

## 3. 主题维度

### 3.1 明暗（`ui.theme`）

- 取值：`light` / `dark`，由 `PRESETS[preset][theme]` 选出一组中性色。
- 入口：顶栏月亮按钮（`ui.toggleTheme`）、设置 → 主题 → 浅色/深色（`ui.setTheme`）。
- 明暗只换中性色，不覆盖强调色、几何、布局。

### 3.2 风格预设（`ui.stylePreset`）

| 键 | 名称 | 纸面 | 定位 |
| :--- | :--- | :--- | :--- |
| `apple` | 苹果 | 纯白 | 最凝练干净，接近系统原生 |
| `mono` | 单色 | 纯灰 | 去色偏，最接近「黑白灰」本义 |
| `graphite` | 石墨 | 暖灰哑光 | 杂志 / 编辑质感 |
| `pearl` | 珍珠（默认） | 暖白奶油 | 纸本方向，与朱砂强调色成套 |

预设只控制 18 个中性令牌（纸面、墨色四档、描边、底色、控件底、阴影等），**不控制强调色**。设置中心用「纸面 / 容器面 / 墨色」三色板预览，切换前即可预判。

### 3.3 强调色（`ui.accent`）

- 固定板：`vermilion`（朱砂，默认）/ `ink` / `pine` / `ochre` / `graphite`，外加 `custom`。
- 自选色只做**同色相深浅推导**（`brand-d` / `brand-2` / `brand-3`），不沿色环推相邻色相。
- 历史糖果色键（violet/sky/emerald/rose/amber）在读取时迁移到最近的印刷色，避免错位。
- `--accent` 是历史别名，恒等于 `--brand`；组件新代码统一用 `--brand`。

### 3.4 文字色（`ui.textColors`）

- 四档：`ink` / `ink2` / `ink3` / `ink4`，按明暗分别保存。
- 未自定义时跟随当前预设；自定义值只接受 `#RRGGBB`，非法值回落预设。
- 文字色与通透度、玻璃开关**完全无关**。

### 3.5 几何与节奏

| 维度 | 令牌 | 取值 |
| :--- | :--- | :--- |
| 圆角 | `--r` `--r-sm` `--r-card` `--r-wid` | sm / md / lg |
| 密度 | `--gap` `--sp-1..5` | cozy / comfy / loose |
| 字号 | `--fs` `--fs-xs..2xl` | xs 12 / sm 13 / md 14 / lg 16 / xl 18 |
| 主区间距 | `--pad` `--mgap` `--split-w` | pad 10–190px；mgap 0.4–1.9 |

### 3.6 背景与图层

- 图层 1：背景（壁纸 / 底色 / 光斑强弱），`--bg-str`。
- 图层 2：区域面（顶栏、三栏、工作台外框），`--l2-a`、`--l2-tint`。
- 图层 3：容器面（卡片、面板、按钮底），`--l3-a`。
- 图层 4：浮层（弹窗、菜单、悬停态），`--l4-a`。
- 通透度只作用于**底色/描边/阴影**，绝不进入文字变量。调低通透度只应看到面变透，字不该变淡。

### 3.7 主题方案（`ui.savedThemes`）

一套方案 = 外观快照（主题 / 预设 / 强调色 / 文字色 / 圆角 / 密度 / 字号 / pad / mainGap / 背景 / 四层通透度 / 玻璃），最多 12 套。
切换方案只写回外观字段，不动阅读布局；同名保存需二次确认，误点不会覆盖。

## 4. CSS 变量清单

### 4.1 颜色与强调

| 变量 | 来源 | 用途 |
| :--- | :--- | :--- |
| `--brand` `--brand-d` `--brand-2` `--brand-3` | `ACCENTS` / 自选色推导 | 强调、悬停加深、辅助色 |
| `--accent` | `= --brand` | 历史别名（工作台等） |
| `--paper` `--paper-sheen` | 预设 | 纸面与高光 |
| `--ink` `--ink-2` `--ink-3` `--ink-4` | 预设 + 自定义文字色 | 四档文字 |
| `--line` | 预设 | 描边 / 分隔 |
| `--app-bg` | 预设 | 页面底色 |
| `--ctrl` `--ctrl-2` `--hover` | 预设 | 控件底 / 悬停 |
| `--code-bg` `--quote-line` `--tag-bg` | 预设 | 代码 / 引用 / 标签 |
| `--sh-card` `--paper-shadow` `--tb-shadow` | 预设 | 卡片 / 纸面 / 顶栏阴影 |

### 4.2 面料

| 变量 | 公式（概念） | 用途 |
| :--- | :--- | :--- |
| `--glass-bg` | 纸面混入 `--l2-tint` 的品牌色 | 面料基色 |
| `--surface-2` | `glass-bg × l2-a` | 区域面：三栏、工作台外框、顶栏 |
| `--surface-3` | `(glass-bg + 5% ink) × l3-a` | 容器面：卡片、面板、按钮底 |
| `--surface-4` | `(glass-bg + 10% ink) × l4-a` | 浮层：弹窗、菜单、悬停 / 激活态 |
| `--line-2` | `ink × 16%` | 面板级描边（比 `--line` 更实） |

为什么混入 `--ink` 而不是写死灰度：同一套公式在浅色下逐档压深、深色下逐档提亮，无需为明暗各写一份；也保证任何预设都自带层级差。

### 4.3 几何 / 间距 / 动效

`--r` `--r-sm` `--r-card` `--r-wid`；`--gap` `--sp-1..5`；`--fs` 系列；`--pad` `--mgap` `--split-w`；`--dur-fast/mid/slow/page` + `--ease-out/soft`。

## 5. 工作台主题适配（第 104 轮）

工作台按同一套面料阶梯组织，不再使用「glass-bg × alpha」的临时混色：

- 外框 `.wb-frame` / 面板库 `.wb-side`：`--surface-2`（区域面）。
- 单个面板 `.wb-pane`：`--surface-3`（容器面），与外框形成一档抬升。
- 面板库条目的悬停 / 已打开、抽屉、浮层：`--surface-4`。
- 初始桌面卡片：默认 `--surface-3`，悬停 `--surface-4`；强调只落在图标瓦片与「+ 添加」。

初始桌面 = `layout.panes` 为 0。关闭最后一个面板或点顶栏「回到桌面」即可回到该状态；默认布局不再预置任何面板。

## 6. 扩展指南

### 新增风格预设

1. `web/src/stores/ui.ts`：`StylePreset` 增键。
2. `web/src/theme/presets.ts`：补 `light` / `dark` 各 18 个中性令牌（对齐 `PresetNeutral`）。
3. `stores/ui.ts`：`PRESET_KEYS` 与 `normalizeSnapshot` 的默认值。
4. `components/Ui/SettingsPanel.vue`：`stylePresets` 增名称/定位，色板自动生成。
5. 跑 `theme/appearance.spec.ts` 与 `stores/ui.spec.ts`，确认回退与快照仍稳定。

### 新增强调色

1. `stores/ui.ts`：`Accent` 与 `ACCENT_KEYS` 增键（旧键走 `LEGACY_ACCENTS` 迁移）。
2. `theme/appearance.ts`：`ACCENTS` 补 `brand / brandD / brand2 / brand3`，保持低饱和、纯色、无渐变。
3. `SettingsPanel.vue`：`accents` 色板增一项。
4. 确认深浅主题下对比度可读（尤其按钮白字）。

### 新增语义令牌

先判断它属于哪一层：颜色 → `presets.ts`；尺寸 → `tokens.ts`；派生规则 → `appearance.ts`。
禁止在组件 CSS 里新增裸色值；一次性装饰（阴影角度等）也优先复用现有令牌。

## 7. 防回流规则（硬约束）

1. 禁止文字渐变、彩色渐变标题、糖果色 / 多色相光斑。
2. 禁止把 alpha / opacity 写进文字颜色或文字容器整体透明度。
3. 禁止组件自造十六进制色；颜色只来自 CSS 变量。
4. 禁止只用 alpha 区分 `--surface-2/3/4`——必须保留「混 ink」的层级差。
5. 禁止给初始页文字加 text-shadow / drop-shadow 立体效果（第 104 轮用户明确要求）。
6. 新增主题维度必须同时更新本文档与 `project-memory/03-决策记录.md`。

## 8. 自检与验收

- 单测：`web/src/theme/appearance.spec.ts`（强调色推导、文字色回落、alpha 不进文字）、`web/src/theme/tokens.spec.ts`、`web/src/stores/ui.spec.ts`（快照校验/主题应用）。
- 类型与构建：`npx vue-tsc --noEmit`、`npm run build`。
- 人工核对：设置 → 主题，依次切换浅/深与四套预设，观察三档层级示意、工作台外框/面板、卡片与浮层是否逐档可辨；控制台无报错。
