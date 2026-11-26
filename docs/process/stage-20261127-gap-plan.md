# 阶段任务卡：差距收口与工程化补强（2026-11-27）

> 目标：以 `requirements-boke-v2.0.md`（V2.2）与 `acceptance-checklist_v1.0.md`（v1.6）为口径，把仍为 ❌ / ⚠️ 的验收项逐项收口；不改动已确认的架构取舍。
> 基线：`pytest` 274 passed / `vitest` 84 passed / `vue-tsc` 0 错 / `vite build` 通过。
> 约束：单机 SQLite + 单 worker；不引入 Redis / PG / 外部向量库 / 多 Agent；治理类开关归后端运行时配置。

## 1. 差距清单（按验收编号，证据来自当前代码）

| 编号 | 项 | 当前判定 | 差距 | 处置 |
| :--- | :--- | :--: | :--- | :--- |
| A-8 | 检索 / RAG / 直调模型边界 | ⚠️ | 约定散落在代码里，无集中文档 | 新增 `docs/design/2-architecture/retrieval-boundaries_v1.0.md`，并在需求 / INDEX 挂指针 |
| B-3 | 向量索引（sqlite_vec 阶段 B） | ⚠️ | 条件触发（chunks>5000 或 P95>300ms），当前未触发 | 不实施；保留触发条件并在边界文档写明 |
| B-4 | rerank | ⚠️ | 无重排 | 待对齐：轻量启发式重排（无新增依赖）可选 |
| B-9 | 成本 / 延迟观测 | ⚠️ | 有明细与 bench，缺聚合视图 | 与 D-7 合并：新增只读聚合接口 `GET /api/eval/ops-summary`（作者） |
| C-4 | Key 不回显 | ⚠️ | `GET /api/settings/ai` 返回明文 key | 待对齐：改为掩码 + `has_key`，写入时「空 key 表示不修改」 |
| C-7 | 软删除 | ⚠️ | 文档物理删除 | 待对齐：最小方案 = 文档加 `deleted_at` + 回收站恢复；或维持现状并写入决策 |
| C-8 | 统一响应 / 错误码 | ⚠️ | `{detail}` 裸返回，无错误码表 | 待对齐：轻量方案 = 错误码表 + `detail` 统一结构；全量 envelope 影响面大 |
| C-10 | 一键演示 | ❌ | 无脚本 / 种子数据 | 新增 `scripts/demo.ps1`（建数据根 → 种子 → 起服务）与 `python -m app.cli.main seed-demo` |
| D-1 | Docker | ⚠️ | 无 Dockerfile / compose | 新增 `Dockerfile` + `docker-compose.yml` + `.dockerignore`，本机实测构建与健康检查 |
| D-4 | 性能基线 | ❌ | 无实测数字 | 用 `bench` 与真实服务采集，把数字写进验收清单 D-4 / D-7 |
| D-7 | 可量化数据 | ⚠️ | 数据源齐全，未汇总 | 由 B-9 聚合接口 + 命令一键输出，写入验收清单 |
| ADR-80 | 前端工具链升级 | ⬜ | Vite 5 / vitest 3 等未升级 | 单独一轮处理，不在本阶段动（破坏性大，收益与风险不成比例） |

## 2. 范围与取舍

**本阶段做（低风险、可验证）**

1. A-8：新增检索边界文档（全文 / RAG / 直调模型三条路径的判定与降级）。
2. C-10：演示脚本 + 演示种子命令，一条命令起可看的数据。
3. D-1：Docker 单镜像（前端构建产物 + 后端），compose 挂数据卷；本机 `docker build` 验证。
4. B-9 / D-7：只读聚合接口 + CLI 输出，实测数字回填验收清单。
5. D-4：采集首屏无关的后端热路径（`/api/search`、`/api/blog/posts`、`/api/agent/ask` 首 token 若可用）并记录实测值。

**本阶段不做（保持既有决策）**

- sqlite_vec 阶段 B（未触发条件）、DSH 插件、通用 `web_search`、Electron 打包、Agent P2/P3、Knowledge Evolution P2–P4、Planner / 检查点。
- 前端工具链升级（ADR-80），另行排期。

**已对齐并纳入本阶段（2026-11-27 用户确认）**

- C-4 Key 掩码：`GET /api/settings/ai` 只返回掩码 + `has_key`；写入时空 key 表示不修改。
- C-7 最小软删除：`documents.deleted_at` + 回收目录 + 恢复接口 + 设置页回收站入口。
- C-8 只加错误码表：`detail` 统一为 `{code, message}`，成功响应结构不变。
- B-4 启发式 rerank：按查询词覆盖 / 标题命中 / 片段紧邻度二次打分，可开关、默认开。

## 3. 任务分解

| # | 任务 | 交付物 | 验证 |
| :--- | :--- | :--- | :--- |
| G-1 | 检索边界文档 | `docs/design/2-architecture/retrieval-boundaries_v1.0.md` | 文档审阅；需求 §A5 挂指针 |
| G-2 | 演示脚本与种子 | `scripts/demo.ps1`、`app/cli/main.py` 新增 `seed-demo` | 在临时数据根执行，服务能起、首页有内容 |
| G-3 | Docker | `Dockerfile`、`docker-compose.yml`、`.dockerignore` | `docker build` + `docker run` + `/api/health` |
| G-4 | 聚合观测 | `GET /api/eval/ops-summary` + CLI `metrics` 输出 | 单测覆盖字段；实跑输出数字 |
| G-5 | 基线采集 | 验收清单 D-4 / D-7 回填 | `bench` 与 curl 实测值 |
| G-6 | 契约整改（按对齐结果） | 视选择而定 | 相应单测 + 前端类型检查 |

## 4. 验收命令

```powershell
cd server
.\.venv\Scripts\python.exe -m pytest tests -q

cd ..\web
npx vue-tsc --noEmit
npx vitest run
npm run build

# 演示与部署
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -DataRoot .boke-data-demo
docker build -t boke:local .
docker run --rm -p 8765:8765 -v ${PWD}\.boke-data-demo:/data boke:local
curl.exe http://127.0.0.1:8765/api/health
```

## 5. 实施结果（2026-11-27）

| 编号 | 状态 | 落点 |
| :--- | :--: | :--- |
| A-8 | ✅ | `docs/design/2-architecture/retrieval-boundaries_v1.0.md` |
| B-4 | ✅ | `search_service._heuristic_rerank`（`rerank_enabled` 默认开） |
| B-9 / D-7 | ✅ | `GET /api/eval/ops-summary` + `cli metrics` |
| C-4 | ✅ | `settings.py` `_mask_llm_key` / `_merge_llm_keys`；前端保持空值不覆盖 |
| C-7 | ✅ | `doc_trash` 表 + `kb_trash/` + `/api/kb/trash*` + 设置回收站区块 |
| C-8 | ✅ | `app/errors.py` + `install_error_handlers` + 前端 `ApiError.code` |
| C-10 | ✅ | `scripts/demo.ps1`（复用 `seed`） |
| D-1 | ⚠️ | `Dockerfile` / `docker-compose.yml` / `deploy/docker-entrypoint.sh` / `.dockerignore`；本机无 Docker 守护进程，未实测构建 |
| D-4 | ✅ | `bench --repeat 7`：health 1.9/2.4ms、列表页 2.2/2.7ms、unified search 8.6/9.2ms（本机开发数据根） |
| 顺带修复 | ✅ | 检索元数据 NULL `category/domain` 触发 Pydantic 校验失败；`seed` 的 demo collect 元组与账号 `links` 类型漂移（C-10 实测时暴露） |

验证：pytest 281（+7：回收站 3、rerank/汇总/演示种子 4）、vitest 84、`vue-tsc` 0 错、`vite build` 成功；运行中服务已实测 401/405 返回新错误结构；`seed` 在空数据根跑通（顺带修复 demo collect 元组与账号 links 两处漂移）。

## 6. 风险

- Docker 构建需拉取基础镜像，网络受限时可能失败；失败则保留文件并在验收清单标注「本机未实测」。
- 性能数字受本机硬件影响，只作为量级参考，验收清单注明采集环境。
- 契约类整改（C-4 / C-7 / C-8）会触碰前端与既有测试，必须先对齐再动。
