# P0 上线可用 · 交付与验收记录

日期：2026-11-23 | 计划：`docs/process/stage-20261123-p0-launch-plan.md`
结论：**P0 全部条目已落地**。后端与缓存/配置类验收在本机完成；nginx / systemd / HTTPS 属 Linux 生产形态，以模板交付，`nginx -t`、`systemctl status` 需在目标机执行（本机为 Windows，无 systemd/nginx）。

## 1. 交付清单

| # | 事项 | 交付物 | 状态 |
| :-- | :--- | :--- | :--- |
| P0-1 | 根 README | `README.md` | ✅ |
| P0-2 | 环境变量样例 | `.env.example`（`.gitignore` 增 `!.env.example`） | ✅ |
| P0-3 | `no-store` 按路径分级 | `server/app/main.py` `_cache_control()` | ✅ |
| P0-4 | nginx 反代 | `deploy/nginx.conf`（HTTPS/HSTS/SPA fallback/gzip/10m/SSE） | ✅ 模板 |
| P0-5 | `documents` 2 条索引 | `server/app/db/database.py` | ✅ |
| P0-6 | CORS 白名单 + 可信代理 + 关闭在线文档 | `.env.example`、`config.py docs_enabled`、`main.py` | ✅ |
| P0-7 | 备份策略 + 恢复演练 | `deploy/backup.sh`、`deploy/README.md §7`、本记录 §4 | ✅ |
| P0-8 | systemd 守护 | `deploy/boke.service`（单 worker + Restart=always） | ✅ 模板 |
| P0-9 | 设置保存写盘放大 | `runtime_settings.set_many()` + `routers/settings.py` 5 处 PUT | ✅ |
| P0-10 | `db()` 重复 `ensure_dirs()` | `database.py` 进程内 `_dirs_ready` | ✅ |
| 附加 | 健康检查字段 | `/api/health` 增 `db` / `index`（保持 200 语义） | ✅ |
| 附加 | `factsource_roots()` 漏 `memory/` | `config.py` 新增 `memory_dir` 并纳入 ensure_dirs/factsource | ✅ |

## 2. 关键实现口径

- **缓存分级**：`/api/static/`、`/api/images/` → `public, max-age=604800`；`/assets/` → `public, max-age=31536000, immutable`；其它 `/api/**` → `no-store`；页面入口 → `no-cache`（协商缓存，发版即时生效）。nginx 对 `/api/images`、`/api/static` 用 `proxy_hide_header` 避免重复头。
- **在线文档**：`BOKE_DOCS_ENABLED=0` 时 `docs_url / redoc_url / openapi_url` 均为 `None`，`/api/docs`、`/api/openapi.json` 返回 404；默认仍为开启，不设变量即保持原行为。
- **索引定位**：`idx_documents_public_updated`、`idx_documents_category` 由 `init_db()` 幂等创建；`list_docs` 仍走磁盘扫描，**P0 无性能收益**，为 P1 SQL 下推预置。
- **目录检查**：`db()` 首次调用执行 `ensure_dirs()`，之后跳过；并发下最多多执行一次，幂等。
- **备份范围**：显式清单（kb/collect/domains/llmwiki/memory/music/images/avatars/showcase/eval + about/account/settings），排除 `boke.db`、`collect_md/`、`web_dist/`；`settings.json` 含 Key，备份权限 600。

## 3. 自动化验证

| 项 | 命令 | 结果 |
| :--- | :--- | :--- |
| 后端全量 | `pytest tests -q` | **215 passed**（原 207 + 新增 8） |
| 前端类型 | `npx vue-tsc --noEmit` | 0 错 |
| 前端单测 | `npx vitest run` | **53 passed** |
| 新增用例 | `tests/test_p0_ops.py` | 8 passed：缓存分级、health 字段、索引存在、docs 开关、`set_many` 单次写盘、`db()` 目录检查一次、memory 纳入事实源、`.env.example` 可入库 |

## 4. 恢复演练（本机实测）

1. 备份：`tar -czf p0-backup-20261123-0411.tar.gz`（事实源，38.8 MB；开发数据根无 `eval/`，脚本会跳过缺失项）。
2. 空目录解包还原 → `kb/**/*.md` 数量 **5 = 5**，目录名（偏好/技术/生活）无乱码。
3. 以还原目录启动 `uvicorn`（端口 8799，`BOKE_REBUILD_ON_STARTUP=1`）：
   - `/api/health` → `{"status":"ok","db":"ok","index":"done"}`
   - `/api/blog/posts` → `total=3`（与备份前公开文章数一致）
   - `/api/search?q=RAG&scope=public` → 1 条结果
4. 失败点：无。首次检索冷启动 111ms，热态 81ms。

## 5. 改造前性能基线（W0-3）

本机、还原库、单 worker：

| 接口 | 耗时 |
| :--- | :--- |
| `GET /api/blog/posts` | 22 ms |
| `GET /api/search?q=RAG&scope=public` | 81 ms（首调 111 ms） |

索引在本期不改变上述数字（见 §2），基线用于 P1 前后对照。

## 6. 未在本机验证的项

| 项 | 原因 | 目标机验收命令 |
| :--- | :--- | :--- |
| nginx 语法 / 深层路由 / 上传 5MB | 本机无 nginx | `nginx -t`；刷新 `/post/:id` 200；上传 5MB 图片 200 |
| HTTPS / HSTS / gzip | 无域名与证书 | `curl -I https://<域名>/assets/<hash>.js` |
| systemd 守护 / 自动拉起 | Windows 无 systemd | `systemctl status boke`；`kill` 后 3s 内恢复 |
| 生产 CORS / 真实 IP 限流 | 需经 nginx | 启动日志无 CORS 告警；连续失败限流按客户端 IP 生效 |

## 7. 回滚

| 层 | 做法 |
| :--- | :--- |
| 缓存头 | 恢复 `security_headers` 中 `Cache-Control: no-store` 单行 |
| 设置写盘 | 调用改回 `runtime_settings.set()`（原函数保留未改） |
| 目录检查 | 删除 `_dirs_ready` 判断 |
| 索引 | `DROP INDEX idx_documents_public_updated; DROP INDEX idx_documents_category;` |
| 文档开关 | 删除 `BOKE_DOCS_ENABLED` 即回到默认开启 |
| 前端产物 | `web_dist.prev` 秒级回滚 |
