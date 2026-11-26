# 检索边界与 RAG 判定规范 v1.0

> 目的（验收 A-8）：把「什么请求走全文、什么走 RAG、什么直调模型」从散落代码里的约定收敛成一份可引用的判定表。
> 代码为准：本文只描述**当前实现**的边界；实现变化时同步本文。
> 相关：[system-architecture_v2.0.md](system-architecture_v2.0.md)、[agent-system-architecture_v2.0.md](../5-backend/agent-system-architecture_v2.0.md)、[knowledge-evolution-plan_v1.0.md](knowledge-evolution-plan_v1.0.md)。

## 1. 三条主路径

| 路径 | 入口 | 数据来源 | 何时使用 | 是否带来源 |
| :--- | :--- | :--- | :--- | :-- |
| A 全文 / 列表 | `GET /api/search`（scope=personal 且短查询）、`GET /api/kb/docs`、`GET /api/blog/posts` | SQLite `documents` + FTS5 | 明确关键词、列表浏览、标题/标签筛选 | 命中即带 doc_id / 路径 |
| B 混合检索（RAG） | `POST /api/search`（unified / llmwiki）、Agent `kb_search / wiki_search` | FTS5 BM25 + 向量余弦 + RRF 融合 | 自然语言问题、需要跨文档归纳 | 强制带 `SourceRef`（路径 / chunk_id / 片段） |
| C 直调模型 | DeepSeek 官网内嵌（`ai_web_url`）、Harness | 会话上下文（不含库内容） | 通用问答、代码生成等与个人知识无关的请求 | 不要求 |

判定顺序：**先看请求是否需要「库内证据」**。需要 → A 或 B；不需要 → C。

## 2. A / B 的选择

走 A（全文）：

- 查询是**已知标识**：标题、tag、分类、路径、代码符号；
- 只想拿列表/分页（博客首页、知识库左栏）；
- 对延迟敏感且不需要语义扩展（`retrieval_mode=fast`）。

走 B（RAG）：

- 查询是自然语言问句（「我之前怎么解决 XX 的」）；
- 需要跨 `personal` 与 `llmwiki` 两层汇总（`scope=unified`）；
- Agent 的 `general_qa / wiki_maintain / summarize` 能力包内部一律走 B。

不让 A 直接回答问题：A 只返回命中项，生成由上层（Agent 或前端）完成，避免「关键词命中即当答案」。

## 3. 各层数据的可检索范围

| 数据 | 是否进 FTS | 是否进向量 | 说明 |
| :-- | :-- | :-- | :-- |
| 记录 `kb/` 全部 Markdown | 是（`fts5_docs`） | 否 | 向量只服务 LLMwiki 块；个人层靠 BM25 + 图谱扩散 |
| LLMwiki 原文 `raw_cut` | 是（`fts5_wiki_raw`，兜底） | 是 | 编译摘要未覆盖的细节由原文 FTS 兜底 |
| LLMwiki 编译产物 `compiled` | 是 | 是 | 召回优先于 `raw_cut`（同分时排序靠前） |
| 收集 `collect/` 原始文件 | 否（仅归一化后进入 LLMwiki 才可检索） | 否 | 未摄入的内容不可被检索，避免「上传即污染」 |
| 记忆 `memory/` | 否 | 否 | 记忆走档案块注入（`memory_service.prompt_block`），不走检索 |

## 4. 融合与排序

1. 三路候选：FTS5 BM25、向量余弦、图谱 1-hop（仅个人层、`fast` 档跳过）；
2. LLMwiki 用 RRF（`rrf_k` 可配）融合 BM25 与向量；
3. B-4 启发式 rerank（`rerank_enabled`，默认开）：词覆盖 / 标题命中 / 整串命中做**乘性**加成，不引入模型依赖；
4. `min_score` 过滤在融合分上执行；`top_k` 由档位决定（fast≤3、quality≥8）；
5. 最终结果去重后按分数排序，`SourceRef` 携带原始分。

## 5. 降级链

| 故障 | 行为 |
| :-- | :-- |
| 无 LLM Key / 调用失败 | Agent 回退离线 demo（检索模板 + 固定回答），`degraded_reason` 回传 |
| Embedding 不可用 | 向量路跳过，仅 BM25 命中；不伪造语义结果 |
| LLMwiki 命中不足 | 原文 FTS 兜底（`fts5_wiki_raw`） |
| 索引重建窗口 | `documents` 为空但磁盘有 Markdown 时，列表回退扫盘，避免短暂 0 篇 |
| 中文 FTS 零命中 | 仅零命中时回退子串匹配（`LIKE`），保证不回归 |

## 6. 写入边界（与检索对称）

- 检索结果**永远不可写**：外部抓取、工具返回、记忆注入统一经 `app/guardrails.py` 包数据块并标注「仅为资料」；
- 写回只走 LLMwiki 摄入/移出与记录草稿两条显式通道，受 `BOKE_AGENT_ALLOW_WRITE` + 用户确认双门控；
- 外部内容（工作台网页/GitHub）不进入 `kb/`，需要留存时走「存入收集」。

## 7. 规模与阶段 B 触发条件

当前向量检索为暴力余弦 + 进程内缓存（预计算范数、查询向量 LRU）。

升级 `sqlite_vec` 阶段 B 的触发条件（两者任一满足）：

- `chunks` 超过 5000；
- `/api/search` 的 P95 超过 300ms（以 `bench` 或生产慢日志为准）。

未触发前不引入 C 扩展依赖：本地优先、零原生编译是当前更强的约束。
