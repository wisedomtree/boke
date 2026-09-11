# 变更记录：LangChain Agent 落地 + 全栈审计修复（第 11 轮）

日期：2026-09-01 ｜ 类型：功能实施 + 审计修复 ｜ 关联：`work-log.md` 第 11 轮、`ai-agent-design_v1.0.md`（V1.1）

> 本轮承接三点核心诉求：**修复全部审计问题并详细更新文档**、**继续 LangChain agent 开发（skill + tool + function）**、**有逻辑地全局修改、不偷懒、敢于重构**。

---

## 一、审计修复映射

以下为第 10/11 轮全栈审计发现的**后端**问题（编号沿用审计清单）及其落地修复。每个修复均可在 `server/app` 对应源码核对。

| 编号 | 域 | 严重度 | 问题（审计发现） | 修复落实 |
|------|----|--------|------------------|----------|
| **D-5** | LLMwiki 状态管理 / 增量索引 | 中 | 词条状态恒 `ready`，`body_hash` 未作增量索引复用；原始文件在但摄入失败时无真实状态 | 新增 `llmwiki_docs` 表（状态/body_hash/error/chunk_count/wiki_title）；重写 `ingest_item`：真实状态流转 `pending→indexing→ready/failed`；body_hash 相同且 ready 时增量跳过（省重新分块/向量化）；`list_wiki_docs` 按状态输出（pending/failed 带 error）；`delete_wiki_doc` 全量清理（原始文件+向量+词条+元数据） |
| **D-6** | 安全 · 本地文件系统 | 高 | `ingest-folder` 可读任意目录、`open-folder` 触发系统资源管理器；`BOKE_HOST=0.0.0.0` 暴露局域网时可能被远端触发 | 新增 `security.py` 两道闸：**环回守卫**（`require_local_fs` 依赖，远端客户端访问敏感端点返回 403；`BOKE_FS_EXTERNAL` 可放开）+ **受控路径**（`path_within`/`resolve_allowed` 校验须落在数据根内，阻止目录穿越/任意路径读取）。已接入 `personal.open_folder/rebuild_index`、`llmwiki.ingest-folder`、上传落盘 |
| **D-8** | 检索性能与注入 | 中 | FTS 用户 token 未转义（含 `AND/OR/引号/括号` 会 500 或语义注入）；LLMwiki 关键词检索为全表 Python 扫描；个人层检索扫描全表 O(n²) | `search_service`：新增 `_fts_query` 对每个 token 双引号包裹并转义内部引号（FTS5 注入安全）；`_bm25_llmwiki` 先用 SQL `LIKE` OR 预筛再 Python 打分，减少全表扫描；个人层 `_bm25_personal` 改走 FTS5 `MATCH` 快路径，命中后按 id 补载正文，消除 O(n²) |
| **E-1** | 数据库并发 | 低 | WAL 多连接写入竞争时直接报 `SQLITE_BUSY locked` | `database.py` 增加 `PRAGMA busy_timeout=5000`，竞争时等待而非立即失败（配合既有 `journal_mode=WAL / synchronous=NORMAL`） |
| **E-2** | 增量索引 schema 一致性 | 低 | `documents` 表 body_hash 未统一随保存写入 | `personal_service` 保存/upsert 统一写 `body_hash=hash(body)`，与 LLMwiki 增量索引口径一致 |

> 前端审计项（**A-2**，含 `kb.ts` 死代码、Split 不对称、skill 传递）在本轮收尾：见 §二「前端收尾」。

> 说明：审计清单原始文本见于归档会话；本表按源码核对逐条还原并标记严重度，作为修复的权威记录。

---

## 二、前端收尾

- `web/src/api/agent.ts`：`AskOpts` 增加 `skill`，`ask`/`askStream` 透传（缺省 `undefined` 由后端派生）。
- `web/src/components/kb/AiPanel.vue`：记录侧 Boke Agent 显式 `skill: 'general_qa'`（统一个人层检索）。
- `web/src/components/kb/AiAdmin.vue`：LLMwiki AI 管理员显式 `skill: 'wiki_maintain'`；标题/副标题改为「AI 管理员 · LangChain 智能体 · 维护 LLMwiki（整理日志 + RAG）」。

---

## 三、LangChain Agent 实施（tools / skills / function 三层）

对应 `ai-agent-design_v1.0.md` V1.1（本变更与此为同一事实）。

- **tools（functions）**：`server/app/ai/tools.py` 用 `@tool` 封装既有服务，8 个工具（`kb_search/wiki_search/kb_read/wiki_read/kb_list/ledger_status/kb_ingest_into_wiki/kb_evict_from_wiki`），`ContextVar` 来源缓冲 + `ALL_TOOLS` 注册表；写回工具受 `settings.agent_allow_write` 门控，未授权零副作用。
- **skills（能力编排）**：`skills.py` 四声明（`SKILL_TOOLS/WRITABLE/WRITE_TOOLS/SKILLS`）+ 纯函数（`resolve_skill/build_system_prompt/resolve_tools`），系统提示统一「必须基于来源回答、不确定不编造」。
- **agent（编排/流式）**：`langgraph_agent.py` 用 `langchain.agents.create_agent`（`create_react_agent` 已弃用）按 skill 组装并缓存；`astream_events`(v2) → `plan_start/tool_call/sources/delta/done`；`on_chat_model_end` 作非流式兜底 + `usage_metadata` token 统计；HITL interrupt 骨架（`agent_hitl` + InMemorySaver + `interrupt_before`）。
- **门面**：`agent_service.py` 重构 run/stream，`AVAILABLE && has_llm()` 判真否，异常回退 demo，绝不抛错瘫痪。
- **单一来源**：新增 `ledger.py`（整理日志）、`wiki_ops.py`（写回），`routers/ai.py` 与 Agent 工具共用。

---

## 四、构建与回归自检

- 后端：`.venv` 导入 `app.main` + `app.ai.*` 全部成功，`langgraph AVAILABLE=True`；
- `agent_service.run('…', personal, balanced, general_qa)` 端到端可用（demo 路径）；
- `agent_service.stream(...)` 事件序列 `plan_start→tool_call→sources→(answer_start demo)→delta*→done`，SSE 契约满足；
- 前端：`vue-tsc --noEmit`、`vite build` 通过（222 modules，5.2s）；某 key 未配置时真 Agent 不进入（`has_llm()` 门控），配置 `BOKE_LLM_KEY` 后走真模型（此前已验证端到端）。

---

## 五、文档更新

- `docs/design/5-backend/ai-agent-design_v1.0.md`：V1.0 → **V1.1（已实施）**，按实际代码收敛 Tools 清单/组装参数/事件映射/写回门/目录结构/验收。
- `docs/process/work-log.md`：追加「2026-09-01 — 第 11 轮」条目（见下）。
- `docs/process/INDEX.md`：登记本变更记录与 ai-agent-design 状态。