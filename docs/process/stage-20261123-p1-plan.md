# 阶段任务卡：P1 开发计划与实施记录 v1.0

> 依据：`requirements-boke-v2.0.md` §8 P1 列表、ADR-67（单机 SQLite / 单 worker / 只增量变更）、ADR-69（Agent 能力模型与工作台）。
> 日期：2026-11-23 | 前置：P0 已全部落地（见 `stage-20261123-p0-acceptance.md`）。

---

## 0. 一句话结论

P1 本轮交付「**作者工作台 MVP + 数据出口 + 首屏分包**」：外部信息（GitHub 趋势/网页）在站内被阅读、被 AI 讨论、被沉淀为记录草稿；事实源可一键导出 zip；重依赖从首屏拆出。**不引入新依赖、不迁库、不改表结构**。

## 1. 范围与取舍

### 1.1 本轮完成（P1-1 ～ P1-7）

| # | 事项 | 交付物 | 验收 |
| :-- | :--- | :--- | :--- |
| P1-1 | 工作台前端（第 4 视图） | `web/src/blog/BlogWorkbench.vue`、`BlogView.vue`、`TopBar.vue`、`stores/ui.ts` | 仅作者可见；左列表 + 右阅读/AI 对话；右侧可专注展开 |
| P1-2 | 工作台后端（外部工具） | `server/app/knowledge/workbench_service.py`、`routers/workbench.py` | 趋势/仓库/网页/问答/草稿 5 类端点，全部作者专属 |
| P1-3 | 外部内容信任边界 | SSE 无关的只读问答通道；`build_untrusted_block()`；SSRF 防护 | 外部内容只进 `general_qa`（只读工具）；不可触发写回 |
| P1-4 | 目录级导出 | `routers/export.py`、`api/workbench.ts downloadExport()`、基础设施设置卡片 | kb/wiki/domains/memory/collect/all 可选；不含 `settings.json` |
| P1-5 | 首屏分包 | `web/vite.config.ts` manualChunks | three / milkdown / hljs / md 独立 chunk；构建通过 |
| P1-6 | 网页阅读形态 | 正文抽取阅读模式（不走 iframe / 不跳外站） | 抓取 → 去噪 → 纯文本阅读；来源 URL + 抓取时间 |
| P1-7 | 回归测试 | `server/tests/test_p1_workbench.py` | 12 passed（解析/抽取/SSRF/权限/草稿/导出） |

### 1.2 本轮明确不做

| 不做项 | 理由 | 何时做 |
| :--- | :--- | :--- |
| 真向量后端（sqlite_vec / LanceDB） | 需新增依赖并重建索引；当前 chunk 量级暴力余弦可接受 | 规模触发（>1 万 chunk）或检索质量成为瓶颈 |
| DSH 原生插件 | 需求 B 节为后置项，依赖外部 developer preview，无法在本仓库验收 | DSH 提供稳定插件契约后 |
| Electron 打包发布 | 需签名/安装包与跨平台验证，本机无法验收 | 桌面分发成为真实需求时 |
| 博客列表 SQL 下推 / TTL 缓存 | 会造成「事实源 MD + 列表 DB」双读路径；需先统一列表口径 | 列表条数 > 2k 或冷启动明显变慢 |
| 通用 `web_search / web_fetch` Agent 工具 | 工作台已覆盖「指定 URL 阅读」；搜索需配额与结果质量策略 | 有稳定搜索源与配额方案后 |
| L4 定时趋势/简报 | 单机后台任务与通知通道未定 | 有推送通道后 |

## 2. 已确认决策（本轮）

| # | 决策 | 结论 | 理由 / 反转条件 |
| :-- | :--- | :--- | :--- |
| 1 | 网页打开形态 | **正文抽取阅读模式** | 不受目标站 `X-Frame-Options/CSP` 限制，浏览器与 Electron 同构；若未来必须完整交互再评估 iframe/Electron 视图 |
| 2 | 工作台归属 | 前台第 4 视图（`BlogView = home/about/showcase/workbench`） | 复用现有三栏壳与切换动效；不做独立路由树 |
| 3 | 可见性 | 仅 `author` 显示入口并守卫视图 | 访客即使持久化了 `blogView=workbench` 也会被纠正；`checking` 期间不判定 |
| 4 | 外部内容问答 | 复用 `agent_service.run(..., skill="general_qa")` | 只授予只读工具，外部内容无法触发写回；不新造 Agent 运行时 |
| 5 | 工作台产物 | 只写记录草稿（`public=false`、`kind=note`、`source=ai`、`category=工作台`） | 与 ADR-69 一致；原文留存走 `collect/` |
| 6 | 抓取安全 | 仅公网 http/https；逐跳重定向复核；`ip.is_global`；2MB/12s 上限 | 防 SSRF；后续如需内网源，必须白名单显式放行 |
| 7 | GitHub 数据源 | 抓 Trending **HTML**；仓库详情用公开 API（无 token，60 次/h） | 与用户确认口径一致；API 受限时返回明确错误 |

## 3. 实现要点

### 3.1 后端

- `workbench_service`
  - `github_trending()`：抓 `github.com/trending[/{lang}]?since=`，正则解析 `article.Box-row`，TTL 10 分钟缓存。
  - `github_repo()`：`/repos/{owner}/{name}` + raw README + 根目录 contents；README 截断 20k；404 不阻断。
  - `fetch_page()`：内容类型限 HTML/text；`HTMLParser` 去脚本/导航/页脚；正文截断 30k。
  - `ask()`：问题 + `<外部资料 url title fetched_at>` 包裹后交给 `general_qa`；返回库内来源与外部来源元数据。
  - `save_draft()`：`DocUpsert(kind=note, public=False, source=ai, category=工作台)`。
  - 抓取：`follow_redirects=False` 手动 4 跳、每跳 `_assert_public_url`、`stream` 限量、超时/错误转中文提示。
- `routers/workbench.py`：`/api/workbench/{trending,repo,page,ask,draft}`，`Depends(require_author)`。
- `routers/export.py`：`/api/export/scopes`、`/api/export/{scope}.zip`；临时文件 + `BackgroundTask` 清理；不含 `settings.json`、`boke.db`、媒体。

### 3.2 前端

- `BlogWorkbench.vue`：GitHub 趋势 / 网页双页签；语言与时间窗筛选；阅读/对话切换；「专注内容」隐藏列表；草稿保存与存入收集；窄视口（<900px）列表与内容互斥（选中条目进内容区，「← 列表」返回）。
- `TopBar`：`blogNavs` 改为 computed，作者追加「工作台」。
- `BlogView`：新增 workbench 分支与外框 `.wb-frame`；角色守卫监听 `auth.checking`。
- `InfraSettings`：新增「导出与备份」卡片。
- `vite.config.ts`：three / milkdown / lenis / hljs / md / vue / pinia 分块。

## 4. 验证

| 项 | 命令 | 结果 |
| :--- | :--- | :--- |
| 后端全量 | `pytest tests -q` | **227 passed**（P0 后 215 + 新增 12） |
| 前端类型 | `npx vue-tsc --noEmit` | 0 错 |
| 前端单测 | `npx vitest run` | **53 passed** |
| 生产构建 | `npm run build` | 成功；milkdown 1.37MB、three 668KB 均为按需 chunk |
| 真实浏览器 | 注册作者 → 顶栏「工作台」→ 页面 | PASS：两个页签、右侧工作区、无报错遮罩 |

> **联网实机验证（2026-11-23）**：`github_trending(limit=5)` 解析出 5 条（owner/repo/描述/语言/今日 star 均正确）；`github_repo('vuejs/core')` 取到 README 2741 字符 + 28 个根目录条目；`github_repo('obra/superpowers')` README 14835 字符；`fetch_page('https://example.com')` 抽取正文 156 字符、标题与原文一致。`en.wikipedia.org` 在本机被重置连接 → 按「网络请求失败：ConnectError」降级，符合预期。
> 窄视口响应式为源码级实现（`matchMedia` + 互斥显隐 + 类型检查/单测通过），未做浏览器实机复验。

## 5. 风险与回滚

| 风险 | 处置 |
| :--- | :--- |
| GitHub HTML 结构变化导致趋势解析为空 | 返回 502 与明确提示；解析函数单测可快速校正 |
| GitHub API 未认证限流（60/h） | 12s 超时 + 错误提示；后续可加可选 token |
| 抓取被目标站拒绝/超时 | 中文错误提示，不阻塞其余功能 |
| 工作台误对访客可见 | 双重守卫：导航不渲染 + `BlogView` 监听纠正（`checking` 期间不判定） |
| 草稿污染知识库 | 固定 `public=false` + `source=ai` + `category=工作台`；作者需手动发布 |

## 6. 后续候选（P1.5 / P2）

1. 真向量后端评估（sqlite_vec 可选依赖，失败回退 bruteforce）。
2. 工作台能力补齐：可选 GitHub token、网页正文缓存落盘、定时趋势简报。
3. 列表 SQL 下推：先统一「列表读磁盘还是读 DB」的口径，再做缓存。
4. DSH 插件与 Electron 打包：等待外部契约/分发需求。
