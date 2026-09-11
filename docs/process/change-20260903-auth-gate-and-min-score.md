# 变更记录 2026-09-03 — 建设性落地 + 账号门禁 + 设置中心增强

**阶段**：正式开发（迭代完善）
**触发源**：用户 3 点需求
1. 对建设性意见进行落地（LLM 系统提示词下沉 / 前端请求默认超时 / resilience 单测）。
2. 账号注册登录落地：进入知识库需登录，普通用户仅可阅读博客。
3. 设置项梳理（是否还能新增）+ 右侧预览按配置动态展示（检索与生成右侧从顶到下展示流程）。

---

## 改动摘要

### 一、建设性意见落地（Req1）
- **LLM 系统提示词下沉**：`server/app/config.py` 新增 `llm_system_prompt`（env `BOKE_LLM_SYSTEM` 可覆盖），`ai/llm_adapter.py` 移除硬编码 `_SYSTEM`，改从配置动态读取。
- **前端请求默认超时**：`web/src/api/client.ts` 对所有写操作（POST/PUT/DELETE/upload）加默认 `20s` 超时（AbortController），并统一注入 `Authorization: Bearer`（token 复用认证模块 key）。
- **resilience 单测**：`server/tests/test_resilience.py` 覆盖 `with_retry` 重试成功/耗尽与 `CircuitBreaker` 三态流转，`pytest` 4 例全部通过。

### 二、账号注册登录 + 知识库门禁（Req2）
**后端**（`server/app/`，新增 `auth.py` + `routers/auth.py`）
- `users` / `sessions` 表；PBKDF2-SHA256 密码哈希；Bearer 会话令牌。
- 首个注册用户为 `author`（可写），其余为 `reader`（只读）。
- 路由 `/api/auth/register|login|logout|me`；知识库路由挂 `require_auth`（未登录 401），写操作挂 `require_author`。
- `db/database.py` 迁移建表；`main.py` 挂载认证路由。

**前端**（`web/src/`）
- `api/auth.ts`（login/register/logout/me + token 持久化）、`stores/auth.ts`（状态 + `requestKb()` 门禁意图 + `afterLogin()` 待办进库）。
- `components/Ui/AuthGate.vue` 登录/注册浮层（挂于 `Desktop.vue`）。
- `stores/ui.ts` `goMode`：切知识库未登录时置 `_pendingKb` 并弹登录；登录成功自动进入。
- 令牌经 `client.ts` 注入；`App.vue` 载入时 `auth.init()` 校验令牌。

### 三、设置中心增强（Req3）
- **新增真实检索参数「相似度阈值 min_score」**（贯穿前后端）：
  - 后端 `config.py`（`BOKE_MIN_SCORE`，默认 0=不过滤）、`runtime_settings._KEYS`、`settings.py` AgentSchema（`ge=0, le=0.95`）、`search_service.unified_search`（LLMwiki/向量混合召回按 `s < min_score` 剔除）。个人层 BM25 文本分尺度不同，不施加阈值。
  - 前端 `api/settings.ts`（AgentSettings 类型）、`stores/ui.ts`（state/persist/restore/`setAiMinScore`）、`SettingsPanel.vue` 检索策略块加「相似度阈值」滑动条并 `pushAgent` 即改即生效。
- **右侧预览随配置动态展示**（`SettingsPreview.vue`）：检索与生成、知识编译两侧均已实现**从上到下的流水线竖排**（切分→向量化→Query→检索→增强/兜底→后处理；编译侧 素材→抽取→整理→权限→索引），每阶段展示可配置参数；本次「检索」阶段随 Top-K、检索策略、min_score 实时变动参数与说明文案。

---

## 关键决策（ADR）
- min_score 默认 `0`（不过滤）以**保持现有检索行为不变**，仅当用户调高才收紧；阈值只作用于尺度一致的余弦/向量召回，不污染个人层 BM25 评分。
- 账号采用「首注册即作者」约定，避免额外的邀请/授权链路，贴合单用户本地部署形态。
- 门禁以 UI 层 `requestKb` 意图 + 后端路由依赖双重拦截，即使绕过前端也返回 401。

---

## 自检报告
- 后端：`.venv` `pytest tests -q` → `4 passed`；`runtime_settings.all()` 含 `min_score`；HTTP 实测 `GET /settings/agent` 返回 `min_score:0`、`PUT min_score=0.35` 回读成功（已验证后还原为 0）。
- 前端：`vue-tsc --noEmit` 通过（无错误）。
- 旧 live 后端已重启为 `--reload` 模式，新配置即时生效。

## 运行方式
- `web`：`vite dev` + 后端 `8765`（`server\.venv\Scripts\python -m uvicorn app.main:app --port 8765 --reload`）。
- 桌面壳：根目录 `npm i electron` 后 `npm run electron:dev` 验证 DeepSeek 内嵌扫码登录。
- 账号：进入知识库未登录 → 弹登录/注册；首个注册者为作者（可写知识库）。