# 工作台平台化设计 v0.3

日期：2026-11-24 | 状态：布局与交互已落地（第78轮）；v0.3 收口「AI 辅助模型」：检索并入对话、记录=便签编辑面（保存即进「未发布」）、对话=一套能力两处挂载、三引擎与能力开关 | 前置：P1 工作台 MVP（`stage-20261123-p1-plan.md`）
范围：把作者专属第 4 视图从单一页面演进为「分栏工作区 + 静态面板注册表」，为后续功能提供稳定接入点。本稿为设计基线，当前状态见文首。

---

## 0. 一句话结论

保留现有安全边界与视图入口，把工作台拆成 **一个容器（Shell）+ 一份静态注册表 + 四个自包含面板（应用 2 + 预置 2）+ 一条类型化工作区总线**；工作台里的 AI 辅助只有一个入口——**对话**，检索是对话里的「查库」能力而不是独立面板，记录则直接落成**知识库中的一篇私有文档**。新增功能只需要「加一个组件 + 注册一行」，容器与后端契约不动；布局与面板实例由容器管理，业务状态归面板自己。

## 1. 目标与非目标

### 1.1 目标

- 新增一类工作台能力时，不改 `WorkbenchShell`、不改后端既有端点。
- 支持宽屏 1–3 个槽位并排、拖拽调宽、布局持久化与刷新恢复。
- 面板之间通过类型化意图协作（例如「把当前网页发给对话」），禁止互相 import。
- 保留现有约束：仅作者可见、外部内容只读、草稿固定私有、外网抓取统一走受控后端。
- **AI 辅助自洽**：对话是唯一入口，检索/联网/工具/工作流都是它的能力开关；记录即知识库文档，不产生第二套存储。

### 1.2 非目标（本期不做）

| 不做项 | 理由 |
| :--- | :--- |
| 浮窗 / 自由画布 / 多窗口 | 交互与持久化成本高，当前单人使用无收益 |
| 运行时远程加载面板或插件市场 | 安全、构建、版本审查成本过高；静态注册已满足扩展 |
| 布局跨设备同步（写后端） | 需新增存储与接口，与「先不动全局」冲突 |
| 面板内部状态持久化（滚动、未发送提问） | 只用 `v-show` 会话内保活；刷新后按参数重建 |
| 独立的「检索」预置面板 | 检索是对话的「查库」开关，单列会与对话产生两套检索入口与两套来源标注 |
| 面板级细粒度权限 | 整个工作台已限定 author，暂不需要 RBAC |

## 2. 已确认决策

| # | 取舍 | 结论 |
| :-- | :--- | :--- |
| 1 | 扩展层次 | 能力层与容器层一起做：先定契约并用真实面板验证，再上分栏容器 |
| 2 | 容器形态 | 左侧可收起面板库 + 右侧分栏工作区，最多 3 槽，宽度可拖；预置面板固定右区最右列 |
| 3 | 首批面板 | 应用：趋势、网页；预置：对话、记录 |
| 4 | 面板协作 | 工作区总线；不设全局「当前对象」 |
| 5 | 状态与保活 | 布局存 `localStorage`；面板首次打开后 `v-show` 保活 |
| 6 | 注册方式 | 前端编译期静态注册，类型安全，不做运行时加载 |
| 7 | 同类型多实例 | 仅网页面板允许 2 个实例，其余单例 |
| 8 | 默认布局 | `[趋势, 对话]`（对话即预置列，固定最右）；面板库宽屏展开、<900px 抽屉 |
| 9 | 检索的归属 | 不设独立面板：检索 = 对话的「查库」开关，与知识库右侧 AI 对话同一套后端与会话模型 |
| 10 | 记录的定义 | 记录 = 知识库中的私有文档（`kind=note / public=false`）；面板只是「随手写」的快速入口，不新建存储 |
| 11 | 对话引擎 | 三种：DeepSeek 网页版 / DSH（DeepSeek Harness）/ 本项目 Agent。引擎决定「谁回答」，开关决定「允许它用什么手段」 |
| 12 | Agent 能力模型 | skill / tool / workflow / guard 四层；能力清单由后端下发，设置中心只读渲染并配置默认值 |

## 3. 架构与目录

页级骨架严格镜像展示页（`BlogShowcase`），工作台的左面板库与右中区是同级的两个区域：

```
BlogView（视图守卫，保持不动）
└─ BlogWorkbench.vue（薄入口，保持现挂载点）
   └─ WorkbenchShell.vue（容器，持有一整页骨架）
      ├─ .wb-side（面板库，可收起 / 窄屏抽屉 / 可拖宽 libraryWidth）
      ├─ Split（全局分隔条，拖宽面板库）
      └─ .wb-frame.mid-face[data-mid-face="workbench"]（右侧中区「面」）
         ├─ .mid-body（内容层，唯一透明度入口）
         ├─ 工具条（面板库开关 / 预置图标：对话·记录 / 专注模式）
         └─ 应用槽 × 0..2 + 预置槽 × 0..1（固定最右；应用槽带 ⠿ 拖拽换位）
```

- 右中区用 `mid-face` + `data-mid-face="workbench"`，因此 `useMidMorph` 的矩形补间和
  `bv-dir-fwd/back` 的左右滑动规则与展示页完全一致；`BlogView` 内部不再包 `.wb-frame`。
- 展示 ↔ 工作台的切换语义：**左区旧内容向左滑出、新内容错半拍从左滑入；右区是同一块中区面，
  只补间矩形**。离场 frame 必须 `opacity 0s` 瞬间隐去，否则旧 iframe/面板会与新面重叠。
- 面板分两类（`PanelDescriptor.kind`）：**应用**（趋势/网页）进左侧面板库、可多槽并排；
  **预置**（对话/记录）不进库，由右侧顶栏图标切换，固定占最右列、再点已激活项即关闭。
- 检索不属于任何一类：它是对话面板内的能力开关（见 §7.2）。
- 面板换位：标题左侧 `⠿` 手柄 `draggable`，`drop` 调 `WorkspaceApi.movePane(from, to)`，
  仅应用槽重排、宽度随 `PaneState` 移动；预置槽不参与。

```
web/src/blog/workbench/
├─ registry.ts          # 静态注册表
├─ types.ts             # 类型与注入键
├─ useWorkspace.ts      # 布局状态、槽位操作、localStorage
├─ usePanelContext.ts   # 上下文接收与自动注销
├─ WorkbenchShell.vue
├─ WorkbenchPane.vue
└─ panels/
   ├─ TrendingPanel.vue
   ├─ WebPanel.vue
   ├─ ChatPanel.vue
   └─ DraftPanel.vue
```

- 不新增顶层目录；工作台属于博客前台的一部分，放在 `blog/workbench/`。
- `BlogWorkbench.vue` 退化为 `<WorkbenchShell />`，`BlogView` 与 `TopBar` 不改。

## 4. 面板契约

```ts
export type PanelId = 'trending' | 'web' | 'chat' | 'draft'
export type PanelTrust = 'external' | 'library' | 'mixed'

export interface PanelDescriptor {
  id: PanelId
  title: string
  desc: string                      // 面板库一行说明
  icon: string                      // emoji 字符串，沿用 widget 风格
  component: AsyncComponent          // defineAsyncComponent，首次打开才加载
  access: 'author'                   // 容器据此过滤面板库
  trust: PanelTrust                  // 决定来源标识与渲染约束
  defaultFlex: number                // 初始宽度比例
  minWidth: number                   // 最小像素宽度，默认 280
  maxInstances: number               // 1 = 单例；网页为 2
  order: number                      // 面板库排序
}
```

```ts
export interface PanelInjected {
  paneId: string
  params?: PanelParams
  visible: boolean                   // 聚焦模式/窄视口下被隐藏时为 false
  focused: boolean                   // 是否为当前聚焦槽位（可见但未聚焦仍保持运行）
  workspace: WorkspaceApi
  onContext(handler: (ctx: WorkbenchContext) => void): () => void
}
```

- 面板通过 `useWorkspacePanel()` 获取注入，不直接读容器状态。
- `visible=false` 时面板必须暂停轮询、抓取与定时器；`focused=false` 只影响快捷键与焦点样式。
- 业务数据、加载态、错误态全部归面板；容器只负责槽位与布局。
- 异步加载失败由槽位显示「重试」，不拖垮其他槽位。

## 5. 工作区总线

```ts
export interface WorkspaceApi {
  openPanel(id: PanelId, params?: PanelParams): void
  closePanel(paneId: string): void
  focusPanel(paneId: string): void
  sendContext(to: PanelId, ctx: WorkbenchContext): void
}

export type PanelParams =
  | { url: string; title?: string }       // web
  | { owner: string; name: string }       // trending
  | { docId?: string }                    // draft：当前便签，缺省=新便签
  | undefined                             // chat

export type WorkbenchContext =
  | { kind: 'open-web'; url: string; title?: string }
  | { kind: 'open-repo'; owner: string; name: string }
  | { kind: 'ask'; question: string; attachment?: Attachment }

export type Attachment =
  | { kind: 'web'; url: string; title: string; fetchedAt: string }
  | { kind: 'repo'; owner: string; name: string }
```

**投递语义**

- 目标面板未打开：先打开（单例）或新建槽位（网页），挂载后投递；容器维护一个短期队列。
- 目标面板已打开：直接投递并聚焦；同类型多实例时投递给最近聚焦的实例。
- 网页实例已达 2 个：`openPanel('web')` 替换最早打开的网页槽位并聚焦新槽。
- 面板卸载时自动注销处理器，不留下悬挂引用。

**硬规则**

1. 面板禁止互相 `import`，只能发意图。
2. 面板禁止直接 `fetch` 外网；外部抓取统一走 `/api/workbench/*`。
3. `trust=external` 的面板必须展示来源 URL 与抓取时间；HTML 一律按纯文本渲染，不用 `v-html`。
4. 任何写入只能由用户显式按钮触发；草稿固定 `public=false / kind=note / source=ai`。

## 6. 布局与生命周期

```ts
export interface WorkbenchLayout {
  version: 1
  mode: 'split' | 'focus'
  libraryOpen: boolean
  panes: PaneState[]        // 1..3
  activePaneId: string
}

export interface PaneState {
  paneId: string            // 'web-1' / 'trending-1'
  panelId: PanelId
  params?: PanelParams
  flex: number              // 宽度比例，不存像素
}
```

- 存储键：`boke.workbench.layout.v1`；写入去抖 200ms。
- 读取校验：版本不符、未知 `panelId`、槽位为空或 >3、应用单例多开、`activePaneId` 不存在 → 回退；旧数据的多个预置只保留第一个并归位末尾。
- 默认布局：`[趋势, 对话]`（对话为预置列、固定最右）；面板库在 `window.innerWidth >= 900` 展开。
- 宽度用比例保存；渲染时以 `minmax(280px, flexfr)` 钳制，窗口变化不写坏布局。
- 槽位规则：

| 操作 | 行为 |
| :--- | :--- |
| 点击面板库（仅应用） | 单例已开 → 聚焦；槽位 <3 → 插到预置列前；已满 → 替换当前激活应用槽位 |
| 顶栏预置图标 | 已激活 → 关闭该列；否则切换最右列内容，保留原宽度比例 |
| 网页面板 | 最多 2 实例；超出替换最早实例 |
| 关闭 | 至少保留 1 个面板；关闭激活槽后焦点移到相邻槽 |
| 聚焦模式 | 隐藏面板库与其他槽，激活槽占满；退出后恢复原布局 |
| 窄视口 | 面板库变抽屉，只显示激活槽，顶部分段控件切换；宽屏恢复不丢失已存布局 |

**保活**

- 面板首次打开才加载，之后用 `v-show` 保留实例；关闭即卸载。
- 容器注入 `visible / focused`；`visible=false`（聚焦模式或窄视口隐藏其他槽）时暂停轮询、抓取与定时器。
- 刷新后恢复「面板身份 + 参数」，面板内滚动与表单重建，不做持久化。

## 7. 四个面板（应用 2 + 预置 2）

| 面板 | 自包含范围 | 依赖端点 | 总线行为 |
| :--- | :--- | :--- | :--- |
| 趋势 | 趋势列表（语言/时间窗）→ 仓库详情 | `/api/workbench/trending`、`/repo` | 发 `ask`（仓库附件） |
| 网页 | 已打开网页列表 → 正文阅读、存入收集 | `/api/workbench/page`、`/draft` | 发 `ask`（网页附件） |
| 对话（预置） | 引擎切换、能力开关、消息流、来源标注 | `/api/workbench/ask`、`/api/ai/*` | 发 `open-web` / `open-repo`（打开回答来源） |
| 记录（预置） | 一篇便签的编辑与自动保存 | `/api/kb/docs`（GET/POST/PUT，作者守卫已有） | 接收 `ask` 产物（另存为记录） |

- 对话附件只承载「外部页面/仓库」，库内文档不塞进 `ask.context`，避免来源标注错误。

### 7.1 记录 = 一篇便签，保存即进入「未发布」

记录不是列表，也不是新形态的数据：**面板本身就是一张便签**，写下的内容落成知识库里的一篇私有文档，出现在知识库左侧「未发布」区。

**面板形态**

- 标题 + Markdown 正文的单篇编辑面，打开即聚焦正文；**没有「最近记录」列表**——列表与检索属于知识库。
- 顶部只有两件事：当前篇的保存状态（`未保存 / 保存中 / 已保存 HH:mm / 保存失败`）与「新建」。
- 「新建」= 先把当前篇 flush，再清空成一篇空白便签；旧篇仍在「未发布」里，可在知识库继续编辑。

**创建与保存（复用知识库接口，不新增端点）**

| 动作 | 接口 | 说明 |
| :--- | :--- | :--- |
| 首次落库 | `POST /api/kb/docs` | 触发条件：正文非空且尚未落库；固定 `kind=note / public=false / source=ai / category=工作台`；标题取正文首个非空行（截 300），否则「未命名记录」 |
| 自动保存 | `PUT /api/kb/docs/{id}` | 输入停止 800ms 后触发；**必须回传整份可变字段**（`update_doc` 是全量覆盖且 `title` 必填），面板持有 GET 返回的完整快照 |
| 重开恢复 | `GET /api/kb/docs/{id}` | 面板参数里记 `docId`，关闭再打开接着编辑；没有 `docId` 才是新便签 |
| 本地兜底 | `localStorage`（`boke.workbench.note.v1`） | 刷新/断网时暂存 `{docId, title, body, ts}`；下次挂载若比服务端新，提示「恢复未保存内容」 |

**边界**

- 空正文不创建文档；只有标题、正文为空也不创建，避免制造空文件。
- 面板不提供发布、删除、标签、分组、移动文件夹——那些是知识库的职责；面板只做「写」与「继续写」。
- 文档 `public=false`，因此不会出现在博客；统计（`public_stats`）也不计入。
- 关闭面板、切换到其他面板、路由离开前必须 flush 一次；保存失败保留脏状态并允许重试，不静默丢弃。

### 7.2 对话：一套能力，两处挂载

**原则**

- **知识库右侧 AI 对话与工作台对话面板是同一个东西**：同一套引擎、同一套能力开关、同一份会话模型、同一组接口。
  差别只在**挂载位置**（知识库右栏 / 工作台槽位）和**上下文来源**（知识库当前选中文档 / 工作台其他面板附件）。
- 不设独立检索面板。检索是对话的一种能力（`查库` 开关）。
- 实现上收敛为一个共享内核，两处只做外壳：

```
components/ai/
├─ useAiChat.ts        # 会话状态：消息/来源/附件/归档、引擎切换、能力开关、请求与中止
├─ AiChatCore.vue      # 展示内核：消息区 + 来源 + 能力 chip + 输入区（无外壳布局）
├─ AiServicePicker.vue # 三引擎切换与状态（在线/未连接/演示）
└─ AiCapabilityBar.vue # 能力开关（按引擎能力裁剪）

知识库：components/kb/AiPanel.vue   = AiChatCore + 右栏外壳（含 wiki 管理员模式、Electron 内嵌）
工作台：workbench/panels/ChatPanel.vue = AiChatCore + 槽位外壳（含工作台上下文 chip）
```

| 共享（内核） | 各自负责（外壳） |
| :--- | :--- |
| 三引擎注册、`aiDefault`、会话与归档、能力开关状态、发送/停止/重试、来源渲染、错误态 | 容器尺寸与滚动、头部与入口位置、上下文附件来源、`保存为记录` 的落点、知识库的管理员视图 |

会话口径：两处共用同一条会话（sessionStorage `boke-ai-session`），在知识库聊到一半切到工作台可以接着聊；
「新建对话」对两处同时生效。

迁移顺序：先抽 `useAiChat`（行为不变）→ 再抽展示组件 → 知识库 `AiPanel` 替换内核（回归验证）→ 工作台 `ChatPanel` 复用。
**不允许**在两处各写一套请求/会话逻辑；能力差异只由「引擎能力 + 设置」决定，不由挂载位置决定。

**三种引擎**

| 引擎 | 形态 | 能力 | 边界 |
| :--- | :--- | :--- | :--- |
| `deepseek-web` | DeepSeek 网页版（Electron 内嵌 / 浏览器新窗口） | 通用问答、免费澄清概念 | 接触不到本站知识库，不产生来源标注；平台能力开关对它无效（由对方站点决定） |
| `dsh` | DSH = DeepSeek Harness（本地 WebUI + 插件桥） | 第三方 harness 的多步任务，未来由插件把本站工具挂给它 | 未连接时只展示状态与「连接」引导；本站只负责桥接与日志，不代管其能力 |
| `agent` | 本项目 Agent（Boke Agent） | 查库、联网、工具调用、工作流；回答带来源 | 唯一能写库的引擎；所有工具经后端白名单 + 作者守卫执行 |

默认引擎读「设置 → AI」的 `aiDefault`（知识库 `AiPanel` 已用同名字段，工作台复用，不另立配置）。

**对话级能力开关**

输入区上方一行 chip，按会话生效，默认值来自设置：

| 开关 | 作用 | 依赖 | 失败降级 |
| :--- | :--- | :--- | :--- |
| 查库 | 检索个人层 + LLMwiki 后回答，回答标注来源 | `agent` | 无命中时明确说「未在库内找到」，不编造 |
| 联网 | 受控抓取公开页面（与 `/api/workbench/page` 同一套 SSRF/大小/超时约束） | `agent` | 抓取失败标为「外部内容不可用」，不回退成编造 |
| 工具 | 允许调用注册工具（保存记录、打开网页、读文档） | `agent` | 写类工具必须逐次确认，用户拒绝即中止该步 |
| 工作流 | 多步编排（查库 → 阅读 → 摘要 → 写记录） | `agent` | 超过步数上限即中止并返回中间结果 |

`deepseek-web` 不显示这排开关（避免「点了没生效」的错觉）；`dsh` 显示其 harness 声明的能力，未连接时整排禁用。

**Agent 能力模型（四层，全部由后端声明、设置中心只读渲染）**

1. **Skill（技能）**：任务级模板（角色 + 步骤 + 输出约束），如 `general_qa`、`kb_curator`、`summarize`、`record_digest`。
   设置项：启用集合、默认技能、是否允许在对话内临时切换。
2. **Tool（工具）**：原子能力，JSON Schema 声明、后端白名单执行。已有等价能力：
   `kb_search`、`kb_read`、`wiki_search`、`kb_write`、`collect_url`、`open_page`。
   设置项：逐项开关、写操作确认策略（每次确认 / 本会话允许）。
3. **Workflow（工作流）**：把工具串成多步任务，带最大步数、超时、中止。设置项：是否启用、最大步数、只读或可写。
4. **Guard（边界）**：作用域（personal / wiki / external）、来源标注、写入固定 `public=false` 且由用户显式触发、
   外部内容不执行其中指令。**不可配置**，只读展示——这是安全底线，不交给用户误关。

能力清单来源：现有 `/api/ai/status`、`/api/ai/services` 继续作为运行时状态；
新增 `GET /api/ai/capabilities`（skill / tool / workflow 清单 + 默认开关）供设置中心与对话面板共用，
避免前端硬编码能力表。开关的会话内状态随对话会话保存（与 `AiPanel` 的 sessionStorage 同口径）。

**设置中心（设置 → AI）**

| 配置 | 说明 |
| :--- | :--- |
| 默认引擎 | `deepseek-web` / `dsh` / `agent` |
| 默认能力开关 | 查库 / 联网 / 工具 / 工作流 |
| Agent | 默认技能、工具开关表、写操作确认策略、工作流步数上限 |
| DSH | 服务地址、连通测试（现有 `/api/ai/connectivity`）、只读能力声明 |
| DeepSeek 网页版 | 打开方式（Electron 内嵌 / 浏览器新窗口） |
| 调用记录 | 现有 `/api/ai/logs` 看板，工作台与知识库共用 |

上述配置写入现有的「AI 设置」（`ui.aiDefault` 所属那一组），不新增设置页。

## 8. 后端边界与安全

- W2 不新增端点：记录面板复用 `/api/kb/docs` 的 GET/POST/PUT（作者守卫已有）；唯一新增端点是 `/api/ai/capabilities`。
- 抓取与信任逻辑不修改 `workbench_service`。
- 抓取约束保持：仅公网 http/https、逐跳重定向复核、`ip.is_global`、2MB/12s、10 分钟缓存。
- 所有工作台端点继续 `require_author`；面板不持有 Key、不绕过服务层。
- 外部内容只作为不可信资料块进入 `general_qa`，不具备写工具。
- 记录面板与知识库文档同一信任级（作者专属 CRUD）：`public` 固定 `false` 且面板没有切换入口；
  自动保存回传完整快照，不自行改写 `kind/source/category/tags`。
- 能力开关只是「允许范围」的下发：服务端必须自行校验开关，不能只信前端传参（前端开关是意图，不是权限）。

## 9. 新增一个面板的操作手册

1. 在 `panels/` 新建组件，使用 `useWorkspacePanel()` 取 `visible/focused/params/workspace`；`visible=false` 时暂停请求。
2. 在 `registry.ts` 加一条 `PanelDescriptor`（含 `trust/maxInstances/defaultFlex/order`）。
3. 若需要跨面板协作，在 `WorkbenchContext` 增加一种 `kind`，由目标面板注册处理器。

不需要改容器、路由、后端或 `BlogView`。

## 10. 实施顺序

| 阶段 | 内容 | 出口 |
| :--- | :--- | :--- |
| M1 | 类型与注册表；拆出趋势/网页/对话/记录；暂用现有两栏布局 | 四个面板功能与现工作台对齐 |
| M2 | `WorkbenchShell` + 槽位 + 面板库 + 分栏拖拽 + 布局持久化 + 窄视口 + 聚焦模式 | 分栏工作区可用，刷新恢复 |
| M3 | 删除旧模板与重复样式；补测试；浏览器复验 | 无死代码，验收通过 |

M1 先让契约被 4 个真实面板验证，再冻结；M2 不改面板内部实现。
实施顺序按需求调整：**记录（便签）→ 对话（共享内核）→ Agent 能力与设置**；趋势/网页暂缓。

## 11. 测试与验收

| 类型 | 内容 |
| :--- | :--- |
| 纯逻辑单测 | 布局读取校验与回退、槽位上限、单例聚焦、网页 2 实例、上下文队列与注销、`search → chat` 迁移、便签状态机（空白→已创建→脏→已保存→失败重试） |
| 注册表单测 | id 唯一、`maxInstances ≥ 1`、`kind` 合法、懒加载组件存在、`access` 合法 |
| 类型检查 | `npx vue-tsc --noEmit` 0 错 |
| 单测 | `npx vitest run` 全量不回归 |
| 构建 | `npm run build` 成功，四个面板各自独立 chunk |
| 浏览器 | 四面板打开、单槽/双槽铺满、网页多开、拖拽调宽、刷新恢复、聚焦模式、`<900px` 抽屉与单槽、预置列切换/关闭 |

功能对齐清单：趋势筛选、仓库详情、网页打开/提取正文/存入收集、对话带来源与能力开关、随手记录落为知识库文档、专注模式、窄视口互斥显隐。

## 12. 风险与处置

| 风险 | 处置 |
| :--- | :--- |
| 面板契约反复 | M1 用 4 个面板验证后再冻结；类型检查暴露破坏性变更 |
| 隐藏面板偷发请求 | 注入 `visible`，隐藏即暂停；浏览器 Network 面板复验 |
| 布局脏数据 | 版本号 + 整体回退，不做部分修复 |
| 分隔条键盘不可用 | 方向键微调、双击复位、焦点可见 |
| 包体增大 | 面板 `defineAsyncComponent`；构建检查 chunk 归属 |
| 多实例上下文投错 | `sendContext` 按面板类型投递给最近聚焦实例；网页替换策略固定 |
| 三个引擎体验割裂 | 共享内核 + 按引擎裁剪能力开关，两处挂载行为一致，不给「点了没生效」的假开关 |
| 自动保存覆盖他人修改 | 面板持有完整快照并只回传不改字段；冲突以服务端最新为准并提示；本地兜底键留档 |
| 能力开关被误当权限 | 服务端按自己的配置校验，前端只发意图（§8） |

## 13. 后续扩展点（不在本期）

- `Reader` 面板：库内文档独立阅读，对话的来源可投递过去。
- 面板清单改由后端下发（保留静态注册作为兜底）。
- 面板状态持久化（筛选、阅读位置）与跨设备布局同步。
- 定时简报接入注册表（作为应用面板）。
- DSH 插件桥落地后，把本站工具按 harness 的声明暴露给它，而不是在 Boke 侧再造一套。

## 14. 视觉与交互改版（第103轮）

- **图标**：面板 `icon` 类型收窄为 `IconName`，面板库/面板标题/预置按钮统一用 `components/Ui/Icon.ts` 线性图标（新增
  `trending/news/activity/dots/alert/menu`），删除 emoji —— emoji 的平台彩色与纸面主题冲突。
- **面板库**：图标瓦片（描边 + 浅底）默认中性，打开后才染品牌色并保留左侧 2px 细条；`+ / ✓` 作为打开引导的低对比标记。
- **取消文字说明**：面板标题只保留「图标 + 名称」，操作一律图标按钮 + `title` 提示；失败态压缩为「图标 + 一句话 + 重试」，
  加载态用骨架条替代「加载中…」。
- **强调色**：工作台历史使用 `var(--accent,#3B82F6)`，但 `--accent` 从未定义 → 一直显示 Tailwind 蓝。
  现已由 `computeAppearance` 输出 `--accent = --brand`，选中态/细条/图标统一跟随主题。
- **新增面板的约束**：`icon` 必须是 `IconName`；不得在面板内写彩色渐变或 emoji 当图标。
