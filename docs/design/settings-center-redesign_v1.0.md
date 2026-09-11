# 设置中心全面重设计 v1.4

> 日期：2026-09-06　性质：正式设计（需求已对齐 + 三轮新手体验补充）　范围：`web/` 设置 UI + `server/` 设置/账号/AI/检索/编译接口 + `electron/` IPC
> 原则：**灵活性 · 知情权 · 系统性**
> 前置文档：`docs/process/review-20260906-project-full.md`、`docs/design/ai-embed-ai-settings-plan_v2.0.md`
> v1.1 变更：新增第 13 章「新手体验补充设计（N1–N8）」；API Key 列表接入后端（§5.2.2/§7.2/§12）；设置项生效条件标注体系（§13.2）
> v1.2 变更：新增第 14 章「新手视角功能与展示补充（N9–N16）」——全局 ⌘K 接线、知识库顶栏搜索接线、删除二次确认、编辑器 Ctrl+S/离开守卫、boke:// 内部链接跳转、CLI 密码重置、博客/关于空态 CTA
> v1.3 变更：新增第 15 章「第二轮新手视角补充（N17–N24）」——后端连接状态点、401 会话失效拦截、数据位置透明化、快捷键速查、Markdown 速查、展示页空态 CTA、博客文章快捷编辑、Agent 对话首启建议
> v1.4 变更：新增第 16 章「第三轮新手视角补充（N25–N28）」——首次引导 WelcomeGuide、发布/转私密二次确认、阅读态可见删除按钮、博客搜索空态区分；N19 数据卡落地于基础设施页「Git 版本化」之后（§15.3 原计划置顶，实施时按信息分组放 Git 区块下）
> v1.5 变更（用户反馈闭环 + 欢迎页重构）：① 欢迎页重构为**全窗口固定 Hero** `BlogHero`（不再受定宽舞台限制、两侧不再露馅）：左侧文字列（打字机欢迎语 + 真实统计，无“去发布”——个人博客仅作者可写）+ 中央**太阳系**轨道动画，向下滚动经历缓冲限位区(Grip 96px)→ 太阳系从中心扩大、**银河光带从中间展开**连接上下内容 → Hero 上移淡出让位；`blog-hero-space` 滚动占位保证即使内容很短也能完整让位、内容恰好停在顶栏下方；移除 `WelcomeGuide` 与旧 `WelcomeCover`；② 快捷键速查入口与 `ui.shortcutHelp`、`ui.firstRun`/`setFirstRunSeen` 全部清除；③ 每月活跃度热力图改为一周行、日期严格递增日历格子；④ 头像边框样式取自账号 `avatar_style` 并即时生效；⑤ 首页卡片压缩上半截、标题下加入清洗后的摘要简介。
> v1.6 变更（欢迎页滚动修复 + 切换效果定型）：修复“无法滚动/透明重叠”——Hero 由**绝对定位覆盖层**改为**滚动容器内的满屏首个子块**：滚动容器 `.layer-blog` 突破定宽舞台铺满全宽（`width:100vw; margin-left:calc(50% - 50vw); height:100%`），内容列 `.bv-content` 回到定宽居中；Hero 实底渐变、初始铺满整屏且**无顶栏**；向下滚动时——顶栏自上方滑入（保留 `translateX(-50%)` 居中，`translate(-50%, -y)` 驱动）、左侧欢迎文字**左移 110px + 淡出 + 轻微模糊**漂出、太阳系由中心扩大、银河光带自中间展开、下方三栏信息流随滚动从底部自然升起；滚动越过 70% 后 Hero 渐隐与页面柔滑衔接。

---

## 1. 需求来源与已确认决策

### 1.1 用户原始需求（摘录）

1. 账号设置：头像边框样式不喜欢；密码不能更改；链接希望可配置（增删改、选择显示哪些）。
2. AI 设置：BokeAgent 设置太少，要多展示能力；DeepSeek 需要在设置中就能登录并检测联通性；DeepSeek Harness 希望显示调用记录。
3. 检索与生成：切分策略过于死板，要框架化（语义切分、递归切分等）；向量化缺失；没有显示向量数据库部分。要求对展示内容和可配置项重新思考设计。
4. 知识编译：服务显示与 AI 设置重复；编译 Schema 无法查看具体规则。
5. 整体：对所有设置项重新设计与思考，包含灵活性、知情权、系统性。

### 1.2 澄清确认的决策（2026-09-06 对话）

| # | 决策点 | 结论 |
|---|--------|------|
| D1 | 头像边框样式 | **提供预设可切换**（无边框/细描边/主题色环/渐变） |
| D2 | DeepSeek 官网登录交互（Electron） | **设置面板内直接内嵌** WebContentsView 扫码登录 |
| D3 | Harness 调用记录来源 | **Boke 记录自身调用**（本地日志，无外部依赖） |
| D4 | 编译 Schema 呈现 | **查看 + 高级编辑**（字段规则只读展示，约束数值可编辑） |

---

## 2. 现状问题清单（探查结论）

### 2.1 账号
- 无修改密码接口（`auth.py` 仅 register/login/logout/me）。
- 链接为 `account.md` 固定 3 键字典 `{github,rss,mail}`，前端 `linkKeys` 硬编码，不可增删、不可选择显示。
- 头像边框为前端硬编码 `conic-gradient` 彩色渐变（`SettingsPanel.vue` `.ava-prev`），无删除头像入口，样式散落 4 处（TopBar/BlogLeft/SettingsPanel/SettingsPreview）。

### 2.2 AI 设置
- BokeAgent：仅温度滑块 + API Key 列表 + 一句「扩展位」文案；工具/Skill 能力无展示，运行时模式（真 LLM / demo）无指示。
- DeepSeek 官网：仅 URL 输入 + 说明文案；Electron 已有 `bokeEmbed.mount/bounds/unmount/clearLogin`，但**无登录态检测通道**（缺 `boke:ds:status` IPC）。
- Harness：前端 fetch 探活，无调用记录；服务注册表 `ai.py _REGISTRY` 的 `online/has_logs` 写死。

### 2.3 检索与生成
- 切分仅一种：`chunker.chunk_document()`（代码块保护 + 标题/空行分段 + 滑窗聚合），无策略模式；`protocols.Chunk` 与 `chunker.Chunk` 字段不一致。
- 向量化：有真实 `RemoteEmbedder`（有 Key）与 `HashEmbedder`（无 Key 回退），但 UI 不显示实际模式/模型/维度；无测试入口。
- 向量库：`SqliteBruteforceStorage` 全量余弦；统计（total/compiled/raw_cut/backend）在 health 接口存在但未在检索页展示；`sqlite_vec` 为 M4 占位。
- `rrf_k=60` 硬编码；`query_rewrite` 前端开关未接线后端。

### 2.4 知识编译
- Harness 地址、DeepSeek 官网地址、温度、默认对话服务与 AI 设置**重复展示**；`aiWebUrl/aiHarnessUrl` 甚至只存前端 localStorage，无单一事实来源。
- `WIKI_SCHEMA`（编译词条结构规则）硬编码在 `llmwiki_service.py`，**无查看接口**；前端仅能改 `summary_len/tags/links` 三字段。

---

## 3. 设计原则落地

| 原则 | 落地手段 |
|------|----------|
| **灵活性** | 切分策略注册表（4 策略 + 动态参数）；链接可增删改 + 显示开关；头像边框预设；Schema 约束可编辑 |
| **知情权** | 实时展示：Agent 真/demo 模式、embedder 实际模式与模型、向量库统计、AI 调用记录、Schema 完整规则、服务连通/登录态 |
| **系统性** | 配置唯一归属（去重表 §4.3）；作者级配置统一后端持久化（settings.json/account.md）；前端组件按 tab 拆分；IPC 通道收敛到 preload |

---

## 4. 设置架构重组

### 4.1 Tab 结构（保持 8 个 tab 不变，内容重组）

```
设置中心
├── 个性化    personal  不变（会话外观/布局）
├── 账号      account   扩展：头像边框预设 + 链接编辑器 + 修改密码
├── AI 设置   ai        重组：服务选择 + BokeAgent 能力/状态 + DeepSeek 官网内嵌 + Harness 记录
├── 检索与生成 retrieve  重组：切分策略框架 + 向量化 + 向量库 + 检索参数 + 生成引用
├── 知识编译   compile   去重：写回权限指示 + Schema 查看/高级编辑 + 编译时机
├── 博客配置   blog      不变
├── 基础设施   infra     不变（向量后端/重建/Git/评估集）
└── 健康度看板 eval      不变
```

### 4.2 API 设置分组（系统性核心）

现有 `/api/settings/agent` 职责混杂（AI 参数 + 检索参数 + 编译 schema 混在一体），拆为按 tab 归属的 4 组，`runtime_settings.json` 扁平键不变，仅 API 暴露面重组：

| 端点 | 归属 tab | 字段 |
|------|----------|------|
| `GET/PUT /api/settings/ai` | AI 设置 | `temperature, agent_allow_write, ai_web_url, ai_harness_url, default_ai_service` |
| `GET/PUT /api/settings/retrieve` | 检索与生成 | `retrieval_mode, top_k, min_score, rrf_k, query_rewrite, chunker_strategy, chunker_params, chunk_size, chunk_overlap, embedding_model, embed_batch_size` |
| `GET/PUT /api/settings/compile` | 知识编译 | `compile_advanced {summary_len, tags_min, tags_max, key_points_min, key_points_max, aliases_max, sections_max}` |
| `GET/PUT /api/settings/kb` | 基础设施 | `vector_backend, rebuild_on_startup, rebuild_batch, git_enabled, git_auto_commit, git_ignore, eval_set_path, eval_dashboard` |

> ⚠️ 破坏性变更：`/api/settings/agent` 拆为 `ai` + `retrieve`，`schema` 字段迁至 `compile_advanced`。后端测试与前端 `settings.ts` 同步更新（属本设计预期，见 §9 回归）。

### 4.3 配置唯一归属表（去重核心）

| 配置项 | 唯一归属 | 其他页面处理 |
|--------|----------|--------------|
| temperature | AI 设置 → BokeAgent | 检索与生成「生成」只读引用（带跳转） |
| ai_web_url / ai_harness_url | AI 设置（后端持久化） | 知识编译移除展示 |
| default_ai_service | AI 设置 → 顶部服务选择 | 知识编译移除 |
| agent_allow_write | AI 设置 → BokeAgent | 知识编译只读状态指示 |
| 编译 Schema 约束 | 知识编译 → Schema 高级编辑 | AI 设置移除 schema 编辑 |
| chunker_strategy/chunk_size/chunk_overlap | 检索与生成 → 切分 | — |
| embedding_model/embed_batch_size | 检索与生成 → 向量化 | infra 移除 embed_batch_size |
| retrieval_mode/top_k/min_score/rrf_k/query_rewrite | 检索与生成 → 检索 | — |

---

## 5. 各 Tab 详细设计

## 5.1 账号（account）

### 5.1.1 头像边框预设
- 数据：`account.md` frontmatter 新增 `avatar_style`，枚举 `none | ring | accent | gradient`，默认 `ring`。
- 预设定义（`AvatarFrame.vue` 统一渲染，替换 4 处散落样式）：
  - `none`：纯圆角无边框（12px 圆角）
  - `ring`：1px 细描边（`var(--line)`）＋ 2px 内边距
  - `accent`：2px 主题色环（品牌渐变描边）
  - `gradient`：保留当前 `conic-gradient` 彩色渐变
- 交互：账号 tab 内头像预览下「边框样式」分段选择器，选中即预览，保存时随账号整体提交。
- 生效范围：博客左栏名片、TopBar 头像按钮、设置预览卡片、账号 tab 预览共用 `AvatarFrame.vue`。

### 5.1.2 修改密码
- 后端：`POST /api/auth/change-password`（require_auth）`{old_password, new_password}`。
  - 校验旧密码 → PBKDF2 重哈希 → 更新 `users.password_hash`；`new_password` 长度 ≥6 且 ≠ 旧密码。
  - 复用登录限流模式：独立计数器 `change_pw:{ip}`，60s/10 次，超限 429。
  - 成功仅使其他会话失效（本会话 token 保留）——实现：轮换 `users` 无关，保持简单，仅更新密码。
- 前端：账号 tab「安全」区块，旧密码/新密码/确认新密码三输入 + 校验（一致、≥6）+ 成功 toast；前端不落任何密码缓存。

### 5.1.3 可配置链接（增删改 + 显示开关）
- 数据模型变更（`account.md` frontmatter）：
  ```yaml
  links:
    - { id: github, label: GitHub, url: https://github.com/x, show: true }
    - { id: rss,   label: RSS,   url: https://x/feed.xml,      show: false }
  ```
- 迁移：`account_service` 读取旧 `dict[str,str]` 时按固定顺序（github/rss/mail）转为 list、`show=true`、`label` 取键名大写。
- 后端校验（`AccountIn`）：`links` 为数组，≤8 项；`label` ≤30 字符；`url` scheme 白名单 `https/http/mailto/tel`，拒绝 `javascript:` 等（防 XSS）。
- 前端：`AccountLinks.vue` 编辑器——每行 label/url 输入 + `show` 开关 + 删除按钮；底部「+ 添加链接」；保存整体 `PUT /api/account`（沿用整块保存，增删改由客户端编辑驱动）。
- 展示：博客左栏仅渲染 `show=true` 的链接（label 图标化），`show=false` 仅作者在设置中可见。

## 5.2 AI 设置（ai）

### 5.2.1 顶部：服务选择（单一事实来源）
- 三服务胶囊：Boke Agent / DeepSeek 官网 / DeepSeek Harness，选中即 `default_ai_service`（后端持久化）。
- 服务卡片实时状态来自 `GET /api/ai/status`（mode/demo、online、has_logs），替代写死的 `_REGISTRY`。

### 5.2.2 BokeAgent —— 能力展示 + 运行时状态
- 新增 `GET /api/ai/status`（require_auth）返回：
  ```json
  {
    "mode": "real" | "demo",
    "llm": { "configured": true, "base_url": "...", "model": "deepseek-chat", "temperature": 0.7 },
    "embedder": { "mode": "remote" | "hash", "model": "text-embedding-v1", "dim": 128 },
    "tools": [{ "name": "kb_search", "desc": "...", "write": false }],
    "skills": [{ "name": "wiki_maintain", "desc": "...", "tools": ["..."], "write": true }],
    "hitl_enabled": false, "agent_allow_write": false,
    "services": [{ "id": "boke", "online": true }, { "id": "deepseek-web", "online": true }, { "id": "harness", "online": false }]
  }
  ```
- 实现：`agent_service.capabilities()` 从 `tools.ALL_TOOLS` / `skills.SKILLS` 元数据生成；`mode` 沿用 `_real_ok()`；`embedder.mode` 由 `llm_adapter.has_llm()` 推导。
- 前端 `AgentCapabilities.vue`：
  - 运行时状态卡：模式徽标（真实 LLM 已接线 / 离线 Demo）、模型名、Base URL、embedder 模式与维度、「重新检测」按钮（重拉 status）。
  - 能力清单：4 个 Skill 卡片（名称/描述/工具数/写回标记），可展开查看其原子工具（名称 + 描述 + 写回门控徽标）。
  - 运行时参数：温度滑块、允许写回开关（`agent_allow_write`）、HITL 状态只读指示。
  - **API Key 列表（接入后端，修复"死配置"）**：现状列表仅存前端 `ui.ts` localStorage，后端 `llm_adapter` 只读环境变量 `BOKE_LLM_KEY`，界面配置不生效（新手困惑源）。改为：
    - `runtime_settings` 新增 `llm_keys`：`[{id, name, provider, base_url, key, model, enabled}]`，随 `/api/settings/ai` 读写（require_author）。
    - `llm_adapter.has_llm()` / `agent_service` / `langgraph_agent` 改为：**优先选择首个 `enabled` 的 key** 构建 ChatOpenAI（base_url/model/key 取自该条目）；环境变量 `BOKE_LLM_KEY/BOKE_LLM_BASE/BOKE_LLM_MODEL` 作兜底。
    - 敏感处理：GET 返回 `key_masked`（首尾各 4 位）+ `key_set` 布尔；PUT 时 `key` 为空串表示保留原值。密钥明文存 `settings.json`（本地个人应用，UI 标注存储位置提示）。
    - 前端：新增/编辑/删除/启用切换照旧，切换即时生效（下次调用生效，徽标「即时生效」）。

### 5.2.3 DeepSeek 官网 —— 设置内内嵌登录 + 联通检测
- Electron IPC 扩展（`main.cjs` + `preload.cjs`）：
  - `ipcMain.handle('boke:ds:status', ...)`：对 `dsView.webContents.executeJavaScript(固定检测脚本)` 探测登录态（聊天页登录标记 DOM，best-effort），返回 `{ok, logged_in, url}`；失败返回 `{ok:false}`。
  - 复用 `mount/bounds/unmount/clearLogin`。
- 联通检测走后端 `GET /api/ai/connectivity?target=deepseek-web`（httpx 探活 chat.deepseek.com，403/200 均视为可达并返回 latency）。
- 前端 `DeepseekWebZone.vue`：
  - 状态卡：官网可达性（后端探测）+ 登录态（Electron IPC；浏览器环境显示「网页端登录仅 Electron 支持」提示 + 在浏览器打开）。
  - 操作：「登录/扫码」（Electron：mount 到 zone 内容器，同步 bounds 于 resize）、「完成」（unmount）、「清除登录态」（clearLogin，清除后重扫）。
  - 生命周期：切出 AI 设置 tab 或关闭设置面板时自动 unmount（watch 处理）。
  - 非 Electron 回退：「在浏览器打开」卡片（`window.open`）。

### 5.2.4 DeepSeek Harness —— 连通 + 调用记录
- 数据：新增 `ai_call_logs` 表（§7.3），Boke 每次对 Harness 的真实调用落一条记录。
- 新增 `GET /api/ai/logs?service=harness&limit=50`、`DELETE /api/ai/logs?service=harness`（require_author 删除）。
- 联通检测：`GET /api/ai/connectivity?target=harness`——**SSRF 防护**：目标必须解析到 localhost/私有网段，公网 IP 拒绝并提示。
- 前端 `HarnessZone.vue`：地址输入 + 检测按钮 + 状态卡；「调用记录」列表（时间/动作/状态/耗时/Token/错误摘要，空态说明「尚无调用记录」）+ 清空按钮。

## 5.3 检索与生成（retrieve）

### 5.3.1 切分策略框架化（Chunker Strategy Registry）
- 新包 `knowledge/chunkers/`：
  ```
  base.py                 # ChunkStrategy ABC + build_chunker(strategy) 工厂 + REGISTRY
  fixed_window.py         # 固定字符窗口：size/overlap
  recursive.py            # 递归切分：分隔符层级（\n\n→\n→。→，→空格）+ size/overlap/min_chunk_size
  markdown_structural.py  # 现有 chunk_document 重构：代码块保护+标题/空行分段+滑窗
  semantic.py             # 语义切分：句子切分→embed→相似度阈值贪心合并；无远程 embedder 自动回退
  ```
- **统一 Chunk 定义**：统一到 `protocols.Chunk`（text/doc_id/kind/seq/meta/source_path/position），删除 `chunker.Chunk`；默认策略行为与现有 `chunk_document()` **完全一致**（回归测试锁定）。
- 运行时配置（`runtime_settings` 新增）：`chunker_strategy`（默认 `markdown_structural`）、`chunker_params`（`{recursive_min_chunk_size:100, semantic_threshold:0.62}`）。
- 消费方改造：`llmwiki_service.py` / `rebuild.py` 经 `build_chunker(strategy)` 取策略，`chunk_size/chunk_overlap` 仍从 runtime_settings 读取（所有策略共用）。
- 表格直切（xlsx/csv → `table_util`）保留在 llmwiki_service 表格路径，不并入文本策略。
- 新增 `GET /api/settings/strategies`（require_auth）→ 策略清单含参数 schema，前端据此动态渲染。
- 前端 `ChunkerSettings.vue`：策略分段选择（4 卡片：名称/描述/适用场景）+ 选中策略的动态参数表单（size/overlap 恒有；recursive 额外 min_chunk_size；semantic 额外阈值滑块 + 无远程 embedding 时的回退提示徽标）。

### 5.3.2 向量化展示
- `EmbedderCard.vue`：
  - 状态：当前模式徽标（远程 embedding / 确定性哈希·离线）、模型名（可编辑，即改即生效）、维度、批量大小（`embed_batch_size` 从 infra 移入）。
  - 「测试向量化」→ `POST /api/ai/embed-test {text}`（输入 ≤2000 字符）→ 返回 `{ok, mode, model, dim, latency_ms, sample[:5]}`，验证全链路可用。

### 5.3.3 向量数据库展示
- `VectorDbCard.vue`：
  - 后端：bruteforce / sqlite_vec（M4 占位标记「未启用」）。
  - 统计（复用 health）：向量总数 + compiled/raw_cut/personal 构成（迷你条形图）、事实源覆盖（wiki/raw）、索引版本与状态（idle/building/done/failed）。
  - 操作：「立即重建」（`POST /api/rebuild/start`，require_author，scope=incremental|full），重建日志跳转（`GET /api/rebuild/logs` 已有）。

### 5.3.4 检索参数与生成引用
- 检索：`retrieval_mode`（fast/balanced/quality 保持）、`top_k`、`min_score`（0=不过滤）、新增 `rrf_k`（默认 60，替代硬编码）、`query_rewrite`（接线后端：真 LLM 时单次改写 query，demo 回退原文）。
- 生成：温度**只读引用** AI 设置（显示值 + 「前往 AI 设置调整」跳转）；`aiShowTools` 开关保留。
- 增强/兜底、后处理：保留「扩展位」标记（诚实呈现未接线能力）。

## 5.4 知识编译（compile）

### 5.4.1 去重
- 移除：Harness 地址、DeepSeek 官网地址、默认对话服务、温度（全部归属 AI 设置）。
- 保留并重组：写回权限（只读指示 + 跳转 AI 设置）、Schema 查看/高级编辑、编译时机、编辑器 AI 工具开关。

### 5.4.2 Schema 查看 + 高级编辑
- 后端：
  - `llmwiki_service.WIKI_SCHEMA` 重构为显式结构化字段定义 `WIKI_SCHEMA_FIELDS`（name/type/required/constraints/desc），`_compile_entry` 提示词从字段定义渲染，行为不变。
  - 新增 `GET /api/llmwiki/schema`（require_auth）→ `{fields:[...], example, frontmatter_rules, compile_advanced}`。
  - 新增 `GET/PUT /api/settings/compile`：`compile_advanced` 约束（summary_len、tags_min/max、key_points_min/max、aliases_max、sections_max），编译消费方从 runtime_settings 读取（替换硬编码）。
- 前端 `CompileSchema.vue`：
  - 「查看规则详情」可展开：字段表（名称/类型/必填/约束/说明）+ 示例 JSON + frontmatter 规则说明。
  - 「高级模式」开关 → 约束编辑表单（摘要字数区间、标签数量范围、要点数量范围、别名上限、小节上限），保存 PUT。

---

## 6. API 契约汇总

### 6.1 新增（后端）

| 方法 | 路径 | 鉴权 | 说明 |
|------|------|------|------|
| POST | `/api/auth/change-password` | require_auth | 修改密码（旧密码校验 + 限流） |
| GET | `/api/ai/status` | require_auth | Agent 能力/运行时/embedder/服务状态 |
| POST | `/api/ai/embed-test` | require_auth | 向量化自检 `{text}` |
| GET | `/api/ai/logs` | require_auth | 调用记录 `?service=boke\|harness&limit=` |
| DELETE | `/api/ai/logs` | require_author | 清空调用记录 `?service=` |
| GET | `/api/ai/connectivity` | require_auth | 连通探测 `?target=deepseek-web\|harness`（SSRF 防护） |
| GET | `/api/llmwiki/schema` | require_auth | WIKI_SCHEMA 完整字段规则 |
| GET | `/api/settings/strategies` | require_auth | 切分策略清单 + 参数 schema |
| GET/PUT | `/api/settings/compile` | auth/author | 编译约束 |
| GET/PUT | `/api/settings/ai` | auth/author | AI 服务参数（由 agent 拆出） |
| GET/PUT | `/api/settings/retrieve` | auth/author | 检索参数（由 agent 拆出） |
| POST | `/api/rebuild/start` | require_author | 触发重建（若已存在则复用） |

### 6.2 变更（后端）

| 路径 | 变更 |
|------|------|
| `GET/PUT /api/settings/agent` | **拆分**为 `/settings/ai` + `/settings/retrieve`，`schema` 字段迁出 |
| `GET/PUT /api/account` | `links` dict→list；新增 `avatar_style` |
| `POST /api/account/avatar` | 不变 |

### 6.3 Electron IPC（新增/复用）

| 通道 | 方向 | 说明 |
|------|------|------|
| `boke:ds:mount/unmount/bounds` | 复用 | 内嵌登录挂载/卸载/定位 |
| `boke:ds:clear` | 复用 | 清除登录态 |
| `boke:ds:status` | **新增 handle** | 探测内嵌页登录态（固定脚本，无用户输入） |

---

## 7. 数据模型变更

### 7.1 `account.md` frontmatter
```yaml
name, bio, avatar          # 不变
avatar_style: ring         # 新增：none|ring|accent|gradient
links:                     # 变更：dict → list
  - { id, label, url, show }
```

### 7.2 `settings.json`（runtime_settings 新增键）
```
chunker_strategy, chunker_params{recursive_min_chunk_size, semantic_threshold},
rrf_k, query_rewrite,
ai_web_url, ai_harness_url, default_ai_service,
compile_advanced{summary_len, tags_min, tags_max, key_points_min, key_points_max, aliases_max, sections_max},
llm_keys[{id, name, provider, base_url, key, model, enabled}]   # 敏感，明文本地存储
```

### 7.3 SQLite 新增表
```sql
CREATE TABLE IF NOT EXISTS ai_call_logs (
  id TEXT PRIMARY KEY,
  service TEXT NOT NULL,      -- boke | harness
  ts TEXT NOT NULL,
  action TEXT,                -- ask | stream | proxy
  status TEXT NOT NULL,       -- ok | demo | error
  latency_ms INTEGER,
  tokens_in INTEGER, tokens_out INTEGER,
  query TEXT,                 -- ≤200 字符截断
  error TEXT,
  meta TEXT
);
CREATE INDEX IF NOT EXISTS idx_ai_logs_ts ON ai_call_logs(ts DESC);
```

---

## 8. 前端组件与状态

### 8.1 组件拆分（SettingsPanel.vue 瘦身为 tab 分发容器）
```
components/Ui/
├── SettingsPanel.vue        # 瘦身：仅 tab 分发
├── AvatarFrame.vue          # 头像 + 边框预设（4 处共用）
├── AccountLinks.vue         # 链接编辑器
├── ChangePassword.vue       # 修改密码表单
├── AgentCapabilities.vue    # BokeAgent 能力/状态
├── DeepseekWebZone.vue      # 官网内嵌登录区
├── HarnessZone.vue          # Harness 连通 + 调用记录
├── ChunkerSettings.vue      # 切分策略 + 动态参数
├── EmbedderCard.vue         # 向量化状态 + 测试
├── VectorDbCard.vue         # 向量库统计 + 重建
└── CompileSchema.vue        # Schema 查看 + 高级编辑
```

### 8.2 状态管理
- 作者级配置（ai/retrieve/compile 三组）**全部后端持久化**；tab 挂载时拉取、变更即 push（沿用 pushAgent 模式）。
- `ui.ts` 移除 `aiWebUrl/aiHarnessUrl` 唯一本地存储（改 API 来源，本地仅作缓存）；新增 `aiDefaultService/chunkerStrategy/chunkerParams/rrfK/queryRewrite` 展示态。
- 账号 store：新增 `avatarStyle`；`links` 改为数组结构。
- SettingsPreview.vue：流水线节点 1 显示当前切分策略名、节点 2 显示 embedder 模式/模型、节点 4 显示检索模式；账号卡应用 `avatar_style`。

---

## 9. 安全与非功能

| 项 | 措施 |
|----|------|
| 修改密码 | 旧密码校验；新密码 ≥6 且 ≠ 旧；`change_pw:{ip}` 60s/10 次限流；PBKDF2 重哈希 |
| 链接校验 | scheme 白名单 `https/http/mailto/tel`，拒绝 `javascript:`；label ≤30；≤8 项 |
| 连通性 SSRF | harness 目标必须解析到 localhost/私有网段，公网拒绝；deepseek-web 固定域名 |
| AI 调用日志 | require_auth；query 截断 200；不含 system prompt；DELETE 仅 author |
| embed-test | 输入 ≤2000 字符；成本护栏 |
| IPC ds:status | 仅固定检测脚本，不接受用户输入（防注入） |
| 切分参数 | 各策略参数带上下界校验（沿用 chunk_size 100-2000 等） |
| 破坏性变更 | `/api/settings/agent` 拆分 → 更新后端测试（58 passed 基线）与前端 `settings.ts` |

---

## 10. 测试计划（v1.1 修订）

**后端（新增约 34 例）**
- auth：change-password 成功/错旧密码/短新密码/限流
- account：links dict→list 迁移、拒绝 `javascript:`、avatar_style 默认值
- ai：`/status` 结构、demo/real 标记、tools/skills 数量与写回标记
- **llm_keys**：启用 key 选择逻辑（有 enabled 用 enabled、无则环境变量兜底）、key_masked 脱敏、PUT 空串保留原值
- logs：boke 调用写入（ask/stream）、service 过滤、query 截断、DELETE 权限
- connectivity：harness localhost 放行、公网拒绝
- llmwiki/schema：字段完整性、frontmatter 规则
- settings：ai/retrieve/compile 三组 CRUD、compile_advanced 边界校验
- chunker：4 策略行为、semantic 无 key 回退、**默认策略与原 chunk_document 输出一致（回归锁定）**
- embed-test、rebuild/start

**前端（新增约 16 例，vitest）**
- AccountLinks 增删改/show 切换逻辑
- avatar_style 持久化与 AvatarFrame 渲染类映射
- ChunkerSettings 策略切换 → 动态参数渲染
- CompileSchema 高级编辑校验（区间越界拦截）
- settings API 客户端分组字段正确
- WelcomeGuide firstRun 状态（首次显示/跳过/重开）
- fields.ts 生效条件标注完整性（每字段必有 effect）

---

## 11. 实施阶段（v1.1 修订）

| 阶段 | 内容 | 产出 |
|------|------|------|
| M-A | 账号设置 + N2/N3/N8 账号相关 | 后端 change-password + account 模型迁移 + 前端 AvatarFrame/AccountLinks/ChangePassword + 移除头像 |
| M-B | AI 设置 + N1/N5/N6 + llm_keys 接入 | 后端 status/logs/connectivity/embed-test + llm_keys + IPC status + 前端三 zone + WelcomeGuide |
| M-C | 检索与生成 + N2 生效标注 | 后端 chunker 注册表 + settings 分组重构 + 前端策略/向量化/向量库卡片 + fields.ts |
| M-D | 知识编译 + N4 | 后端 schema 接口 + compile settings + 前端 Schema 查看/编辑 + 去重 + 状态图例 |
| M-E | 回归 | 全量 pytest + vitest + vue-tsc build + 更新现状文档 v1.3 + 工作日志 |

> 阶段顺序理由：M-A 独立低风险先做；M-B/M-C 有状态依赖（settings 分组重构影响前端 settings.ts）故 M-C 中一并处理；M-D 依赖 WIKI_SCHEMA 重构，放 M-C 后；新手体验项（N1–N8）随所涉 tab 阶段并入。

---

## 12. 待办 / 风险

- [ ] M4 sqlite_vec 是否落地仍待决策（本设计将其标注为「未启用」占位展示，不阻塞）
- [ ] `raw/` 与 `eval/set.json` 是否纳入 Git 管理（沿用既有待决策项）
- [ ] `/api/settings/agent` 拆分影响面：涉及既有前端代码、后端测试、review 文档，需同步更新
- [ ] DeepSeek 登录态探测为 best-effort（依赖官网 DOM），如官网改版需调整检测脚本，UI 需容忍探测失败
- [ ] `llm_keys` 明文存储风险：本地个人应用可接受，UI 明示存储位置；未来可升级为 DPAPI/keyring

---

## 13. 新手体验补充设计（N1–N8）

> 从「刚开始使用本项目的用户」视角补充，与前述设置中心重设计一体实施。

### 13.1 N1 首次使用引导（First-run 欢迎卡）
- 触发：`ui.firstRun`（localStorage）首次为真时，`Desktop.vue` 弹出欢迎浮层。
- 内容：① 应用是什么（个人博客 + 私人知识库 + AI 助手三合一）；② 三核心概念卡——**记录**（笔记/文章，可发布到博客）、**收集**（外部文件资料导入）、**LLMwiki**（AI 编译整理的知识词条库，支持检索问答）；③ 快速上手按钮：「创建第一个记录」「进入知识库」「了解 LLMwiki」。
- 可跳过；设置中心右上角「帮助/新手引导」按钮可重开。
- 组件：`components/Ui/WelcomeGuide.vue`；`ui.firstRun` 持久化。

### 13.2 N2 设置项说明体系 + 生效条件标注
- 每个设置字段声明式定义 `FieldSpec { id, label, desc, effect, hint }`，`effect ∈ instant | rebuild | restart`，驱动统一渲染：
  - 「?」图标 tooltip：说明改了什么、影响范围。
  - 生效徽标：**即时生效**（temperature/top_k/min_score/retrieval_mode/agent_allow_write/query_rewrite/rrf_k/avatar/links 等）、**重建后生效**（chunk_size/chunk_overlap/chunker_strategy/chunker_params/embedding_model）、**重启后生效**（vector_backend/git_enabled 等基础设施）。
  - 「重建后生效」项旁置「重建索引」按钮（跳转向量库卡，复用 `POST /api/rebuild/start`）。
- 落地：前端 `settings/fields.ts` 统一字段定义表；各设置组件消费。

### 13.3 N3 空状态引导
- 记录空：「创建第一个记录」+ 说明（发布/公开机制）。
- 收集空：「导入第一份资料」+ 支持格式说明（docx/pdf/md/xlsx/csv）。
- LLMwiki 空：「LLMwiki 是什么」解释卡 + 「从记录/收集引入」引导。
- 搜索无结果：提示检索模式/阈值调整建议（如 min_score 过高）。

### 13.4 N4 LLMwiki 状态图例 + 两阶段流程
- 词条状态徽标图例：`ready`（绿）/`pending_compile`（橙）/`failed`（红）/`superseded`（灰）。
- 知识编译页顶部「流程示意」：原文 → 零 token 转 Markdown → 用户确认 → LLM 编译 → 词条入库/向量化；表格类直切旁路。

### 13.5 N5 Demo 模式醒目标识 + 配置引导
- 未配置任何 LLM Key（`llm_keys` 无 enabled 且无环境变量）时：
  - AI 设置顶部黄色横幅：「当前为离线演示模式，回答由本地检索拼接。配置 LLM Key 后启用真实智能体。」+「去配置」按钮。
  - Agent 对话区显示「Demo」角标（沿用已有模式徽标强化）。
- 注册/登录浮层补充角色说明：「首个注册用户将成为作者（可管理知识库），其余为阅读者（只读）」。

### 13.6 N6 服务状态总览条
- AI 设置顶部三合一状态条：BokeAgent（真/demo + key 引导）、DeepSeek 官网（登录态）、Harness（连通）——来自 `GET /api/ai/status`，替代分散卡片。

### 13.7 N7 帮助入口
- 设置中心右上角「帮助」按钮 → 重开 WelcomeGuide；`ui.firstRun` 可重置。

### 13.8 N8 设置反馈
- 保存成功/失败 toast + 生效提示（「已保存，重建索引后生效」等）。
- 修改密码表单明示「其他登录会话不受影响」。
- 头像上传成功提示保留；新增「移除头像」按钮（清空 `avatar` 字段）。

---

## 14. 新手视角功能与展示补充（N9–N16）

> 从「第一次打开这个项目的用户」完整旅程审视（打开 → 浏览博客 → 注册进入知识库 → 写第一篇记录 → 发布 → 配置 AI/检索）。与 N1–N8 不重叠，聚焦**全应用层面**而非仅设置中心。

### 14.1 N9 ⌘K 全局搜索快捷键接线（F1）
- 现状：TopBar 搜索框展示 `⌘K` kbd 提示，但无全局 keydown 处理器，按键无响应（破坏性 affordance）。
- 设计：`Desktop.vue` 挂全局 `keydown`（`(metaKey||ctrlKey)+k`）→ `preventDefault` → 聚焦顶栏搜索 input 并选中；博客/知识库模式均生效（聚焦行为一致，范围语义沿用 scope 徽标）。
- 冲突规避：输入框/文本域聚焦时 ⌘K 仍可触发（标准 IDE 行为）；F5/其他系统快捷键不拦截。
- 落地：`composables/useGlobalShortcuts.ts` 或 Desktop.vue 内直接挂载；TopBar 暴露 `focusSearch()`（ref + defineExpose）。

### 14.2 N10 知识库顶栏搜索接线（F2）
- 现状：KB 模式顶栏输入仅 `ui.toast('知识库检索：…')`，无结果展示；统一检索 `searchApi.unified` 已在 KbRight「推荐」/编辑器「引用」中可用，属重复半成品。
- 设计：KB 模式顶栏搜索改为**回车执行统一检索**：
  - 后端复用 `GET /api/search?q=&mode=unified`（已存在，无需新增）。
  - 前端新增检索结果浮层（`KbSearchResult.vue`，挂 KbView 内）：命中分 kind 分组展示（记录/收集/Wiki），点击条目 → 切到对应 group 并打开（记录 → `mine` + openDoc；收集 → `other` + selectCollect；Wiki → `wiki` + selectWiki）；无结果时给 N3 式建议（min_score 过高/换关键词）。
  - 输入防抖 250ms + 结果浮层内 loading；Esc/失焦关闭；`boke://` 内部链接在结果中可直接跳转（复用 N13）。
- 博客模式行为不变（实时过滤信息流）。

### 14.3 N11 删除二次确认（F3）
- 现状：文档右键删除、文件夹删除（KbLeft）无确认直接执行；LLMwiki 词条删除已有 confirm。
- 设计：统一轻量确认弹层 `ConfirmDialog.vue`（替代 `window.confirm`，视觉一致）：
  - 删除文档：「删除记录「标题」？此操作不可恢复。」
  - 删除文件夹：「删除文件夹「名称」及其中 N 篇记录？」
  - 清空 AI 调用记录（M-B 新增）：「清空全部调用记录？」
- 落地：KbLeft 右键菜单删除 / 文件夹删除按钮 / M-B 日志清空 三处接入；LLMwiki 删除改用同一弹层（去 window.confirm）。

### 14.4 N12 编辑器 Ctrl+S + 未保存守卫（F4）
- 现状：仅手动「保存」按钮，dirty 状态只体现在按钮 disabled；无 Ctrl+S、无离开/刷新守卫，新手易丢失未保存内容。
- 设计：
  - 全局 `keydown`：`(metaKey||ctrlKey)+s` → 若知识库编辑态且有 dirty → `kb.save()`（含 toast 反馈）；非编辑态不拦截（默认行为）。
  - 编辑器顶栏 dirty 时显示「未保存」徽标（琥珀色点 + 文案），保存后消失。
  - `beforeunload`：dirty 时提示「有未保存的更改」；切换文档/退出编辑态时若 dirty 弹确认（`ConfirmDialog`：放弃更改 / 保存并离开）。
- 落地：N12 的快捷键与守卫并入 N9 的全局快捷键组合；dirty 徽标在 KbMid 编辑态顶栏。

### 14.5 N13 boke:// 内部链接点击跳转（F5）
- 现状：编辑器「引用」插入 `[标题](boke://doc/{id})`，阅读/预览点击无任何处理（Electron 未注册协议、浏览器无路由）。
- 设计：全局链接拦截（`Desktop.vue` 挂 `click` 捕获监听）：`a[href^="boke://doc/"]` → `preventDefault` → 解析 doc_id → 切换知识库 `mine` 组并 `openDoc(id)`；未登录则先走 AuthGate（复用 `_pendingKb` 机制）。
- 作用范围：编辑器引用列表、KbMid 阅读态、博客文章正文中已渲染的 `boke://` 链接（博客为公开页，未登录时点击引导登录后跳转）。
- 兼容：普通 http(s) 链接行为不变。

### 14.6 N14 CLI 密码重置（F6）
- 现状：AuthGate「忘记密码请联系作者重置」——单用户本地应用里"作者=用户自己"，无自助恢复路径。
- 设计：CLI 新增 `boke auth reset-password <username> <new_password>`（require ≥6 位）：
  - 直接改 `users.password_hash`（复用 `auth._hash_password`）并清空该用户全部 sessions（强制重新登录）。
  - 文案提示「密码已重置，请重新登录」。
- 同步更新 AuthGate 文案：忘记密码提示改为「管理员可在终端执行 `boke auth reset-password`」。
- 测试：CLI 命令调用 auth 层函数（不启服务）。

### 14.7 N15 博客空态 CTA（D1）
- 现状：博客首页空态文案「从知识库『我写的 → 公开』发布文章后，这里会动态投影」无行动按钮。
- 设计：空态下显示 CTA 按钮：
  - 未登录：「进入知识库 · 注册并创建第一篇」→ 触发 AuthGate（`ui._pendingKb=true` 登录后直进知识库）。
  - 已登录：「去知识库写第一篇」→ `goMode('kb')` + 新建草稿。
- 展示页/关于页空态保持现有文案（已有指引），不重复加按钮。

### 14.8 N16 关于页空态指引（D2）
- 现状：about.md 为空时关于页渲染空白正文，无编辑指引。
- 设计：正文为空时显示占位卡片：
  - 作者视角（登录且 isAuthor）：「关于页还是空的 → 前往 设置 → 博客配置 → 关于 编辑」。
  - 访客视角：「主人还没有填写介绍」。
- 落地：`BlogAbout.vue` 空内容分支；作者判定复用 `useAuthStore().isAuthor`。

### 14.9 实施归属与测试

| 项 | 归属阶段 | 落地文件 | 测试 |
|----|----------|----------|------|
| N9 ⌘K | 独立快速项（随 M-A 后） | Desktop.vue / TopBar.vue | vitest：keydown 触发 focus |
| N10 KB 搜索 | 独立快速项 | KbSearchResult.vue / KbView.vue / TopBar.vue | vitest：命中分组/点击跳转 |
| N11 删除确认 | 独立快速项 | ConfirmDialog.vue / KbLeft.vue | vitest：确认回调 |
| N12 Ctrl+S/守卫 | 独立快速项 | Desktop.vue / KbMid.vue / kb.ts | vitest：save 调用/徽标 |
| N13 boke:// 跳转 | 独立快速项 | Desktop.vue / kb.ts | vitest：解析+openDoc |
| N14 CLI 重置 | 独立快速项 | cli/main.py / auth.py | pytest：CLI 函数 |
| N15/N16 空态 CTA | 独立快速项 | BlogMain.vue / BlogAbout.vue | vitest：CTA 分支 |

---

## 15. 第二轮新手视角功能与展示补充（N17–N24）

> 第一轮（N1–N16）聚焦设置中心与单点功能；第二轮从「第一次打开应用 → 浏览博客 → 进入知识库 → 写作 → 使用 AI」的完整旅程再审，补上**全局健康感知、会话失效、数据透明、帮助可达**四类盲区。

### 15.1 N17 后端连接状态点（全局健康感知，F1）

- 现状：前后端分离部署，后端未启动时所有请求报「请求失败(N)」，新手无法判断是应用坏了还是服务没起；没有全局健康指示。
- 设计：TopBar 右侧新增服务状态点：
  - 绿：后端已连接——`GET /api/health` 每 30s 轮询成功。
  - 红：后端未连接——点击展开小卡片：「后端服务未连接。请启动后端服务后重试。」+「重试」按钮（立即探测一次）。
  - 灰：探测中（启动时）。
- 落地：`composables/useBackendHealth.ts`（轮询 + 手动重试，暴露 `state: 'checking'|'ok'|'down'`）；TopBar 挂载（博客/知识库模式均可见）。
- 测试：vitest——mock fetch 200 / 500 / 超时三态与「重试」行为。

### 15.2 N18 会话失效统一处理（401 全局拦截，F2）

- 现状：token 过期后各接口零星报错（写请求尤其莫名失败），无统一提示；新手不知道要重新登录。
- 设计：`client.ts` 捕获 401（排除 `/api/auth/login` 登录接口自身）：
  - 不清 token、不强制跳转（避免打断正在编辑的内容）；
  - 全局 toast「登录已过期，请重新登录」+ 打开 AuthGate（`auth.gateOpen = true`），登录成功后沿用当前页面；
  - 防抖：3s 内同一 401 风暴只提示一次。
- 落地：`client.ts` 增加 401 钩子（`onUnauthorized` 单例注册），Desktop.vue 挂载时注册为 toast + AuthGate。
- 测试：vitest——mock 401 触发 gateOpen 且 3s 内仅一次；login 401 不触发。

### 15.3 N19 数据位置透明化（基础设施页数据卡，F3）

- 现状：`InfraSettings` 无任何数据根信息；个人应用用户不知道数据存在哪（知情权缺失，与 §3 原则冲突）。
- 设计：基础设施页顶部新增「你的数据」卡：
  - 数据根路径：`GET /api/settings/kb` 响应扩展返回 `data_root`（只读字段，PUT 时忽略）。
  - 「打开数据目录」按钮：Electron 新增 `boke:open-data-root` IPC（`shell.openPath`）；浏览器环境回退「复制路径」。
  - 说明文案：「所有记录、收集、LLMwiki 与向量索引都存储在此目录，删除前请备份。」
- 测试：vitest——路径渲染 + 复制/打开分支；pytest——`/api/settings/kb` 返回含 `data_root`。

### 15.4 N20 快捷键速查面板（F4）

- 现状：⌘K（N9）与 Ctrl+S（N12）接线后无清单入口，新手不知道这些快捷键存在。
- 设计：`ShortcutHelp.vue` 浮层，列出全部应用快捷键：
  - `⌘K / Ctrl+K` 聚焦全局搜索；`⌘S / Ctrl+S` 保存（知识库编辑态）；`Esc` 关闭浮层/取消输入。
  - 条目注明作用域（全局 / 知识库编辑态）。
- 入口：设置中心右上角「快捷键」按钮 + TopBar「?」按钮（博客/知识库均显示）。
- 测试：vitest——清单渲染与开关。

### 15.5 N21 编辑器 Markdown 速查（F5）

- 现状：Vditor 所见即所得为主，新手对源码模式下的 MD 语法与 `boke://` 内部链接格式不熟悉。
- 设计：KbMid 编辑态顶栏「MD」按钮 → 折叠速查面板：
  - 语法表：标题 / 加粗 / 斜体 / 链接 / 引用 / 代码块 / 表格 / 待办；
  - 内部链接示例：`[标题](boke://doc/{id})`（说明：仅知识库内可跳转）；
  - 每行「复制」按钮（navigator.clipboard）。
- 测试：vitest——条目渲染 + 复制调用。

### 15.6 N22 展示页空态 CTA（F6）

- 现状：`BlogShowcase` 空态仅文字「可在『设置 → 展示』中新增」，无行动按钮，访客不知道设置入口。
- 设计：空态补 CTA：
  - 作者（`auth.isAuthor`）：「去添加项目」→ 知识库设置 → 博客配置 → 展示 tab（`goMode('kb')` + `openSettings` + `setBlogTab('showcase')`）。
  - 访客：「登录后添加」→ AuthGate。
- 测试：vitest——两种角色分支渲染。

### 15.7 N23 博客文章作者快捷编辑（F7）

- 现状：作者在博客侧阅读自己发布的文章，想修改需手动去知识库找对应文档（博客 `post.id` 与知识库文档 id 一致，具备直达条件）。
- 设计：`BlogMain` 文章详情头部（`auth.isAuthor` 且已登录）新增「编辑」按钮 → `goMode('kb')` + `kb.setGroup('mine')` + `kb.openDoc(post.id)`。
- 测试：vitest——作者可见 + 点击后跳转知识库并打开文档。

### 15.8 N24 Agent 对话首启建议问题（F8）

- 现状：`AiPanel` 空会话时输入区上方空白，新手不知道 AI 能做什么、能问什么。
- 设计：空会话且无历史时展示 3 个建议问题卡片（点击即发送）：
  - 「我的知识库里都有什么？」
  - 「总结最近收集的资料」
  - 「帮我起草一篇关于『xxx』的博客文章」
- demo 模式（N5）下追加提示条：「当前为离线演示模式，回答基于本地检索拼接」。
- 落地：`AiPanel.vue` 空态分支；demo 判定复用 `GET /api/ai/status` 的 `mode`（后端已有 agent_service 门控）。
- 测试：vitest——空态渲染 + 点击填充输入框。

### 15.9 实施归属与测试

| 项 | 归属阶段 | 落地文件 | 测试 |
|----|----------|----------|------|
| N17 后端状态点 | 独立快速项（随 N 批） | `composables/useBackendHealth.ts` / TopBar.vue | vitest：三态 + 重试 |
| N18 401 拦截 | 独立快速项 | client.ts / Desktop.vue | vitest：触发单次 + login 豁免 |
| N19 数据卡 | 独立快速项（后端小改） | InfraSettings.vue / preload.cjs / settings router | vitest + pytest：data_root 返回 |
| N20 快捷键面板 | 独立快速项 | ShortcutHelp.vue / SettingsPanel.vue / TopBar.vue | vitest：渲染 + 开关 |
| N21 MD 速查 | 独立快速项 | KbMid.vue | vitest：条目 + 复制 |
| N22 展示 CTA | 独立快速项 | BlogShowcase.vue | vitest：角色分支 |
| N23 文章编辑 | 独立快速项 | BlogMain.vue | vitest：跳转 |
| N24 建议问题 | 独立快速项 | AiPanel.vue | vitest：空态 + 点击 |

---

## 16. 第三轮新手视角功能与展示补充（N25–N28）

> 前两轮覆盖设置中心与全局健康/帮助；第三轮回到「首次打开应用」的最初几秒，补上**首次引导、发布前确认、阅读态可删除、搜索无结果可解释**四处旅程盲区，全部为轻量前端改动。

### 16.1 N25 首次启动引导（WelcomeGuide，F1）

- 现状：N1 曾设计首次引导但未实施；新用户打开应用只有空博客，不知道这是博客+知识库+AI 三合一。
- 设计：`ui.firstRun` 默认 true（localStorage 持久化），`Desktop.vue` 挂载 `WelcomeGuide.vue`：
  - 三张概念卡：**记录**（笔记/文章，可发布到博客）、**收集**（外部资料导入）、**LLMwiki**（AI 编译词条库，支持检索问答）。
  - 底部「开始使用」按钮 → `setFirstRunSeen()`（置 false 并持久化）；右上角「跳过」同效。
  - 重开入口：`TopBar`「?」帮助菜单 → 再次弹出（先 `setShortcutHelp(false)` 再重置 firstRun 为 true）。
- 落地：`WelcomeGuide.vue` / `Desktop.vue` 挂载 / `ui.setFirstRunSeen()`；设置中心右上角「帮助」可重开（复用 N7 入口）。
- 测试：vitest——firstRun 默认 true、setFirstRunSeen 持久化、restore 采纳 false（ui.spec 已覆盖）。

### 16.2 N26 发布 / 转私密二次确认（F2）

- 现状：KbMid「发布到博客」「转为私密」「发布并编译」点击即执行，新手可能误点公开。
- 设计：三个动作统一接 `ConfirmDialog`（复用 N11 弹层）：
  - 发布到博客：「发布到博客后，该文章将面向所有访客公开可见。」
  - 转为私密：「转为私密后，该文章将从博客隐藏，访客链接会提示『未公开』。」
  - 发布并编译：「该文章将『发布到博客』并『编译进 LLMwiki』词条库。继续？」
- 落地：`KbMid.vue` 三个确认函数，`runConfirm` 执行后 toast 结果。
- 测试：vitest——确认弹层渲染与回调。

### 16.3 N27 阅读态可见删除按钮（F3）

- 现状：阅读态顶栏只有编辑按钮，删除只能进入编辑态后操作，用户找不到删除入口。
- 设计：阅读态顶栏新增「删除」图标按钮（`Icon close`），点击走 N11 确认弹层（含标题、不可恢复、同步从博客移除提示）。
- 落地：`KbMid.vue` 阅读态头部按钮 + `confirmDeleteCurrent`。
- 测试：vitest——阅读态按钮可见 + 确认回调触发删除。

### 16.4 N28 博客搜索空态区分（F4）

- 现状：博客首页无内容与搜索无结果共用同一空态文案，用户无法区分「没有发布」与「没搜到」。
- 设计：按 `blog.query` 分支：
  - 有搜索词：显示「未找到与『xxx』相关的内容」+ 建议「试试更短的关键词」+「清空搜索」按钮。
  - 无搜索词：显示「还没有内容」+ 从知识库发布指引 + 「去发布第一篇」CTA（登录态走 AuthGate/知识库）。
- 落地：`BlogMain.vue` 空态分支。
- 测试：vitest——query 空/非空两分支渲染。

### 16.5 实施归属与测试

| 项 | 归属阶段 | 落地文件 | 测试 |
|----|----------|----------|------|
| N25 WelcomeGuide | 独立快速项 | WelcomeGuide.vue / Desktop.vue / ui.ts | vitest：firstRun 生命周期 |
| N26 发布确认 | 独立快速项 | KbMid.vue | vitest：确认回调 |
| N27 阅读态删除 | 独立快速项 | KbMid.vue | vitest：按钮 + 确认 |
| N28 搜索空态 | 独立快速项 | BlogMain.vue | vitest：分支渲染 |

> 本阶段全部 N 项（N1–N28）与设置中心重设计已落地并回归：后端 pytest **67 passed**、前端 vitest **22 passed**、`web` 生产构建（vue-tsc + vite build）通过。

