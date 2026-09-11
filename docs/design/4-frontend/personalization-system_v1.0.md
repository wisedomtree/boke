# 个性化系统设计与功能梳理 v1.0

> 日期：2026-09-07　性质：系统设计（**待用户确认后实施**）　范围：`web/` 个性化全部功能（BlogPanel / SettingsPanel personal tab / 全局 CSS 变量链）
> 前置文档：`docs/design/personalization-design_v1.0.md`（视觉令牌扩展，已实施）、`docs/design/settings-center-redesign_v1.0.md`（设置中心总体设计）
> 本文目标：① 以代码验证为准，盘点个性化全部配置项的**真实生效状态**；② 给出分层模型与信息架构定案；③ 逐项给出修复方案与优先级。
> 所有「生效/失效」结论均经本轮代码逐行验证（引用行号），非推测。

---

## 1. 现状盘点

### 1.1 入口 × 持久层

| 入口 | 面板 | 持久层 | 目标用户 |
| --- | --- | --- | --- |
| 博客顶栏齿轮 | BlogPanel | sessionStorage（`boke-ui-session`） | 访客（快速观感） |
| 知识库顶栏齿轮 → 设置 → 个性化 | SettingsPanel `personal` tab | localStorage（`boke-ui`） | 作者（全量定制） |

三层存储：`boke-ui`（作者默认）/ `boke-ui-session`（访客会话，退出即删）/ `boke-cols`（列宽 v2）。写入层由 `ui.layer`（`session` / `author`）判定（`ui.ts` L128、L158）。

### 1.2 配置项生效状态总表（核心）

| 字段 | 控件位置 | 生产链（setter → applyCssVars） | 消费链 | 状态 |
| --- | --- | --- | --- | --- |
| theme | BlogPanel + SettingsPanel | `data-theme` 属性 | app.css 全局分支 | ✅ |
| accent / accentCustom | 同上 | `--brand/--brand-d/--brand-2/--brand-3` | 全局组件 | ✅ |
| stylePreset | SettingsPanel | `applyStyleVars()` 内联 18 个中性令牌 | 纸面/墨色/描边/控件底等 | ✅（但 `data-style-preset` 属性本身无消费者 → P5） |
| radius / density / fs | SettingsPanel | `--r*` / `--gap,--sp-*` / `--fs*` 7 刻度 | 全局 | ✅ |
| pad | SettingsPanel | `--pad` → `--side-pad`（app.css L23） | KB 舞台留白 | ✅ |
| cols.bl / br | SettingsPanel | `--bl/--br` → `--side-w`（app.css L205） | KB 左右栏 | ✅ |
| cols.b_l / b_r | SettingsPanel | `--b-l/--b-r` | 博客列宽 | ✅ |
| blogCap | BlogPanel | `--blog-cap` → `--xcap`（app.css L204） | 博客三栏上限 | ✅ |
| bgStrength | SettingsPanel | `--bg-str` | 光斑/网格/星尘浓度（app.css L87-90、174-183） | ✅ |
| bgEffect | SettingsPanel | `data-bg-effect` | 光斑漂移动画开关 | ⚠️ 关闭后静态光斑仍在 → P7 |
| glassType | SettingsPanel | `data-glass` + solid 强制不透明（App.vue L148-150） | 玻璃质感三态 | ⚠️ solid 时透明度滑杆失效无提示 → P2 |
| glass（0~80，「图层3·顶栏通透度」） | SettingsPanel | `l3 = 1 - glass/100*0.55` → `--tb-a` + `--l3-a` | `--tb-a`：博客/showcase/about 顶栏（app.css L212、ShowcaseView L106、AboutView L61）；**`--l3-a`：零消费者**；**KB 顶栏消费的是 `--l2-a`**（app.css L207） | ❌ KB 模式滑杆无效 → P3 |
| l2Opacity（「图层2·内容面通透度」，UI 40~100） | SettingsPanel | `l2 = l2Opacity/100` → `--l2-a` + `--surf-a` | `--l2-a`：KB 顶栏/kcol/lcard/reader/wiki-read/ds-frame（app.css L207/217/314/523-554/576）；`--surf-a`：博客 widget-c/blog-main（app.css L225） | ✅ 有效（口径需统一 → P6） |
| l2Tint（0~30） | SettingsPanel | `--l2-tint` → `--glass-bg` 色彩混合（app.css L15） | 内容面淡品牌色相 | ✅ |
| bgImage / bgImageOpacity / bgBlur | SettingsPanel | Desktop.vue L79-80 `.bg-wall`（z-index:0） | 壁纸层 | ⚠️ 链路存在；KB 可见（`.has-wall` 底色让位，app.css L89-90/177-178）；**博客初始页被 Hero 满屏遮挡** → P1 |
| heroFx（0~100） | SettingsPanel | BlogHero.vue L134/L137（粒子数联动） | 初始页粒子密度 | ⚠️ 浅色有效；**深色 watch 直接跳过** → P4 |
| heroBlur（0~30） | SettingsPanel | `--hero-blur`（BlogHero.vue `.bh-bg` 的 `backdrop-filter`） | 初始页背景玻璃磨砂强度：**只模糊身后**的壁纸/页面底色，星球/文字/播放器等前景不受影响 | ✅ 与图层1/2/3 解耦 |
| heroTransparency（0~100，-1=未手动调整） | SettingsPanel | `faceAlpha = ui.heroTransparency >= 0 ? 1 - v/100 : (有壁纸 ? 0 : 主题默认)` → `--hero-face-a`（BlogHero.vue L26-30、L286） | 初始页玻璃面**自身**浓淡：100=全透（露出身后壁纸/页面底色）/ 0=不透明纯色面；**与图层1/2/3 完全解耦**，未设置壁纸时同样可调（旧实现的两处「不可用」根因：滑杆 `:disabled="!ui.bgImage"`、`.has-wall` 下强制 `.bh-bg{background:transparent}`，均已移除） | ✅ |

### 1.3 数据流（现状）

```
ui store state
  → setXxx()（clamp）
  → App.vue watch（20 字段数组，L173）
  → applyCssVars()：CSS 变量 + data-theme/data-bg-effect/data-glass
  + applyStyleVars()：预设 18 中性令牌内联
  → app.css / 组件消费
persist()：按 ui.layer 写 sessionStorage 或 localStorage；restore() 启动合并
SettingsPreview：自行 watch（settingsTab/accent/theme/heroFx）绘制缩略卡
```

---

## 2. 问题清单（P0 → P2，含证据）

### P0 —— 用户直接感知「不可用」

| # | 问题 | 根因（代码证据） | 影响 |
| --- | --- | --- | --- |
| P1 | **壁纸在博客初始页不可见** | `.blog-hero{position:fixed;inset:0;z-index:60}` 满屏实底渐变（BlogHero.vue L279）vs `.bg-wall{z-index:0}`（app.css L172） | 博客模式上传壁纸后看不到任何变化（只有滚过 Hero 才可能露出）；KB 模式正常。用户认知＝「壁纸功能坏了」 |
| P2 | **实底模式下透明度滑杆全失效、无提示** | `glassType==='solid'` 时 applyCssVars 强制 `l2=l3=1`（App.vue L148-150），而 SettingsPanel「图层2/图层3」滑杆仍可拖动 | 拖滑杆视觉零变化，无禁用态、无说明 → 「内容面调节不可用」 |
| P3 | **「图层3·顶栏通透度」在 KB 无效** | KB 顶栏消费 `--l2-a`（app.css L206-207，注释「知识库顶栏属图层2」）；`--l3-a` 全仓零消费；`--tb-a` 只驱动博客系顶栏 | 同一滑杆博客顶栏有反应、KB 顶栏没反应；语义错位 |
| P4 | **heroFx 深色主题无效** | BlogHero.vue L203 `watch(() => ui.heroFx, () => { if (!isDark.value && cvs.value) buildParts() })` —— 深色直接跳过重建 | 深色主题拖「动效强度」无任何反应；且 hint 文案宣称「深色主题同步增强太阳系星轨浓度」超前于实现 |

### P1 —— 效果打折 / 口径错位

| # | 问题 | 证据 |
| --- | --- | --- |
| P5 | `data-style-preset` 死属性 | App.vue L100 写入，全仓无任何 CSS 消费（预设实际靠 applyStyleVars 内联生效，功能不受影响） |
| P6 | 透明度口径三处不一 | l2Opacity：UI 滑杆 min=40（SettingsPanel L392）/ store clamp 0~100（ui.ts L236）/ ui.ts L63 注释「glass 统一驱动 --tb-a 与 --surf-a」与实现不符（`--surf-a` 实由 l2Opacity 驱动） |
| P7 | bgEffect=off 语义弱于直觉 | 关闭后 `.bg-base` 静态光斑仍在（app.css L89-90、177-178），只停漂移动画；hint 未说明 |

### P2 —— 打磨项

| # | 问题 | 说明 |
| --- | --- | --- |
| P8 | BlogPanel 文案失实 | 「以下调整仅本次访问生效」——登录作者的写入同步行为与文案不一致（persist 按 layer 判定）；需二选一对齐（§5） |
| P9 | 预览缩略卡与全局令牌 1~2px 偏差 | SettingsPreview 自算尺寸未复用全局 RADII/DENSITIES 常量 |
| P10 | 壁纸上传失败无反馈 | onWallpaperChange 依赖 `/api/upload/image`，后端未起/上传失败时需 toast 提示（实施时核对错误分支） |

---

## 3. 设计原则（系统定案）

1. **可见即可用**：每个控件必须在其文案承诺的范围内产生可感知效果；不满足时必须禁用 + 说明原因（而不是可拖但无效）。
2. **单一语义**：一个字段只驱动一个视觉语义；删除死变量（`--l3-a`）；注释必须与实现一致。
3. **三层模型定案**（文案、变量、消费三方对齐）：
   - **图层1 = 壁纸**（`.bg-wall`）：壁纸图 + 不透明度 + 模糊
   - **图层2 = 内容面**：KB 顶栏、kcol、lcard、reader、wiki、博客卡片——「承载内容的面」
   - **图层3 = 浮层顶栏**：blog/showcase/about 顶栏——「浮于内容之上需优先辨识的层」
4. **降级联动**：solid → 透明度滑杆禁用；无壁纸 → 壁纸滑杆禁用（已实现）；深色 → heroFx 补齐行为而非跳过。
5. **层如实**：访客/作者的持久化行为与面板文案严格一致。

---

## 4. 信息架构

### 4.1 两面板分工

| | BlogPanel（session） | SettingsPanel personal（author） |
| --- | --- | --- |
| 定位 | 看客的快速调节 | 作者的全局定制 |
| 内容 | 主题 / 强调色 / 字号 / 三栏上限 / 侧栏组件开关 + 重置 | 动效 / 色彩质感 / 背景氛围与壁纸 / 图层通透 / 排版布局 |
| 原则 | 不进作者层定制项（壁纸/预设/列宽等不在此露出） | KB 布局段仅作者可见（现状正确，保留） |

### 4.2 personal tab 分组重排（现状 10 块 → 重组 5 组，只动 DOM 顺序与标题，不动逻辑）

```
A 初始页动效    heroFx
B 色彩与质感    强调色 / 风格预设 / 玻璃类型（solid 联动见 §4.3）
C 背景与壁纸    背景风格强弱 / 背景动效 / 图层1 壁纸（上传·不透明度·模糊）
D 图层通透度    图层2 内容面（通透度 + 淡色相）/ 图层3 顶栏
E 排版与布局    圆角 / 密度 / 字号 / 两侧留白 / KB 左右栏宽（KB 专属段收尾）
```

### 4.3 联动禁用矩阵

| 条件 | 禁用项 | 提示文案 |
| --- | --- | --- |
| glassType = solid | 图层2 / 图层3 通透度滑杆 | 「实底模式下通透度固定为不透明，如需调节请切换玻璃质感」 |
| 未上传壁纸 | 壁纸不透明度 / 模糊 | 已实现（显示「—」） |
| theme = dark | heroFx 保持可用 | hint 补齐深色行为描述（随 P4 修复） |

---

## 5. 数据流收敛方案

### 5.1 变量映射定案（消费侧改动最小）

```
l3（glass 滑杆） → --tb-a      消费：博客系顶栏 + KB 顶栏（P3 修复后）
l2（l2Opacity）  → --l2-a      消费：KB 内容面
                → --surf-a     消费：博客内容面（别名，保留写入避免大改 app.css）
删除 --l3-a 写入（死变量）
```

### 5.2 P3 的两个方案（需拍板）

- **方案 A（推荐）**：顶栏统一归图层3 —— app.css L207 KB 顶栏 `var(--l2-a)` 改 `var(--tb-a)`。两个模式的「顶栏通透度」滑杆行为一致，符合直觉；同时把 L206 注释同步修正。
- **方案 B**：维持 KB 顶栏=图层2，把「图层3」文案改为「博客顶栏通透度」并删 `--l3-a`。改动最小，但两模式行为仍不一致。

### 5.3 P8 的两个方案（需拍板）

- **方案 a（推荐）**：BlogPanel 严格只写 session（登录作者也不落盘）——「重置」按钮已提供恢复路径；作者长期定制统一去 KB 设置，语义最干净，文案不动。
- **方案 b**：保留「登录作者同步 localStorage」现状，文案改为「访客仅本次生效；登录作者将保存为默认」。

### 5.4 watch / persist

维持现状（20 字段 watch 数组 + layer 双区持久化），不做重构。

---

## 6. 逐项修复方案

| # | 根因 | 方案 | 涉及文件 | 验收 |
| --- | --- | --- | --- | --- |
| P1 | Hero 满屏实底遮壁纸 | 先 playwright 实测：① KB 模式壁纸可见性 ② 博客滚动过 Hero 后壁纸可见性。若博客内容区仍有实底容器挡壁纸则修复之；博客初始 Hero 保持实底（Hero 本身是景观，属设计预期），在壁纸 block 的 hint 中注明「壁纸在博客初始页由欢迎页承载展示，滚动后可见」 | Desktop.vue / app.css / BlogHero.vue / SettingsPanel.vue | KB 上传壁纸立即可见；博客滚过 Hero 后壁纸可见；不透明度/模糊实时生效 |
| P2 | solid 强制不透明但滑杆可用 | 两个通透度滑杆加 `:disabled="ui.glassType==='solid'"` + hint 联动文案（§4.3） | SettingsPanel.vue | solid 时滑杆禁用有说明；切回 glass/liquid 恢复可用 |
| P3 | `--l3-a` 死变量 + KB 顶栏错层 | 按 §5.2 方案 A：app.css L207 改消费 `--tb-a`；App.vue 删除 `--l3-a` 写入；修正 ui.ts L63 注释 | app.css / App.vue / ui.ts | 「图层3」滑杆在 KB 与博客顶栏同步生效 |
| P4 | 深色 watch 跳过 | 去掉 `!isDark.value` 条件；为深色分支提供按 heroFx 缩放的粒子/星轨参数（与浅色同源联动） | BlogHero.vue | 深色主题拖动 heroFx，初始页粒子密度即时变化 |
| P5 | 死属性 | 删除 `root.setAttribute('data-style-preset', ...)`（YAGNI；未来需要属性钩子再加回） | App.vue | 构建通过，预设切换行为不变 |
| P6 | 口径不一 | store clamp 改为 40~100 与 UI 一致（低于 40 内容面难以辨认）；修正 ui.ts L63 注释为真实映射 | ui.ts | restore 旧数据 <40 时收敛到 40；滑杆与生效范围一致 |
| P7 | off 语义弱 | hint 改为「关闭后光斑静止（保留静态光斑）；如需完全素净，请将背景风格强弱拉到 0」 | SettingsPanel.vue | 文案与行为一致 |
| P8 | 文案失实 | 按 §5.3 方案 a：persist 对 BlogPanel 入口强制 session（登录作者亦然），文案不动 | ui.ts | 登录作者在 BlogPanel 调节，刷新后还原；KB 设置照常落盘 |
| P9 | 预览偏差 | SettingsPreview 复用全局 RADII/DENSITIES 常量 | SettingsPreview.vue | 缩略卡与实际渲染一致 |
| P10 | 上传静默失败 | onWallpaperChange 失败分支补 `ui.toast('壁纸上传失败，请确认服务已启动')` | SettingsPanel.vue | 后端未起时上传有明确反馈 |

---

## 7. 实施阶段

| 阶段 | 内容 | 回归 |
| --- | --- | --- |
| 一（P0） | P2 禁用联动 → P3 变量贯通 → P4 heroFx 深色 → P1 壁纸可见性实测与修复 | `npx vitest run` + `npm run build` + playwright 截图（KB/博客×明/暗×有/无壁纸） |
| 二（P1） | P5 删死属性 → P6 口径统一 → P7 文案 | 同上（轻量） |
| 三（P2） | P8 文案对齐 → P9 预览对齐 → P10 上传反馈 | 同上（轻量） |

---

## 8. 验收清单

- [ ] KB 模式：上传壁纸立即可见；不透明度/模糊滑杆实时生效
- [ ] 博客模式：滚过 Hero 后壁纸可见；初始页 Hero 观感不回退
- [ ] glassType=solid：图层2/图层3 滑杆禁用且有说明
- [ ] 「图层3·顶栏通透度」：KB 顶栏与博客顶栏同步变化
- [ ] 深色主题：heroFx 滑杆拖动，初始页粒子密度即时变化
- [ ] l2Opacity：滑杆范围与生效范围一致（40~100）；旧数据平滑收敛
- [ ] BlogPanel：访客与登录作者的持久化行为与文案一致
- [ ] 壁纸上传失败有 toast 反馈
- [ ] vitest 全部通过、vite build 通过
