# 个性化体系 设计文档 v1.0

> 范围：风格预设（Style Preset）、强调色自选（Accent）、正文字号刻度（Font Scale）、文章封面（Cover）、初始页 01 星球 / 银河星系。
> 目标：让「配置影响面」从「微调纸面灰阶」扩展为「全组件可见改造」，解决当前风格预设与字号影响过于微弱的问题。

---

## 1. 设计原则

| 原则 | 说明 |
| --- | --- |
| 层分离 | **强调色（Accent）** 只管品牌色（`--brand/brand-d/brand-2/brand-3`）；**预设风格（Preset）** 只管中性色（纸面/墨色/描边/阴影/控件底色）；**字号（Font Scale）** 只管文字刻度。三者正交，可任意组合。 |
| 即改即存 | 所有个性化配置写 `localStorage`（作者层）或 `sessionStorage`（访客会话层），通过 `applyCssVars()` 内联写回根元素，无需刷新。 |
| 影响面广 | 预设必须驱动「控件底色 / 悬停态 / 输入框 / 焦点环 / 代码块 / 引用 / 标签」等离散令牌，而非只改 `--paper/--ink/--line`。 |

---

## 2. 强调色（Accent）

### 2.1 固定色板（5 个，保留）
`violet / sky / emerald / rose / amber`，每个映射 `{ brand, brandD, brand2, brand3 }`。

### 2.2 自选色（新增）
- 新增 `Accent = 'custom'` 与 `state.accentCustom: string`（hex，如 `#FF6B9A`）。
- 选中 `custom` 时，`App.vue/applyCssVars()` 由用户给出的 hex 推导四色：
  - `brand` = 原色
  - `brandD` = 原色加深（`darken`）
  - `brand2` = 原色提亮（`lighten`）
  - `brand3` = 原色进一步提亮 / 偏冷
- `SettingsPanel.vue` 在强调色色板末尾追加「自选」按钮，选中后显示原生 `<input type="color">`。

### 2.3 推导算法（前端纯净实现）
在 `App.vue` 内提供 `hexToRgb / mixBy / darken / lighten` 工具，品牌、品牌深、品牌亮、品牌亮2 分别按 `0 / -18% / +22% / +40%` 明度偏移（近似），以 `rgb()` 输出。

---

## 3. 风格预设（Style Preset）

### 3.1 预设清单（4 套）
`apple / mono / graphite / pearl`，每套含 `{ light, dark }` 两套中等性色。

### 3.2 令牌清单（扩展后）
`PresetNeutral` 由原来的 10 个令牌扩为以下字段，`applyStyleVars()` 全部写回：

| 令牌 | 作用 | 消费组件 |
| --- | --- | --- |
| `paper` | 容器纸面 | 所有卡片/面板 |
| `paper-sheen` | 纸面高光（半透明白） | 输入框、次级面板 |
| `ink` | 主文字 | 标题/正文 |
| `ink2` | 次文字 | 副标题/标签 |
| `ink3` | 弱文字 | 辅助说明 |
| `ink4` | 极弱文字 | 占位/分隔符 |
| `line` | 描边/分隔线 | 边框、分割线 |
| `app-bg` | 页面底色 | 舞台背景 |
| `ctrl` | 控件底色（未选中） | 按钮/分段控件/输入框底 |
| `ctrl2` | 选中/悬停控件底色 | `.active` 态、hover |
| `hover` | 悬停覆盖色 | 列表悬停 |
| `focus-ring` | 焦点环 | 输入聚焦 |
| `code-bg` | 代码块底 | 行内代码/代码块 |
| `quote-line` | 引用描边 | blockquote |
| `tag-bg` | 标签底 | pill/tag |
| `sh-card` | 卡片阴影 | 卡片 |
| `paper-shadow` | 面板阴影 | 舞台面板 |
| `tb-shadow` | 顶栏阴影 | 顶栏 |

### 3.3 影响面扩大
原 `applyStyleVars` 只写入 10 个中性令牌；本次扩展到约 18 个，并把 `app.css` 中散落的硬编码控件底色（`rgba(30,32,50,.05/.06)`、`rgba(255,255,255,.22)` 等）统一替换为 `var(--ctrl)` / `var(--ctrl2)` / `var(--hover)` / `var(--tag-bg)` 等，使预设切换能「肉眼可感」地改变全局气质。

---

## 4. 正文字号（Font Scale）

### 4.1 基线
`--fs` 仍由 `ui.fs`（`sm/md/lg`）决定，映射为 `12px / 14px / 16px`（比原 14.5 略收敛、跨度更清晰）。

### 4.2 刻度令牌（相对基线，全部用 `calc()` 派生）
```css
--fs-xs:calc(var(--fs)*.8);   /* 辅助/角标 */
--fs-sm:calc(var(--fs)*.9);   /* 次级/说明 */
--fs:14px;                    /* 正文基线 */
--fs-lg:calc(var(--fs)*1.15); /* 正文大字/列表 */
--fs-title:calc(var(--fs)*1.3);  /* 卡片标题 */
--fs-xl:calc(var(--fs)*1.7);     /* 详情主标题 */
--fs-2xl:calc(var(--fs)*2.1);    /* 大 Banner / 初始页文案 */
```
所有刻度由 `--fs` 单点派生，改档即全局联动。

### 4.3 覆盖改造
把 `app.css` 中卡片标题、正文简介、详情主标题、meta、阅读器 body、代码字号等固定 `px` 替换为对应刻度令牌；Vditor 编辑器亦由 body 基线继承。

---

## 5. 文章封面（Cover）

### 5.1 数据模型
- 封面存于 **frontmatter 的 `doc_meta.cover`**（与 `folder` 同层），避免独占 frontmatter 字段。
- 序列化时 `PersonalDoc.cover`（`doc_meta.get('cover','')`）注入 `DocListItem/DocOut/BlogPost` 的 `cover` 字段。
- `DocUpsert` 顶层加 `cover: str = ""`，`create_doc/update_doc` 将其并入 `doc_meta.cover`。

### 5.2 卡片布局
| 布局 | 封面位置 |
| --- | --- |
| 双列（`cols-2`） | 封面在卡片**顶部**（横向全宽，替代渐变卡头） |
| 单列（`cols-1`） | 封面在卡片**右侧**（纵向条状缩略图，内容居左） |

- 无封面时回退到现有渐变卡头（`grad`）。
- 卡片仍保留快速编辑、类型标签、简介、meta 等。

### 5.3 编辑器入口
`KbMid.vue` 编辑工具栏（`ed-tool`）加「封面」按钮：上传图片（复用 `/upload/image`），写 `kb.current.doc_meta.cover` 并 `markDirty()`；可清除。

---

## 6. 初始页（01 星球 → 银河系）

### 6.1 浅色页参数（已落地）
- 地球半径 = 基准 × 1.2，01 之间距离不变 → 增加粒子密度（数量 ×1.44）让星球更精细。
- 地球-月球距离 = 地球直径（2× 半径）。
- 月球直径 = 地球半径 × 0.8（即地球直径的半径再小 20%）。
- 白色背景：加径向渐变光斑 + 极淡网格，降低单调感（`bgStrength` 联动）。

### 6.2 银河系形态（已落地）
- 中心区域疏散，避免「过于密集/记成一团」。
- 不止摆臂：用 3D 投影 + 径向密度分布表现星系**体积感**。
- 每个 01 粒子代表一个恒星系，随缩放/距离保持层次。

---

## 7. 附录：文件改动清单

| 文件 | 改动 |
| --- | --- |
| `web/src/stores/ui.ts` | `Accent` 加 `'custom'`、新增 `accentCustom`、`setAccentCustom`、persist/restore |
| `web/src/App.vue` | 自定义色推导 + `applyStyleVars` 扩展 18 令牌 + 刻度派生 |
| `web/src/components/Ui/SettingsPanel.vue` | 强调色色板加自选 + color picker |
| `web/src/styles/app.css` | 控件底色/字号/封面布局令牌化 |
| `web/src/blog/PostCard.vue` | cover 渲染（双列上/单列右） |
| `web/src/kb/KbMid.vue` | 封面上传入口 |
| `web/src/api/types.ts` | `DocListItem/DocOut/DocUpsert` 加 `cover` |
| `server/app/models/schemas.py` | 同上加 `cover` |
| `server/app/knowledge/personal_service.py` | `cover` 属性写入 `to_list_item`、`doc_meta` 合并 |
