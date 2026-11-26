# Boke 项目现状梳理 · 核心功能与交互逻辑（V1.0）

> ⚠️ **历史快照，停止维护**：本文记录的是 2026-09-03 的实现状态，之后新增的鉴权、多用户、评论统计、动态域、记忆、工作台、Agent 运维等均未覆盖。
> 现行架构与实现说明统一见 [system-architecture_v2.0.md](system-architecture_v2.0.md)。

> 状态：历史（`V1.0`）| 日期：2026-09-03
> 目的：梳理当前实现的全貌（功能、交互、数据流、边界），并为「健壮性/安全改进」「建设性完善」提供依据（见文末审计清单）。

***

## 1. 项目形态与技术栈

- **形态**：本地优先的个人知识库 + 博客桌面应用。数据落在本机 `BokeData` 目录，无账号/多租户。

- **技术栈**：`web/` Vue3 + Vite + Pinia + vue-router + Vditor（编辑器）；`server/` FastAPI（Python）+ SQLite（WAL）+ 可选 LangGraph/OpenAI 兼容 LLM；`electron/` 桌面壳（内嵌 DeepSeek 官网，WebContentsView + 独立持久 session）。

- **进程**：后端 uvicorn `127.0.0.1:8765`（默认 loopback）；前端 vite `localhost:5173`（开发）；生产由后端静态托管 `web/dist`（`web_dist` 嵌入版由 `main.py` 挂载）。

## 2. 目录与模块分层

```
server/app/
├─ main.py              # FastAPI 装配：安全头中间件 + CORS + 路由 + 静态托管 + 全局异常兜底
├─ config.py            # 全局配置（路径/服务/检索/LLM/安全开关），单一事实来源
├─ runtime_settings.py  # 运行时可写配置（settings.json 覆盖环境变量）
├─ security.py          # 文件系统入口防护：环回守卫 + 路径穿越校验
├─ resilience.py        # 健壮性基座：with_retry + 熔断器（本轮新增）
├─ db/database.py       # SQLite：documents / fts5 / chunks / llmwiki_docs / graph
├─ knowledge/           # 个人层 / 收集 / LLMwiki / 分块 / 向量化 / 检索 / 图谱
├─ ai/                  # 智能体三道：tools(原子能力) -> skills(能力包) -> agent_service(门面)
└─ routers/             # 各功能 HTTP 路由（personal/blog/llmwiki/search/agent/graph/account/collect/upload/about/showcase/ai/settings）
```

## 3. 核心功能域与交互逻辑

### 3.1 双模式 UI：博客 / 知识库

- 顶栏滑动覆盖切换（纯 `visibility+opacity+transform` 过渡，非 display:none）。

- **博客模式**：顶部贴顶、只底部圆角；左（分类）+ 中（文章流）+ 右（日期/访问）三栏；含「展示(Showcase)」「关于(About)」等页；内容 = 个人层 `public=1` 子集投影。

- **知识库模式**：左右栏（等宽 200px:244px = 5:6）+ 中 Markdown 编辑区；左栏「我的写作」（含已发布/未发布）+ 收集 + LLMwiki；顶栏含主题切换、设置齿轮。

### 3.2 三大知识源 -> 统一检索 -> Agent

- **个人层**（`kb/`）：Markdown + frontmatter，SQLite 记录 + FTS5 全文索引 + chunk 向量。

- **收集**（`collect/`）：扫描目录真实文件（Word/PDF 等），前端按文件渲染，不硬编码；支持批量上传 + 网址收集。

- **LLMwiki**（`llmwiki/raw + wiki`）：双轨（Raw->Wiki 编译轨 + 索引轨），状态机 `pending|indexing|ready|failed`，**发布联动编译**。

- **检索管线**（`search_service`）：`unified_search(q, scope, mode)`，模式 `fast|balanced|quality`，`top_k`；图谱 `graph_service` 供「知识图谱」页。

- **Agent 门面**（`agent_service`）：`has_llm()` 门控 —— 有 key+langgraph 走真智能体（工具调用/溯源/token），否则回退离线 demo（零异常瘫痪）。`tools.py` 原子能力（`kb_search` 等），写回工具受 `agent_allow_write` 门控，未授权零副作用；`agent_hitl` 为下期 HITL 审批预留。

### 3.3 AI 对话（右栏「AI 对话」Tab）

- 记录侧三服务：**Boke Agent**（本地 RAG）/ **DeepSeek Harness**（未连接占位）/ **DeepSeek 官网**（Electron 壳内 WebContentsView 内嵌，扫码登录态持久化分区；浏览器回退「在浏览器打开」）。

- LLMwiki 侧自动呈现 **AI 管理员**（`crosswiki` 审阅/写回能力）。

- 会话模型存 `sessionStorage`（会话级回看），切换服务/新建自动归档历史。

### 3.4 设置中心（侧边栏 6 项）

- `个性化`（外观 + 知识库布局）/ `账号` / `AI 设置`（BokeAgent·官网·Harness 三块）/ `检索与生成`（全流程流水线 + 切片/向量模型/query/检索/后处理）/ `知识编译`（Schema/写回权限/切片）/ `博客配置`。

- 双层数据模型：作者默认（localStorage）+ 访客会话（sessionStorage）；运行时配置经 `GET/PUT /api/settings/agent` 写 `settings.json` 覆盖环境变量。

- 设置入口：知识库顶栏齿轮；右侧 `SettingsPreview` 实时预览；`WidgetBox` 组件卡含配置面板 + 实时组件呈现（侧栏组件可拖拽排序）。

### 3.5 展示页（Showcase）与账号

- Showcase：schema 驱动框架（status/year/category/metrics/links/accent），Hero + 状态/年份/分类徽章 + 平滑过渡。

- 账号：`account.md` frontmatter（名/简介/头像），`AboutView` 个人/团队双层切换。

## 4. 数据流（写路径与读路径）

```
写：[编辑器→/api/personal PUT] → Markdown 落盘 + SQLite 增删 + FTS5 + chunk 向量
     [收集/网址→/api/collect]  → 文件落盘 collect/ + 元数据
     [发布→/api/blog PUT]      → public=1 投影 + (可选) 联动编译进 LLMwiki
读：[TopBar 搜索→/api/search]  → scope(blog|kb) 分流 → unified_search → FTS/向量混合
     [AI 对话→/api/agent/stream] → (has_llm && langgraph)?
                                   ├─ 真 agent：LLM(重试/熔断) + tools(读库/写回已门控)
                                   └─ demo：离线模板检索应答
     [LLMwiki 编译→/api/llmwiki]  → chunker(+运行时 chunk_size/overlap) → embedder(运行时 embedding_model)
```

## 5. 安全与健壮性现状（本轮重点）

**已具备**

- 默认绑定 `127.0.0.1`；`security.py` 对 ingest/open-folder 做环回守卫（`BOKE_FS_EXTERNAL` 才放开）+ 路径穿越校验（`resolve_allowed`，须在数据根内）。

- 安全头（nosniff/FrameOptions/Referrer/CSP）+ `Cache-Control: no-store`；全局 `unhandled` 异常兜底返回泛化「内部错误」（不泄露栈）。

- LLM key 走环境变量，不落库；`agent_allow_write` 默认关，未授权写回零副作用。

- SQLite PRAGMA（WAL/synchronous=NORMAL/busy\_timeout/foreign\_keys）减少写锁冲突。

**本轮新增（健壮性）**

- `app/resilience.py`：`with_retry`（指数退避 + 抖动）+ `CircuitBreaker`（连续失败→熔断→half-open 试探）。已接入：

  - `llm_adapter`：chat 非流式重试 3 次 + 流式/非流式均受 `llm_chat` 熔断器守卫，客户端 `timeout=60,max_retries=1`。

  - `embedder`：`embedding` 熔断器 + 重试 3 次，客户端 `timeout=30`。

- 熔断口径：连接类异常（`ConnectionError/TimeoutError/OSError`）；业务错误（如 401 鉴权）不重试，避免掩盖配置错误。

**已知边界（记录为豁免/待后续）**

- CORS `allow_origins=["*"]` 且 `allow_credentials=False` —— 因默认 loopback 绑定、且非同源攻击页无法读取响应（无 ACAO），CSRF 读面低；但局域网暴露（`BOKE_HOST=0.0.0.0`）时建议收紧为显式 origin 白名单（待加 `BOKE_ALLOW_ORIGINS`）。

- 无鉴权、无速率限制 —— 单机本地工具前提下合理，联网部署前需补 API 密钥/限流。

## 6. 未实现 / 硬编码审计

**未实现（确认存在缺口的）**

| 项                                 | 状态  | 说明                                     |
| --------------------------------- | --- | -------------------------------------- |
| DeepSeek Harness 与 Boke 联通插件      | 未实现 | `dsh` 服务恒离线占位，未来插件接线（用户已认可延后）。         |
| HITL 智能体审批面板                      | 未实现 | `agent_hitl` 开关已预留，前端审批 UI 未对接（已计划下期）。 |
| `compile_schema.links`(auto) 关联规则 | 部分  | schema 已可配，但关联边生成逻辑未完全消费该字段。           |
| 会话历史持久化                           | 部分  | 仅 `sessionStorage` 会话级，未落库跨启动（演示够用）。   |

**硬编码（发现并建议收敛）**

| 位置                     | 内容                           | 建议                                                           |
| ---------------------- | ---------------------------- | ------------------------------------------------------------ |
| `web/api/client.ts` 等  | 统一走 `/api` 前缀（OK，已代理）        | 无                                                            |
| 前端服务描述                 | Agent/Harness/官网 `desc` 静态文案 | 可保留（UI 文案非敏感）；连通性应来自后端而非写死 `online:true`（官网 online 写死 true）。 |
| `llm_adapter._SYSTEM`  | 系统提示词硬编码                     | 建议下沉到 `config.py`（可覆盖），后续按 skill 动态注入。                       |
| `config.allow_origins` | 写死 `["*"]`                   | 收敛为 env 白名单（见 §5）。                                           |
| 前端 `DEEPSEEK_URL`      | `chat.deepseek.com` 硬编码      | 已与主进程共用常量，可再提为设置项（低优先）。                                      |

## 7. 建设性完善建议（按价值/成本排序）

1. **CORS 白名单化**（安全，低风险）：`BOKE_ALLOW_ORIGINS` 环境变量，默认保留 loopback 常见 origin。
2. **硬编码下沉**：`_SYSTEM` 提示词、`DEEPSEEK_URL` 提为 `config.py` / 设置项。
3. **设置页文案精简**：把冗长 `sp-desc / set-hint` 压缩为短语/默认值标注（见前端改动）。
4. **前端请求健壮性**：`client.ts` 为写请求补默认超时；联网失败时给友好重试按钮（可选）。
5. **脚手架**：补最小自动化测试（`resilience` 已测，可固化为 pytest）。

***

## 附：验收标准（本轮改动可复核项）

- [x] `resilience.py` 可导入、`CircuitBreaker` 三态（closed→open→half-open→closed）单元行为通过。

- [x] LLM / Embedding 外部调用具备超时 + 重试 + 熔断，且不重复计数。

- [x] 后端全量 `import app.main` 通过（无残留引用错误）。

- [x] 设置页冗长描述已精简（5 处 `sp-desc` + 6 处 `set-hint` 压缩为短语）。

- [x] 文档索引/工作日志已更新。

