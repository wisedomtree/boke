# Milkdown 编辑器迁移设计与开发方案

> 版本：v0.9（草稿，用户确认后升 V1.0） ｜ 日期：2026-09-09 ｜ 模式：流模式
> 上游依据：《项目现状与功能架构快照 V1.0》§2.5/§7.3、2026-09-09 编辑器选型调研对话（用户已确认选型 Milkdown）
> 变更范围：仅知识库编辑场景；博客前台读取渲染栈（markdown-it）**不在本方案范围内**

---

## 一、背景与目标

### 1.1 现状与痛点

知识库编辑器 = Vditor 3.x（IR 模式），唯一封装点 `web/src/components/Editor/EditorVditor.vue`（470 行），唯一消费点 `web/src/kb/KbMid.vue#L454`。痛点：

| # | 痛点 | 代码证据 |
|---|------|---------|
| P1 | 命令式 jQuery 风格库，v-model 靠 `internal` 标志位手工同步 | EditorVditor.vue#L174-199 |
| P2 | 主题适配靠 `:deep()` 全量覆盖 + `setTheme` 手动同步 | EditorVditor.vue#L412-424 |
| P3 | i18n 按需拉 CDN，离线/内网 404 白屏，需预置 `window.VditorI18n` 绕过 | EditorVditor.vue#L5-7 |
| P4 | 工具栏配置隐式约束（mode 子项必须对象数组，否则崩溃） | EditorVditor.vue#L148-153 |
| P5 | AI「替换选中」直接操作 DOM Range，绕过编辑器事务层 | EditorVditor.vue#L296-313 |
| P6 | 行号 gutter 深度耦合 `.vditor-reset` 内部 DOM，sv 模式失效 | EditorVditor.vue#L96-120 |

根因一致：**Vditor 是黑盒库不是组件**，与本项目「Markdown 文件为事实源」+ Vue3 组件化架构不匹配。

### 1.2 目标

1. 编辑器组件化：v-model 驱动、声明式、无 CDN 运行时依赖（离线可用原则）
2. Markdown round-trip 无损：文档状态即 markdown，不经 HTML 转换层（守住事实源原则）
3. 现有全部编辑能力等价或明确降级（见 §四 对照表，逐项可追溯）
4. AI 选区操作走编辑器事务层（消除 P5 类 DOM hack）
5. 移除 vditor 依赖后的体积净收益（见 §九）

### 1.3 非目标

- 不改博客前台/知识库**读取**渲染（markdown-it + DOMPurify 链路不动）
- 不做多人协同、不做移动端编辑器
- 不引入公式/mermaid/echarts 编辑能力（渲染栈无此需求，见 §二 D-2）

---

## 二、选型决策（ADR）

| # | 决策 | 理由 | 代价与权衡 |
|---|------|------|-----------|
| D-1 | 采用 **`@milkdown/crepe`**（含 kit 全家桶），不选 TipTap/isle-editor，不选 Kit 全自拼 | markdown-first（remark 栈，文档即 MD）；Crepe 预置块手柄/slash 菜单/表格/代码(CodeMirror)/链接气泡，改动面最小；vs TipTap：免去 markdown 转换层与全自建 UI；vs isle-editor：其 HTML/JSON 模型+turndown 有损转换与事实源原则冲突，且 core 停更 2 年 | Crepe UI 风格受限 → 用 CSS 变量覆盖适配玻璃拟态（D-6） |
| D-2 | **关闭 Latex 特性**，不装 katex | 全项目渲染栈（markdown-it）无公式渲染，旧文档扫描确认后可再评估 | 若存量文档含 `$$`，编辑器中显示为文本（与现在读取端表现一致，无回归） |
| D-3 | **行号 gutter v1 砍掉**；P3 可选期用 ProseMirror Decoration 做块级编号 | 现实现 100+ 行 DOM 偏移计算（P6）是维护最重、价值最低的部分；Crepe 块手柄已提供块级操作 | 功能降级，需用户确认（§四 状态列） |
| D-4 | AI 浮动栏：**UI 层原样复用**（Teleport+玻璃样式），**数据层换 ProseMirror selection + `parserCtx`** | 消除 P5 DOM hack；替换选区时经 remark 解析，样式与转义正确 | 比现实现多一层事务逻辑，但更稳 |
| D-5 | 引擎切换开关 = **KbMid.vue 内一行常量**，不进 ui store；`EditorVditor.vue` 保留至 P3 结束 | 回退 = 改一行常量；避免为一次性迁移增加 store 表面 | 迁移期 package.json 双依赖共存（体积暂不收益） |
| D-6 | 主题：**common 主题基线 + 覆盖 `--crepe-*` CSS 变量**映射项目 design tokens；`.dark` 下覆盖暗色组 | 与三态玻璃主题解耦，随 tokens 走；无 nord/frame 强绑 | 具体变量名清单在 P0 验证（PoC 验证点 V-2） |

> 版本策略：`@milkdown/crepe@^7`（最新 minor），锁定 pnpm lock；升级跟随 minor，不做跨 major 自动跟进。

---

## 三、总体设计

### 3.1 组件关系

```
kb/KbMid.vue（唯一消费点，接口不变）
   │  :model-value / @change / @update:model-value
   ▼
components/Editor/EditorMilkdown.vue（新，对外契约与 EditorVditor 完全一致）
   │  onMounted 初始化 / onBeforeUnmount destroy()
   ▼
Crepe instance（@milkdown/crepe）
   ├── markdownUpdated → emit('update:modelValue') ──► kb.current.content + markDirty
   ├── ImageBlock.onUpload ─────────────────────────► api/upload/image
   ├── parserCtx/serializerCtx（插入/替换选区）       ◄── kb.pendingInsert（引用插入，watch）
   └── selection 事件 ──────────────────────────────► AI 浮动栏（复用现有 UI） ──► agentApi.writing
```

### 3.2 数据流时序

| 场景 | 流程 |
|------|------|
| 初始化 | KbMid 进入 editing → EditorMilkdown mounted → `new Crepe({ root, defaultValue: modelValue })` → `crepe.create()` |
| 用户编辑 | ProseMirror 事务 → `markdownUpdated(md)` → emit → kb store（等价现 Vditor input 回调，无 debounce，保持 markDirty 实时性） |
| 外部变更 | KbMid 不回写进行中的编辑器（与现状一致：仅挂载时取值）；挂载中切文档 = 销毁重建（组件随 `v-if` 生命周期） |
| 引用插入 | 编辑器 watch `kb.pendingInsert` → `insertMarkdown('[title](boke://doc/id)')` → `parserCtx` 解析 → `replaceSelection` |
| AI 替换 | 选区文本 → agentApi → 结果 MD → `parserCtx` → 事务 `replaceSelection`（替代现 DOM Range hack） |

---

## 四、功能对照与取舍

| 现有能力（EditorVditor.vue） | Milkdown 方案 | 状态 |
|---|---|---|
| IR 即时渲染编辑 | Crepe 默认（remark 树直渲） | ✅ 保留 |
| v-model 同步（internal hack） | `markdownUpdated` listener + emit | ✅ 升级 |
| AI 浮动栏 4 动作（润色/续写/翻译/纠错）+ 替换/插入 | UI 复用；数据层 parserCtx 事务 | ✅ 升级（D-4） |
| 引用检索插入 `boke://doc/` 链接 | `insertMarkdown()` + parserCtx；remark 原样保留任意 scheme | ✅ 保留 |
| `kb.pendingInsert` 消费 | 组件内 watch → expose 方法 | ✅ 保留 |
| 图片上传 `/api/upload/image` | Crepe ImageBlock `onUpload` 回调 | ✅ 保留 |
| 撤销/重做 | history 内建；自绘顶栏按钮调命令 | ✅ 保留 |
| 全屏 | 容器 class 切换（自绘顶栏按钮） | ✅ 保留 |
| 字数统计 | 顶栏读 `wordCount(modelValue)`（现状同源） | ✅ 保留 |
| 行号 gutter（源行↔渲染块锚定） | — | ⚠️ **砍掉**，P3 可选（D-3，需确认） |
| 三态主题（glass/liquid/solid + 暗色） | `--crepe-*` 变量映射 tokens | ✅ 保留（D-6） |
| 内置工具栏 12 项按钮 | Crepe slash 菜单 + markdown 输入规则 + 块手柄 + 自绘精简顶栏 | ✅ 等价替换 |
| i18n 中文 | Crepe 内置文案为英文；slash/菜单中文文案以 featureConfigs 自定义，不可配处接受英文 | ⚠️ 部分英文（见 R-3） |

---

## 五、技术设计要点

### 5.1 组件契约（与 EditorVditor 严格对齐）

```ts
// components/Editor/EditorMilkdown.vue
defineProps<{ modelValue: string }>()
const emit = defineEmits<{
  (e: 'change'): void                                  // 仅标记 dirty，KbMid 用
  (e: 'update:modelValue', md: string): void
}>()
defineExpose({
  insertMarkdown(md: string): void   // parserCtx 解析后 replaceSelection
  focus(): void
})
```

KbMid 侧切换（改动 2 行）：

```ts
// kb/KbMid.vue
const EDITOR_ENGINE = 'milkdown' as const   // 'vditor' 一行回退（D-5）
const EditorVditor = EDITOR_ENGINE === 'milkdown'
  ? defineAsyncComponent(() => import('@/components/Editor/EditorMilkdown.vue'))
  : defineAsyncComponent(() => import('@/components/Editor/EditorVditor.vue'))
```

### 5.2 实例化与同步

- `onMounted`：`new Crepe({ root: rootRef, defaultValue: props.modelValue, featureConfigs })` → `await crepe.create()`；`onBeforeUnmount`：`crepe.destroy()`
- `crepe.on(l => l.markdownUpdated((_, md) => { emit('update:modelValue', md); emit('change') }))`（listener 精确 API 名以 P0 实测为准）
- 防回环：无需 `internal` 标志——外部不再回写（§3.2 外部变更策略），从架构上消除现 P1 问题

### 5.3 AI 选区浮动栏

```ts
// 核心骨架（PoC 验证点 V-3）
const view = crepe.editor.action(ctx => ctx.get(editorViewCtx))
view.dom.addEventListener('selectionchange? /mouseup/keyup')   // 复合事件判定选区
// 非空选区 → view.coordsAtPos(from/to) 定位 → Teleport 渲染现有玻璃样式栏
// 执行动作：
const parser = ctx.get(parserCtx)
const frag = parser(resultMd)                                  // remark 解析 AI 产出
view.dispatch(view.state.tr.replaceSelection(frag).scrollIntoView())
```

- 动作定义（润色/续写/翻译/纠错）与 prompt 组装**原样迁用**现 EditorVditor 的 getPrompt 逻辑
- 续写 = 在光标后插入（`replaceSelection` 对空选区即插入），与现状语义一致

### 5.4 引用插入与 pendingInsert

- `watch(() => kb.pendingInsert, v => { if (v) { expose.insertMarkdown(v); kb.consumePendingInsert() } })`
- `boke://doc/` 链接：remark 对任意 scheme 的 href 原样保留；链接气泡（Crepe link-tooltip）可读不可编辑 scheme（可接受，引用链接不由手输产生）

### 5.5 图片上传

```ts
[Crepe.Feature.ImageBlock]: {
  onUpload: async (file: File) => {
    const res = await uploadApi.uploadImage(file)     // 复用现有 api/upload/image
    return res.url                                    // 相对路径，round-trip 用例 U-4 覆盖
  },
  inlineOnCustomizedViewOnly: true,                   // 保持行内 ![]() 语义与旧文档一致（V-4 验证）
}
```

### 5.6 主题与样式

- 引入 `@milkdown/crepe/theme/common`（或最小基线 css），**不引 nord/frame**
- 新建 `Editor/editorTheme.css`：在 `.editor-milkdown` 作用域内将 `--crepe-*` 变量映射到项目 tokens（P0 验证点 V-2 输出变量清单）；`html.dark` 覆盖暗色组
- ProseMirror contenteditable 基线样式对齐 `.md-doc`（字号/行高/代码块底色），删除现 633 行 app.css 中 vditor 覆盖块（P3）

### 5.7 斜杠菜单与精简顶栏

- slash 菜单：保留默认分组 + 新增「插入文档引用」动作（调 5.4 的 insertMarkdown 引导流程）
- 顶栏（自绘，复用现有玻璃样式）：撤销、重做、全屏、字数——共 4 项，替换原 12 按钮（高频操作 slash/快捷键覆盖）

### 5.8 全屏

- 容器 `.is-fs` class + `position:fixed` 全屏样式（现状同款思路），顶栏按钮切换，Esc 退出

---

## 六、数据兼容与验收用例

### 6.1 Round-trip 用例清单（P0 全过才进 P1）

| # | 用例 | 通过标准 |
|---|------|---------|
| U-1 | `[标题](boke://doc/3)` 引用链接 | 序列化输出与输入逐字节一致 |
| U-2 | GFM 表格（含对齐语法） | 结构保真，无列合并/丢失 |
| U-3 | 任务列表 `- [x]` | 勾选态保真 |
| U-4 | 行内图片相对路径 `![](assets/a.png)` | src 原样，不补域名不改写 |
| U-5 | 代码块（语言标记 + 空行 + 缩进） | info string 与内容保真 |
| U-6 | 三层嵌套列表（混合有序/无序） | 层级与序号保真 |
| U-7 | 现网真实文档抽样：记录 3 篇 + 收集 3 篇 | 读取→不改→序列化，diff 为空 |
| U-8 | 存量 Vditor 语法扫描：`[TOC]`、`$$`、内联 HTML 块 | 扫描数据目录并逐条给出处置（见 6.2） |
| U-9 | 粘贴富文本 HTML → MD | 产生合法 markdown，无样式内联残留 |
| U-10 | 中文长文（标题/锚点/换行 CRLF） | 渲染一致，无 CRLF 引入的结构异常 |

### 6.2 存量语法处置预案

- 扫描命令：对 `BOKE_DATA_ROOT` 下全部 `.md` 执行关键字 grep（`[TOC]`、`$$`、`<div` 等），P0 输出命中报告
- `[TOC]`：编辑器中显示为普通文本（读取端本就不渲染），接受
- `$$` 公式：显示为文本，与读取端一致（D-2），不处理
- 内联 HTML：remark 会解析 HTML 节点；若抽样发现高频 HTML 块，启用 `preset-commonmark` 的 html 节点透传并复测 U-7

---

## 七、开发计划

> 里程碑推进，无时间承诺；每阶段验收不过不进入下一阶段（D-5 保证可随时一行回退）。

### P0 —— PoC 验证（当前阶段）
- **产出**：`EditorMilkdown.vue` 骨架（仅 v-model + 主题）+ U-1~U-10 手动用例执行记录 + V-1~V-4 验证点结论 + 存量语法扫描报告
- **验证点**：V-1 markdownUpdated listener 精确 API；V-2 `--crepe-*` 变量清单；V-3 选区/事务 ctx 用法；V-4 `inlineOnCustomizedViewOnly` 行为
- **验收**：U-1~U-7 全过；U-8 处置预案落定
- **回滚**：未接线 KbMid，零影响

### P1 —— 基础替换
- **产出**：KbMid 接线（常量开关 D-5）+ 图片上传 + 主题变量映射 + 自绘顶栏（撤销/重做/全屏/字数）
- **验收**：手动回归 §四 表中「✅ 保留/升级」全部能力；`vue-tsc --noEmit` 0 错误；`vitest run` 全绿；dev 下离线（断网）编辑可用（P3 痛点消除验证）

### P2 —— 定制回归
- **产出**：AI 浮动栏（D-4）+ 引用插入/pendingInsert + slash 菜单「插入文档引用」
- **验收**：AI 4 动作替换/插入正确且带样式转义；引用插入后 U-1 复测；选区跨块（如标题+段落）替换不炸

### P3 —— 收尾清理
- **产出**：删 `EditorVditor.vue`、package.json 移除 `vditor`、app.css 删 vditor 覆盖块；D-3 若需行号，出 Decoration 方案独立小迭代
- **验收**：体积对账（§九）；全量回归一遍 U-1~U-10
- **文档**：本方案升 V1.0 定稿，work-log 记录完成摘要

---

## 八、风险与缓解

| # | 风险 | 等级 | 缓解 |
|---|------|------|------|
| R-1 | Crepe 某特性输出结构改变旧文档（如行内图被块化） | 高 | U-7/U-4 用例前置；`inlineOnCustomizedViewOnly` 配置；不过则该特性降级为 Kit 手拼 |
| R-2 | `--crepe-*` 变量无法完全映射三态主题 | 中 | P0 输出清单后再定映射粒度；兜底用局部 CSS 覆盖（现 vditor 同思路但范围更小） |
| R-3 | Crepe 部分文案无 i18n 配置口，残留英文 | 低 | featureConfigs 自定义可覆盖项；不可覆盖项接受英文（工具型 UI 可接受） |
| R-4 | remark 对存量 HTML 块的解析差异 | 中 | U-8 扫描先行；命中则启用 HTML 透传节点复测 |
| R-5 | 迁移期双编辑器依赖共存，dev 体积变大 | 低 | D-5 常量隔离，P3 立即移除；不影响产物（异步 import 按需加载） |
| R-6 | Crepe 上游 breaking change | 低 | 锁定 ^7 + lockfile；升级前跑 U-1~U-10 快速回归 |

---

## 九、依赖与体积预算

| 项 | 变化 | 估计（gzip） |
|----|------|-------------|
| `vditor` | P3 移除 | −1.0MB 以上（含内置 katex/highlight.js） |
| `@milkdown/crepe`（含 kit/prosemirror/CodeMirror） | 新增 | +0.3MB 级（PoC 实测为准） |
| katex | **不引入**（D-2） | 0 |
| 运行时 CDN 依赖 | i18n 等全部消除 | 离线可用达成 |

净收益以 P3 构建对账为准（`vite build --report` 前后对比记录入 work-log）。
