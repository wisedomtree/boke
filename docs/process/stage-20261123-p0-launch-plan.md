# 阶段任务卡：P0 上线可用开发计划 v1.0

> 依据：`AGENTS.md` 项目记忆协议 + 正式项目 / 迭代模式。
> 输入：`docs/process/acceptance-checklist_v1.0.md`、`docs/design/deployment-and-performance-roadmap_v1.0.md`、`docs/design/performance-high-low-frequency_v0.1.md`、`docs/design/2-architecture/current-architecture_v1.0.md`。
> 定位：本卡只做「施工拆解 + 验收口径 + 待确认项」，设计结论以既有设计文档与代码注释为准。
> 日期：2026-11-23

---

## 0. 一句话结论

本期**不迁库、不改表结构、不引入新依赖**：只清掉 7 个上线阻塞项 + 3 项零风险后端收敛，交付形态是「单机 nginx(HTTPS) + 回环 uvicorn 单 worker + Markdown 事实源可重建」的可用站点。

---

## 1. 范围

### 1.1 本期做（P0）

| # | 事项 | 来源 | 交付物 |
| :-- | :--- | :--- | :--- |
| P0-1 | 根目录 README（定位 / 启动 / 目录导览 / 配置表） | 清单 C-2 | `README.md` |
| P0-2 | 环境变量样例（全部 `BOKE_*`，标注必改） | 清单 C-3 | `.env.example` |
| P0-3 | `no-store` 按路径分级 | 清单 D-5 | `main.py` 中间件改造 |
| P0-4 | nginx 反代：HTTPS + SPA fallback + gzip + 请求体上限 | 清单 D-1/D-2 | `deploy/nginx.conf` |
| P0-5 | `documents` 索引补齐（为 P1 下推预置） | 清单 C-5 | `database.py` |
| P0-6 | CORS 白名单 + 可信代理 + 关闭在线文档 | 清单 D-6 | 配置与部署注入 |
| P0-7 | 备份策略 + 恢复演练 | 清单 E-P0 | `deploy/backup.sh` + 演练记录 |
| P0-8 | 进程守护（systemd，单 worker，Restart=always） | 清单 D-1 | `deploy/boke.service` |
| P0-9 | 设置保存写盘放大（9~11 次 → 1 次） | 路线图 §3 | `runtime_settings.py` 增 `set_many()` |
| P0-10 | `db()` 内重复 `ensure_dirs()`（每次 10 次 mkdir） | 路线图 §5.4 | `database.py` 进程内一次性判定 |

### 1.2 本期明确不做

| 不做项 | 理由 | 何时做 |
| :--- | :--- | :--- |
| PostgreSQL / Redis / 多 worker / Docker 编排 | 单作者个人站，写并发≈0；换库收益为负（迁移成本 > 收益） | 触发条件见路线图 §6 |
| 表重命名 / 表合并 / 补外键约束 | 存量库有孤儿 `chunks`，补约束需先清数据；改名会破坏可重建索引的兼容性 | P2，先清孤儿数据 |
| admin / RBAC 三档角色 | 现有 author/reader 已覆盖「站主 / 访客」全部场景 | 出现第二作者时 |
| 博客列表 SQL 分页 | 会造成「事实源在 MD、列表读 DB」的双读路径，需先统一 | P1 |
| 向量 ANN（sqlite_vec / LanceDB） | chunk < 5k 时暴力余弦可接受 | P1，规模触发 |
| 聚合接口 TTL 缓存 | 单用户 QPS 极低，收益小于复杂度 | P1 |
| rerank / Prompt 注入隔离 / 统一响应 envelope / 软删除 / Key 掩码 | 均为质量项，不阻塞上线 | P2 |
| 前端分包与首屏优化（`manualChunks` 扩项、hljs CSS 异步、KbView 按需挂载） | **ROI 最高的性能项，但不是上线阻塞**；上线后第一轮就做 | P1 首位 |
| 移动端适配 | 不在本期验收口径内 | 另行立项 |

> 判断依据：本项目是**单作者、读多写一、公网只读为主**的站点。上线阻塞项集中在「对外暴露形态」（缓存、CORS、HTTPS、守护、备份），而不在数据库容量或并发。先按最小代价把站点安全地跑起来，再谈体验优化。

---

## 2. 已确认决策

| # | 决策 | 结论 | 对计划的影响 | 反转条件 |
| :-- | :--- | :--- | :--- | :--- |
| 1 | 数据库路线 | 单机 SQLite + 单 worker | 不写迁移脚本、不做连接池、不做读写分离；`uvicorn --workers 1` 写死进 unit 文件 | 多实例 / 写并发 > 10/s / 需在线备份 |
| 2 | 本期范围 | 只做 P0 上线可用 | P1/P2 只列不实施，避免范围蔓延 | 上线验收通过后 |
| 3 | 数据模型 | 只做增量变更（加列/加索引/加新表，不改名不合并） | 本期实际只加索引，零列变更 | 需重构表关系时 |
| 4 | 权限模型 | 维持 author / reader 两角色 | 不新增中间件、不改 `require_author` 链路 | 出现多人协作写权限 |

---

## 3. 现状事实基线（开工前锁定，均可核实）

| 事实 | 证据 |
| :--- | :--- |
| 29 张实体表 + `fts5_docs` / `fts5_wiki_raw` 两张虚拟表 | [database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L10-L407) |
| `documents` 仅有 `idx_documents_title` 一个索引 | 同上 `L31` |
| 博客列表 `list_docs` **完整走磁盘 `rglob("*.md")` + frontmatter 解析，不查 `documents` 表** | [personal_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/personal_service.py#L265-L291) |
| 全局中间件对**所有响应**写 `Cache-Control: no-store` | [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L57-L68) |
| `/api/docs`、`/api/openapi.json` 在 `FastAPI()` 构造时写死开启 | [main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L53-L54) |
| CORS 默认 `["*"]`，仅在非本机时打日志告警 | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L61-L64)、[main.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/main.py#L71-L79) |
| `trusted_proxies` 已存在但默认为空 | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L145-L147) |
| `db()` 每次调用都执行 `ensure_dirs()`（10 次 `mkdir`） | [database.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/db/database.py#L420-L432) + [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L149-L162) |
| `factsource_roots()` **未包含 `memory/`**（但记忆 MD 是事实源） | [config.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/config.py#L164-L168)、[memory_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/memory_service.py#L57-L59) |
| `settings.json` 含 `llm_keys` 明文，且被 `git_service` 的忽略清单排除 | [runtime_settings.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/runtime_settings.py#L17)、[git_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/git_service.py#L27) |
| 根目录无 README、无 `.env.example`、无 `deploy/` | 目录实测 |
| 基线：后端 `pytest` 207 passed、前端 `vitest` 53 passed | 2026-11-23 实测 |

---

## 4. 数据模型与建表计划

### 4.1 结论

**P0 不加表、不加列，只加 2 条索引。** 理由是本期所有阻塞项都不需要新字段：缓存分级靠中间件、CORS 靠环境变量、备份靠文件系统、守护靠 systemd。

### 4.2 索引 SQL（追加在 `_SCHEMA` 的 `idx_documents_title` 之后）

```sql
-- 博客列表真实查询形态：WHERE public=1 ORDER BY updated_at DESC
CREATE INDEX IF NOT EXISTS idx_documents_public_updated
    ON documents(public, updated_at DESC);
-- 分类筛选（服务端下推与后台统计共用）
CREATE INDEX IF NOT EXISTS idx_documents_category
    ON documents(category);
```

- 新库：`CREATE TABLE` 时同步建好。
- 存量库：`CREATE INDEX IF NOT EXISTS` 在 `init_db()` 的 `executescript` 中幂等生效，**不需要写 `_migrate()` 分支**。
- 外键约束：**本期不补**。`post_comments` / `domain_members` / `documents` 在代码注释里已明确是「软引用不建外键」——`documents` 表会被整表清空重建（[personal_service.py](file:///g:/.A-progect-File/traecode/project/boke0.1/server/app/knowledge/personal_service.py#L505)），级联会连带清空业务数据；`chunks` 亦存在历史孤儿行。

### 4.3 必须说明的偏差：索引在 P0 拿不到收益

清单把「补 `documents` 索引」列为 P0 性能项，但按当前代码核实：

1. 博客列表**根本不查 `documents`**，而是 `rglob` 扫盘 + 解析 frontmatter 后在 Python 里过滤、排序、切片（`personal_service.py` L265-L291）。所以索引对列表页 **0 收益**。
2. 个人层关键词检索走 `LIKE '%token%'`，**前导通配符无法使用 B-tree 索引**。

因此这两条索引的正确定位是「**为 P1 的 SQL 下推预置**」，不是 P0 的性能解药。P0 真正的性能收益在 §8.1 的缓存与写盘两项。这里如实标注，避免计划给出不可兑现的预期。

### 4.4 迁移机制与回滚

| 项 | 做法 |
| :--- | :--- |
| 迁移方式 | 沿用 `init_db()`：`executescript(_SCHEMA)` + `_migrate()` 判缺列 |
| 是否引入 `schema_version` 表 | **本期不引入**。本期零列变更，`PRAGMA table_info` 判缺列已足够；版本表在 P1 出现真正的列变更时再补，避免为假设需求加表 |
| 回滚 | `DROP INDEX idx_documents_public_updated; DROP INDEX idx_documents_category;` 无数据影响 |
| 兜底 | `boke.db` 是可重建派生索引，最坏情况删库重启重建 |

---

## 5. 数据管理与备份

### 5.1 三层数据分类

| 层 | 位置 | 事实源？ | 备份 | 说明 |
| :--- | :--- | :--: | :--: | :--- |
| 记录 | `kb/**/*.md` | ✅ | ✅ | 博客 = 其中 `public` 子集 |
| 收集原始 | `collect/**` | ✅ | ✅ | 原始文件只读 |
| 收集 Markdown | `collect_md/**` | ❌ 派生 | ❌ | 可重新归一化 |
| 域 | `domains/*.md` | ✅ | ✅ | 承载 pinned / 谱系 |
| LLMwiki | `llmwiki/raw/**`、`llmwiki/wiki/**` | ✅ | ✅ | |
| 记忆 | `memory/<scope>/*.md` | ✅ | ✅ | **`factsource_roots()` 漏了它，见 5.2** |
| 账号 / 关于 | `account.md`、`about.md` | ✅ | ✅ | |
| 音乐 | `music/**` + `lrc` | ✅ | ✅ | 体积大，可单独低频备份 |
| 媒体 | `avatars/**`、`images/**` | ✅ | ✅ | 上传物不可再生 |
| 评测集 | `eval/set.json` | ✅ | ✅ | 人工校准过，丢了要重做 |
| 运行时设置 | `settings.json` | ✅ | ✅ | **含 `llm_keys` 明文**，权限 600 |
| 数据库 | `boke.db` | ❌ 派生 | ❌ | 可重建 |
| 前端产物 | `web_dist/**` | ❌ 构建物 | ❌ | 随版本重新构建 |

### 5.2 备份策略

- 形态：`tar.gz` 打包上述事实源；日志类（`page_views` / `rebuild_logs` / `ai_call_logs`）不备份。
- 节奏：每日一次，保留 7 份；每周一次全量，保留 4 份。
- 排除：`boke.db`、`web_dist`、`collect_md`、`.git`、`__pycache__`。
- `settings.json` 单独加密或单独存放：它是唯一含密钥的文件，且已被 git 忽略清单排除，**不能只依赖 git 备份**。
- 若要备份 `boke.db` 加速恢复：用 `sqlite3 boke.db ".backup out.db"`，**不要直接 `cp`**——WAL 模式下拷贝可能不一致。

**本期必须修的一处定义**：`factsource_roots()` 当前返回 `kb / collect / domains / llmwiki / account / about`，缺 `memory/`、`music/`、`avatars/`、`images/`、`eval/`。备份脚本若照它实现会漏数据。建议本期直接把 `memory/` 补进 `factsource_roots()`（一处定义同时修正 git 版本化范围），备份脚本以「显式清单」为准、不依赖该函数做唯一来源。

### 5.3 恢复演练（P0 验收项，不能省）

1. 空数据根 → 还原事实源 → 启动服务。
2. 校验：`document` 数量与备份前一致；抽查 3 篇公开文章可读；执行 1 次检索有结果；`/api/health` 正常。
3. 结果写入 `docs/process/` 变更记录（含耗时与失败点）。

### 5.4 生命周期

`page_views` 已有保留期清理（`stats_service.cleanup`）。`rebuild_logs` / `ai_call_logs` / `admin_audit_logs` 无清理策略，长期增长缓慢，**本期不处理**，P1 统一加保留窗口。

---

## 6. 文件结构与新增文件落位

### 6.1 原则

不新增目录层级。唯一例外是 `deploy/`（已确认，见 §12）——部署产物不属于 `docs/`（不是文档）也不属于 `server/`（不是源码），塞进任意一侧都会让目录职责失真。

### 6.2 新增文件

| 文件 | 目录 | 职责 |
| :--- | :--- | :--- |
| `README.md` | 根 | 定位 / 架构一句话 / 本地启动 / 目录导览 / 配置项表 |
| `.env.example` | 根 | 全部 `BOKE_*` 变量样例 + 必改标记 |
| `deploy/nginx.conf` | `deploy/` ★ | HTTPS、SPA fallback、`/assets` 强缓存、`/api` 反代、gzip、`client_max_body_size` |
| `deploy/boke.service` | `deploy/` ★ | systemd unit：单 worker、`EnvironmentFile`、`Restart=always` |
| `deploy/backup.sh` | `deploy/` ★ | 事实源打包 + 保留策略 |
| `deploy/README.md` | `deploy/` ★ | 逐步命令手册（清单 D-2 的补充） |

### 6.3 修改文件

| 文件 | 改动 |
| :--- | :--- |
| `server/app/main.py` | `no-store` 分级；`docs_url/openapi_url` 按开关给 `None`；`/api/health` 增 `db`/`index` 字段（附加，不改 200 语义） |
| `server/app/config.py` | 新增 `docs_enabled`（`BOKE_DOCS_ENABLED`，默认开）；`factsource_roots()` 补 `memory/` |
| `server/app/db/database.py` | 追加 2 条索引；`db()` 的 `ensure_dirs()` 改进程内一次性 |
| `server/app/runtime_settings.py` | 新增 `set_many(items: dict)`，一次读 + 一次写盘 |
| `server/app/routers/settings.py` | 各 `PUT` 由多次 `set()` 改为一次 `set_many()` |
| `server/tests/test_p0_ops.py` ★ | 覆盖缓存头分级、`set_many` 单次写盘、`docs_enabled=False` 时 404 |

---

## 7. P0 任务分解

标注：`★` 新建文件；其余为修改既有文件。M1→M4 为里程碑，不是时间估算。

### W0 基线锁定

| 任务 | 动作 | 验收 |
| :-- | :--- | :--- |
| W0-1 | 跑一遍 `pytest` / `vitest` / `vue-tsc` 并记录数字 | 207 / 53 / 0，与清单一致 |
| W0-2 | 备份当前数据根（含 `settings.json`） | 得到一个可还原的 tar.gz |
| W0-3 | 记录 `/api/blog/posts`、`/api/search` 的改造前响应耗时作为基线（**索引在本期无收益，不用 EXPLAIN 做前后对照**） | 基线数据写入验收记录 |

### M1 后端零风险收敛

| 任务 | 改动点 | 验收 | 回滚 |
| :-- | :--- | :--- | :--- |
| M1-1 | `no-store` 分级：仅 `/api/**` 与页面入口保持 `no-store`；`/api/static/*` 改 `public, max-age=604800`；`/api/images/*` 同上；`/assets/*` 交由 nginx | `curl -I` 三类路径头正确；刷新深层路由不 404 | 恢复中间件原两行 |
| M1-2 | `set_many()`：`runtime_settings` 增批量写；`settings.py` 各 `PUT` 改用它 | 保存一次设置，`settings.json` 的 `write` 次数由 9~11 降为 1（用文件 mtime 或桩计数断言） | 保留原 `set()` 不改，回滚即改回调用 |
| M1-3 | `db()` 去重 `ensure_dirs()`：模块级 `_dirs_ready` 标志，首次调用后跳过 | 单测断言连续两次 `db()` 只触发一次 `mkdir` | 删标志判断 |
| M1-4 | `docs_enabled` 开关：`BOKE_DOCS_ENABLED=0` 时 `/api/docs`、`/api/openapi.json` 均 404 | 两种取值各测一次 | 默认值保持 `True`，不设变量即恢复原状 |
| M1-5 | 追加 2 条索引 | `PRAGMA index_list(documents)` 可见；旧库启动后自动建 | `DROP INDEX` |
| M1-6 | `/api/health` 附加 `db`、`index` 字段 | 老客户端字段不变，新字段可读 | 删除附加字段 |

### M2 部署形态

| 任务 | 改动点 | 验收 | 回滚 |
| :-- | :--- | :--- | :--- |
| M2-1 | `deploy/nginx.conf`：443 + HSTS、`try_files $uri $uri/ /index.html`、`/assets/` `immutable` + 1y、`index.html` `no-cache`、`/api/` 反代、gzip、`client_max_body_size 10m` | `nginx -t` 通过；深层路由刷新 200；上传 5MB 图片成功 | 保留旧配置备份，`nginx -s reload` |
| M2-2 | `deploy/boke.service`：`--workers 1`、`--host 127.0.0.1`、`EnvironmentFile`、`Restart=always` | `systemctl status` active；杀进程后自动拉起 | `systemctl disable` |
| M2-3 | 环境注入：`BOKE_ALLOW_ORIGINS`、`BOKE_TRUSTED_PROXIES`、`BOKE_DOCS_ENABLED=0`、`BOKE_DATA_ROOT` | 启动日志无 CORS 告警；限流按真实客户端 IP 生效 | 改回变量 |
| M2-4 | `web_dist` 落位：`npm run build` 后把 `web/dist/*` 拷贝到 `$BOKE_DATA_ROOT/web_dist`（**不在仓库内**） | 根路径返回前端页面而非 404 | 保留 `web_dist.prev` 目录用于秒级回滚 |

### M3 文档与凭据

| 任务 | 改动点 | 验收 |
| :-- | :--- | :--- |
| M3-1 | `README.md` | 新人照做能起本地环境（前端 `npm i && npm run dev`；后端 `.venv` + `uvicorn`） |
| M3-2 | `.env.example` | 覆盖 `config.py` 全部 `BOKE_*`，必改项标 `# REQUIRED` |
| M3-3 | 是否引入 `python-dotenv` | **不引入**。`.env.example` 仅作文档样例，生产由 systemd `EnvironmentFile=` 注入，本地由 shell 注入；保持零新依赖 |

### M4 数据保护

| 任务 | 改动点 | 验收 |
| :-- | :--- | :--- |
| M4-1 | `factsource_roots()` 补 `memory/` | 断言返回包含 memory |
| M4-2 | `deploy/backup.sh` + 保留策略 | 跑一次产出 tar.gz，体积合理，内容含全部事实源 |
| M4-3 | 恢复演练 | 按 §5.3 全流程走通并记录 |

### M5 验收

按 §9 全量执行，输出一份验收记录。

---

## 8. 性能 / 安全 / 稳定 专项

### 8.1 性能

| 项 | 现状 | 本期动作 | 预期 |
| :--- | :--- | :--- | :--- |
| 静态资源缓存 | 全部 `no-store`，二次访问全量重下 | `no-store` 分级 + nginx `immutable` | **本期最大收益**：二次访问 JS/CSS 命中本地缓存 |
| 上传图片缓存 | `no-store` | `public, max-age=604800` | 同上 |
| 设置保存写盘 | 一次保存触发 9~11 次全量读写 | `set_many()` | 写盘 9~11 → 1 |
| `db()` 目录检查 | 每次连接 10 次 `mkdir` | 进程内一次性 | 高频路径省 10 次 syscall |
| `documents` 索引 | 仅 `title` | 追加 2 条 | **本期≈0**，为 P1 下推预置（见 §4.3） |
| 博客列表扫盘 | `rglob` 全量 + frontmatter 解析 | **不做** | 百篇量级可接受；P1 再做下推或缓存 |
| 向量检索 | 全量暴力余弦 | **不做** | chunk < 5k 可接受；P1 做 ANN |

明确不做（P1）：博客 SQL 分页、聚合 TTL 缓存、向量 ANN、前端分包与首屏优化。其中**前端分包 ROI 最高**，列为 P1 第一项。

### 8.2 安全

| 项 | 本期动作 | 不做的后果 |
| :--- | :--- | :--- |
| CORS | 生产设 `BOKE_ALLOW_ORIGINS=https://你的域名` | 任意站点可调 API（凭据在 header，风险可控但不应留） |
| 可信代理 | 生产设 `BOKE_TRUSTED_PROXIES=127.0.0.1` | 限流把 nginx 当唯一客户端 → 全员共享配额，或 `X-Forwarded-For` 被伪造绕过 |
| 在线文档 | `BOKE_DOCS_ENABLED=0` | `/api/docs` 公网可读，暴露全部接口形态 |
| 请求体上限 | nginx `client_max_body_size 10m` | nginx 默认 1m，**8MB 上传限制形同虚设，用户传图直接 413** |
| 监听面 | uvicorn 仅 `127.0.0.1`，只暴露 443 | 直连 8765 绕过 HTTPS 与限流 |
| 传输 | HTTPS + HSTS | 明文传输 token |
| 上传 | 已有 8MB + 内容嗅探 + 扩展名一致性 + SVG 消毒 | 保持 |
| XSS | 前端 DOMPurify + 后端 CSP 已有 | 保持 |
| Key 回显 | **不做**（P1）。风险限作者本人浏览器 | 仅作者可访问；P1 改掩码 + 独立重置接口 |

### 8.3 稳定

| 项 | 本期动作 |
| :--- | :--- |
| 进程 | systemd `Restart=always`，单 worker（SQLite 单写者，多 worker 会并发重建索引） |
| 启动重建 | **保持 `rebuild_on_startup=True`**。它是 daemon 线程、不阻塞启动；单 worker 下不存在多进程并发重建问题。只有将来上多 worker 才需要置 0（与路线图 §1.3 第 6 条的条件对应，不盲目套用） |
| 日志 | 走 stdout 交 journald，**不接线 `log_file`**——避免自造轮转逻辑（清单把日志轮转列 P1，systemd 场景下 journald 已覆盖） |
| 健康检查 | `/api/health` 附加 `db`（`PRAGMA quick_check` 或轻量写探针）、`index`（最新 `index_meta` 状态）；**不改 200 语义**，避免误触发重启 |
| 备份 | §5.2，含恢复演练 |
| 回滚 | 前端保留 `web_dist.prev`；后端保留上一版代码 + 可重建的 `boke.db` |
| 故障隔离 | 已有：`with_retry` + 熔断 + Agent 回退 demo + 评测集缺失降级，本期保持 |

---

## 9. 验收基线与命令

```powershell
# 1 后端全量
cd server
.\.venv\Scripts\python.exe -m pytest tests -q          # 期望 ≥ 207 passed

# 2 前端
cd web
npx vue-tsc --noEmit                                    # 期望 0 错
npx vitest run                                          # 期望 ≥ 53 passed

# 3 索引预置验证（仅确认建索引成功，P0 无性能验收含义）
#   在 boke.db 上执行
#   EXPLAIN QUERY PLAN SELECT id FROM documents WHERE public=1 ORDER BY updated_at DESC;

# 4 缓存头（生产 nginx 后）
curl.exe -I https://<域名>/assets/<hash>.js             # 期望 immutable, max-age=31536000
curl.exe -I https://<域名>/                              # 期望 no-cache
curl.exe -I https://<域名>/api/health                    # 期望 no-store

# 5 上传上限（经 nginx）
#   上传一张 5MB 图片，期望 200 而非 413

# 6 健康检查
curl.exe https://<域名>/api/health                      # 期望 status=ok + db/index 字段
```

**DoD（完成定义）**：上述 6 组全绿；恢复演练记录归档；README 能让陌生环境跑起来；无新增依赖。

---

## 10. 风险登记

| 风险 | 影响 | 缓解 |
| :--- | :--- | :--- |
| `no-store` 分级误伤 SPA 入口 | 发版后用户卡在旧页面 | `index.html` 用 `no-cache`（协商缓存），资源用 hash + `immutable` |
| nginx 未配请求体上限 | 图片上传 413，看起来像后端 bug | 写进 `nginx.conf` 模板并进验收项 |
| 未配 `BOKE_TRUSTED_PROXIES` | 登录限流误伤全体 / 可被绕过 | `deploy/README.md` 标注为必配项 |
| `web_dist` 在数据根下 | 部署漏拷 → 根路径 404，只剩 API | 部署手册把「构建 → 拷贝到 `$BOKE_DATA_ROOT/web_dist`」列为固定步骤 |
| 索引预期落空 | 改完列表页没变快，误判为失败 | §4.3 已写明「本期≈0，P1 兑现」 |
| 备份未演练 | 备份等于没有 | §5.3 恢复演练列为 P0 验收项 |
| `settings.json` 只靠 git 备份 | 密钥配置丢失 / 泄露 | 单列备份 + 权限 600 + 不进版本库 |
| 多 worker 误配 | SQLite 并发重建索引 | unit 文件写死 `--workers 1` |

---

## 11. 后续阶段预告（不在本期实施）

- **P1**：前端分包与首屏优化（`manualChunks` 扩 milkdown/vditor/lenis、hljs CSS 异步、`KbView` 按需挂载）→ 博客列表 SQL 下推或加 mtime 失效缓存 → 聚合接口 TTL 缓存 → 向量 ANN → 日志落盘轮转 → 部署手册补 Docker 方案。
- **P2**：rerank、Prompt 注入隔离、统一响应/错误码、软删除与回收站、Key 掩码、评测入 CI、`schema_version` 版本化迁移、清理孤儿 `chunks` 后补外键。

---

## 12. 已确认事项（原待确认 3 项，均已拍板）

| # | 事项 | 结论 | 影响面 |
| :-- | :--- | :--- | :--- |
| 1 | 新增 `deploy/` 目录 | **采纳**。部署产物放根目录会污染仓库，放 `docs/` 会违背「文档目录」职责，放 `server/` 会混淆源码与运维 | 仓库层级 +1 |
| 2 | 新增 `BOKE_DOCS_ENABLED` 开关并在生产关闭 `/api/docs` | **采纳**。当前写死开启，只能改代码关；加一个布尔开关成本极低 | 后端 `config.py` + `main.py` 各一处 |
| 3 | `factsource_roots()` 补 `memory/` | **采纳**。记忆 MD 是事实源，当前未纳入 git 版本化与备份范围，属数据丢失风险 | 一处定义，同时影响 git 与备份口径 |

> 三项均按建议执行，本计划无阻塞项，可直接进入 W0 实施。

---

## 13. 自审记录（2026-11-23）

| # | 发现 | 处理 |
| :-- | :--- | :--- |
| 1 | W0-3 原要求导出 `EXPLAIN QUERY PLAN` 做前后对照，但 §4.3 已论证索引在本期无收益，两者自相矛盾 | 已改为「记录 `/api/blog/posts`、`/api/search` 响应耗时基线」 |
| 2 | M2-4 只写了「拷贝产物」，漏了构建步骤 | 已补 `npm run build` |
| 3 | §9 的 EXPLAIN 项容易被当成性能验收 | 已标注「仅确认建索引成功，P0 无性能验收含义」 |
| 4 | 计划假设 nginx 反代，但未说明「若不用 nginx 直连」的退化路径 | 风险已在 §10 覆盖（uvicorn 仅回环）；直连部署不在本期验收口径 |
| 5 | `factsource_roots()` 漏 `memory/` 已核实（`config.py` L164-168），另漏 `music/`、`avatars/`、`images/`、`eval/` | 备份脚本按 §5.1 显式清单实现，不依赖该函数做唯一来源 |

