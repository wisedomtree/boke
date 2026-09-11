# AI 内嵌 + 设置全链路接线 · 规划（V2.0，待确认）

> 状态：**待用户审阅确认**（`V2.0-draft`） | 日期：2026-09-02
> 本文档回答用户本轮 5 点需求，并给出实现前的详细规划。**确认后分** **`A/B/C`** **三批实施**。

***

## 1. 需求复述（用户原话要点）

1. DeepSeek 官网要**直接显示在应用页面里**（不用切浏览器网页，方便随时使用）。
2. 去掉「AI 对话按钮所在的那一栏」，仅保留左侧按钮；按钮里的「切换服务」改成三个选项（三服务），当前在用服务的按钮标绿点。
3. 设置内容还有缺失：知识编译补 **Schema**；检索与生成要能看清**完整过程**（切分策略、词向量模型、query 预处理、增强检索、后处理等）。
4. **Api 设置 → 改为 AI 设置**，内分三大块：**BokeAgent / DeepSeek官网 / DeepSeek Harness**。

   - BokeAgent：可设置的较多（API 设置、工具、skill、Temperature 等）。

   - DeepSeek官网：连通性 + **本轮做扫码登录打通**。

   - DeepSeek Harness：连通性；未来开发插件让两者联通（后续迭代）。
5. 先梳理清楚逻辑，**详细规划后再行动**（本条即本文档的由来）。

***

## 2. 现状逻辑梳理（已核对源码）

### 2.1 运行形态（关键约束）

- 仓库 = `web/`（Vue3+Vite SPA）+ `server/`（FastAPI）。**无 Electron 壳**。

- `web/package.json`：vue/vite/pinia/router/vditor，无 electron。

- 后果：**纯浏览器 SPA 内嵌** **`chat.deepseek.com`** **会被 Cloudflare 拦截**（`X-Frame-Options` / 挑战页），无法交互式内嵌 + 扫码。这是本轮最大的架构分叉点。

### 2.2 AI 对话现有两面

| 面    | 文件                    | 说明                                                                                    |
| ---- | --------------------- | ------------------------------------------------------------------------------------- |
| 记录侧  | `web/.../AiPanel.vue` | 挂右栏「AI对话」Tab；头部 `ai-head`（功能按钮+服务名+新建对话）；服务 `boke/dsh/deepseek-web`；会话 sessionStorage |
| 知识库侧 | `web/.../AiAdmin.vue` | `group==='wiki'` 时替代展示：整理日志 + RAG 对话                                                  |

- 右栏 Tab（`KbRight.vue`）：目录 / AI 对话 / 推荐。

- 记录侧目前 `boke`（本地 RAG 中输入框）→ `dsh`（未连接占位）→ `deepseek-web`（**引导式打开按钮**，因 iframe 被拦）。

### 2.3 设置现状

- 侧边栏 6 项：个性化 / 账号 / API 配置 / 检索与生成 / 知识编译 / 博客配置（`SettingsNav.vue`/`SettingsPanel.vue`/`SettingsPreview.vue`）。

- 后端可持久化配置**仅 3 个**：`retrieval_mode / top_k / agent_allow_write`（`server/app/routers/settings.py` → `runtime_settings.py`，存 `settings.json`）。

- 后端能力：skills 4 个（general\_qa / wiki\_maintain / summarize / writing）；tools 8 个；`langgraph_agent.create_agent` **未暴露 temperature**；切分/向量模型多处写死未配置化；`llm_adapter` 提供 embedding 接口但模型名来自 `config.settings`。

***

## 3. 核心架构决策（需确认）

### ADR-1：引入 Electron 壳以支持「官网内嵌 + 扫码登录」

- **背景**：纯 Web 无法内嵌 Cloudflare 保护的官网并要求交互式登录。

- **方案**：新增一个 Electron 壳（`electron/` 目录），加载已构建的 `web/dist` 与本地后端；在右栏 AI 区域放一个 **BrowserView**（视图层，非 `<iframe>`，拥有真实 Chromium 上下文），承载 `chat.deepseek.com`。

  - 真实浏览器上下文可跑 Cloudflare 挑战、完成扫码登录。

  - 与既有架构解耦：博客/知识库仍走原 SPA；仅「DeepSeek 内嵌视图」叠加在右栏。

- **开发工作流**：`npm run dev` 并行（后端 uvicorn + vite + electron），Expose 端口 `5173`。

- **取舍**：引入桌面壳（无浏览器地址差异、登录态更可靠）；代价是新增 Electron 依赖与打包配置。符合 `system-architecture_v1.0` 第 4.6 节预留的「可选 Electron 壳」方向。

- **替代（若不想现在上 Electron）**：本轮 DeepSeek 官网退回到「新窗口内嵌占位引导」，但无法真正扫码，故不满足 Req1/Req4（本轮结论：**上 Electron，扫码打通**）。

### ADR-2：API 设置 → AI 设置（三块竖切）

- 侧边栏 `api` 项改名 `AI 设置`，面板内用三个子 Tab：**Boke Agent / DeepSeek 官网 / DeepSeek Harness**（`aizone` 字段区分）。

- 原「API Key 列表」并入 Boke Agent 区（作为其「API 设置」）。

### ADR-3：检索与生成「全流程」可视化 + 配置化

- 在「检索与生成」页顶部放一条**流水线示意图**：`切分 → 向量化 → query预处理(改写/意图) → 检索(模式/TopK) → 增强/兜底(置信度/HyDE) → 后处理(引用/风格)`，每段可点展开、显示对应配置项（即改即生效或标注接线状态）。

- 将 cankao 的配置尽量落成真实后端配置，写死的告示「扩展位」。

### ADR-4：BokeAgent 全链路配置（本轮接线）

新增/落地项（后端 `runtime_settings` 扩充 + `settings.json` 持久化）：

| 配置             | 后端接线                                                                    | 说明                            |
| -------------- | ----------------------------------------------------------------------- | ----------------------------- |
| Temperature    | `create_agent(model=ChatOpenAI(..., temperature=settings.temperature))` | 新增 `temperature` 键            |
| 模型/baseUrl/key | 复用现有 **API Key 列表**(作者层 localStorage) → 后端 `config` 归并读取                | 打通开关                          |
| 工具开关           | `tools.ALL_TOOLS` 筛子集（`resolve_tools`）按启停裁剪                             | 覆盖 general\_qa/wiki\_maintain |
| Skill 选择       | `skills.SKILLS` 增默认 skill 配置 + 对话侧 skill 跟随                             | 记录侧 `general_qa` 默认，可换        |
| 切片参数           | `chunk_size / chunk_overlap` 新增键，`ingest` 分块读取                          | 见效                            |
| 向量模型           | `embedding_model` 新增键，`llm_adapter` 读取                                  | 见效                            |
| Schema         | `schema` 新增键（摘要长度/标签/关联规则），`wiki_ops` 读取                                | 见效                            |

### ADR-5：DeepSeek Harness（连通性 + 未来插件）

- 本轮：连通性检测（Ping `aiHarnessUrl`）+ 连接状态展示；`dsh` 服务在线时代入对话（保持现有 connector 占位）。

- **未来**（不在本轮）：DSH 插件桥（Electron 下可直接承载 harness 本地 WebUI 进 BrowserView）。

***

## 4. 分批复核

### 批 A — 设置与后端接线（先落地，纯 Web 即可验证）

1. `runtime_settings` 扩充 `_KEYS`：`temperature, chunk_size, chunk_overlap, embedding_model, schema`；`settings.py` 的 `AgentSettings` 与 PUT 扩展。
2. `langgraph_agent` 注入 `temperature`；`wiki_ops`/ingest 读切片与 Schema；`llm_adapter` 读 `embedding_model`。
3. 前端 `ui.ts`：`SettingsTab` 移除 `api`，新增 `ai`；状态增 `aiZone`（boke/website/harness）、`aiTemperature`、`aiChunkSize/Overlap`、`aiEmbedModel`、`aiSchema`、工具启停、skill 默认。
4. `SettingsNav`：`api` → `AI 设置`。
5. `SettingsPanel`：`AI 设置` 面板三子块；`检索与生成` 加全流程流水线可视化；`知识编译` 补 Schema 与切片配置。
6. `SettingsPreview`：镜像三子块与流水线。
7. 前端 `api/settings.ts`：扩 PUT 载荷。

### 批 B — AI 交互与内嵌视图重构

1. `AiPanel`：去掉 `ai-head` 整栏——仅保留左上**功能按钮**（logo+箭头）；弹出菜单直接平铺「三个服务（在用标绿点）+ 新建对话 + 历史对话」。
2. `KbRight`：配合做「AI 对话」舱位引入内嵌视图宿主（BokeAgent 聊 / DeepSeek 官网 webview / Harness 连接态）；目录/推荐仍可切换。
3. 会话历史仍走 `sessionStorage`（现有机制复用）。

### 批 C — Electron 壳 + 官网内嵌 + 扫码

1. `electron/`：main + preload；开发脚本（并发起后端+vite+electron）；打包基础配置。
2. BrowserView 承载 `chat.deepseek.com`，挂在右栏「AI 对话 → DeepSeek 官网」服务舱；真实上下文过 Cloudflare。
3. 扫码登录：在 BrowserView 内完成官网扫码；登录态留在 Electron session（partition）；提供「允许/清理登录态」。

***

## 5. 风险与边界

- **Electron 首次引入**：工作量与稳定性风险偏高；若打包/环境受阻，批 C 可独立延后，不影响批 A/B。

- **扫码登录**：依赖官网页面结构与 Cloudflare 行为，属外部不可控；本文档承诺「打通其交互可用」，不做逆向/绕过。

- **切分/Schema 全链路生效**：需 `ingest`/`wiki_ops` 同步改动，本轮纳入批 A；若发现与现有增量缓存冲突，先做「保存生效 + 提示需重编译」。

- **本次不承诺**：DSH 插件（未来）、HyDE/重排序真实模型（标注扩展位）、自动沉淀（cankao ⑧）。

***

## 6. 验收标准（确认后据此自检）

- 批 A：AI 设置三块可配置并保存；Temperature 生效；检索与生成流水线可视化可见；Schema/切片/向量模型可改。

- 批 B：记录侧 AI 无头部整栏、仅左按钮；弹出即三服务直选+绿点；切换/历史如常。

- 批 C：Electron 内 DeepSeek 官网内嵌可交互、可扫码登录；登录态可清理。

- 全量 `vue-tsc --noEmit` + `vite build` 通过；后端模块导入正常。

***

## 7. 请求确认

请确认以下要点后，我按 批 A→B→C 顺序实施：

1. **上 Electron 壳**以达成「官网内嵌+扫码」（ADR-1）？若不是，批 C 降级为「引导式+占位」。
2. **AI 设置三块**（BokeAgent/官网/Harness）结构是否 OK（ADR-2）？
3. **检索与生成流水线可视化 + 全链路接线**范围是否认可（ADR-3/4）？Schema/切片/向量模型本轮实际接通。
4. 是否按 批 A→B→C 分批推进（批 C 可独立延后）？

