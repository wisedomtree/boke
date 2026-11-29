# Boke 部署手册（nginx + systemd + 备份）

本手册对应 P0「上线可用」形态：**单机 nginx(HTTPS) + 回环 uvicorn 单 worker + Markdown 事实源可重建**。
文件：`nginx.conf`（反代与静态托管）、`boke.service`（进程守护）、`backup.sh`（事实源备份）。

## 0. 前置

- Linux（systemd）、Python 3.11+、Node.js 18+（仅构建机需要）、nginx、certbot（HTTPS）
- 一个域名已解析到服务器；开放 80/443
- 系统用户与目录（示例）：

```bash
sudo useradd -r -m -s /usr/sbin/nologin boke
sudo mkdir -p /srv/boke/data
sudo chown -R boke:boke /srv/boke
```

> `BOKE_DATA_ROOT` 不建议放仓库内：数据与代码分离，备份与 git 互不干扰。

## 1. 安装代码与依赖

```bash
sudo -u boke git clone <repo> /srv/boke
cd /srv/boke
sudo -u boke python3.11 -m venv server/.venv
sudo -u boke server/.venv/bin/pip install -r server/requirements.txt
```

## 2. 配置环境变量

```bash
sudo -u boke cp .env.example /srv/boke/.env
sudo -u boke chmod 600 /srv/boke/.env
sudo -u boke vi /srv/boke/.env
```

生产必改（与 `.env.example` 中的 [REQUIRED] 对应）：

| 变量 | 值 |
| :--- | :--- |
| `BOKE_DATA_ROOT` | `/srv/boke/data` |
| `BOKE_DOCS_ENABLED` | `0` |
| `BOKE_ALLOW_ORIGINS` | `https://你的域名` |
| `BOKE_TRUSTED_PROXIES` | `127.0.0.1` |
| `BOKE_LLM_KEY` 等 | 按需 |

## 3. 构建并落位前端

```bash
cd /srv/boke/web
sudo -u boke npm ci
sudo -u boke npm run build          # 产物 web/dist

# 先备份上一版，再原子替换 → 秒级回滚
sudo -u boke bash -c '
  rm -rf /srv/boke/data/web_dist.prev
  [ -d /srv/boke/data/web_dist ] && mv /srv/boke/data/web_dist /srv/boke/data/web_dist.prev
  cp -r /srv/boke/web/dist /srv/boke/data/web_dist
'
```

## 4. 进程守护

```bash
sudo cp /srv/boke/deploy/boke.service /etc/systemd/system/boke.service
sudo vi /etc/systemd/system/boke.service     # 按实际路径改 User/WorkingDirectory/EnvironmentFile
sudo systemctl daemon-reload
sudo systemctl enable --now boke
sudo systemctl status boke
curl -s http://127.0.0.1:8765/api/health     # {"status":"ok", "db":"ok", "index":...}
```

`Restart=always`：进程被杀后 3 秒内自动拉起。`--workers 1` 不可改（SQLite 单写者 + 单进程重建索引）。

## 5. nginx 与 HTTPS

```bash
sudo cp /srv/boke/deploy/nginx.conf /etc/nginx/conf.d/boke.conf
sudo vi /etc/nginx/conf.d/boke.conf          # 替换域名、证书路径、root 路径
sudo nginx -t
sudo nginx -s reload
```

首次签发证书（80 端口需可访问）：

```bash
sudo certbot certonly --webroot -w /var/www/certbot -d 你的域名
sudo systemctl reload nginx
```

## 6. 备份

```bash
sudo -u boke BOKE_DATA_ROOT=/srv/boke/data /srv/boke/deploy/backup.sh

# 每日 03:00（crontab -u boke -e）
0 3 * * * BOKE_DATA_ROOT=/srv/boke/data /srv/boke/deploy/backup.sh >> /var/log/boke-backup.log 2>&1
```

默认保留 7 份日备份 + 4 份周备份，输出到 `$BOKE_DATA_ROOT/backups`（权限 600）。
**`settings.json` 含 LLM Key 明文，已被数据根 git 忽略，不能只依赖 git 备份。**

## 7. 恢复演练（P0 验收项，必须做一次）

```bash
# 1) 准备空数据根
sudo systemctl stop boke
sudo mv /srv/boke/data /srv/boke/data.broken
sudo mkdir -p /srv/boke/data

# 2) 还原事实源（不含 boke.db，索引会重建）
sudo tar -xzf /srv/boke/data.broken/backups/boke-<时间戳>.tar.gz -C /srv/boke/data
sudo chown -R boke:boke /srv/boke/data

# 3) 启动并校验
sudo systemctl start boke
curl -s http://127.0.0.1:8765/api/health
```

校验清单（全部通过才算演练成功）：

1. `/api/health` 返回 `status=ok`、`db=ok`；
2. 公开文章列表数量与备份前一致，抽查 3 篇可读；
3. 执行 1 次检索有结果；
4. 作者登录后后台列表正常。

把耗时与失败点记入 `docs/process/` 的变更记录。

## 8. 上线验收命令

```bash
curl -I https://你的域名/assets/<hash>.js   # Cache-Control: public, max-age=31536000, immutable
curl -I https://你的域名/                   # Cache-Control: no-cache
curl -I https://你的域名/api/health         # Cache-Control: no-store
curl -s https://你的域名/api/health         # status=ok + db/index 字段
# 上传一张 5MB 图片：应 200（而非 413）
# 直接访问 /api/docs：应 404（BOKE_DOCS_ENABLED=0）
```

## 9. 回滚

| 层 | 做法 |
| :--- | :--- |
| 前端 | `mv web_dist web_dist.bad && mv web_dist.prev web_dist`（无需重启） |
| 后端 | 切回上一版代码 → `systemctl restart boke`；`boke.db` 可删除后由事实源重建 |
| 配置 | `nginx -t` 通过后 reload；环境变量改回 `.env` 并 restart |

## 10. Docker 替代方案（可选）

仓库根提供 `Dockerfile` / `docker-compose.yml`：多阶段构建前端 + FastAPI，单镜像单 worker（与 §4 的 SQLite 单写者约束一致）。

```bash
docker build -t boke:local .
docker run --rm -p 8765:8765 -v boke-data:/data boke:local
# 或：BOKE_LLM_KEY=... BOKE_ALLOW_ORIGINS=https://你的域名 docker compose up -d
```

- 数据根 `/data`（卷）；首次启动由 `deploy/docker-entrypoint.sh` 把镜像内前端产物复制到 `/data/web_dist`。
- 仍需在外层做 HTTPS（可用宿主机 nginx 反代容器 8765，配置同 §5）。
- 说明：本机开发环境无 Docker 守护进程，该方案未实测构建，仅做过 `docker compose config` 语法校验。

## 11. 沙箱实例（灰度 / 试验）

同一份代码另起一套「灰度实例」验证新版本或做破坏性操作，不碰正式数据：

```powershell
# Windows 开发机：独立数据根 .sandbox-data + 端口 8766
powershell -ExecutionPolicy Bypass -File scripts\sandbox.ps1
powershell -ExecutionPolicy Bypass -File scripts\sandbox.ps1 -WithFrontend   # 同时起 Vite dev
```

```bash
# Linux 服务器：环境变量等价写法
BOKE_DATA_ROOT=/srv/boke/sandbox-data BOKE_PORT=8766 BOKE_SANDBOX=1 \
  /srv/boke/server/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8766
```

| 约定 | 说明 |
| :--- | :--- |
| 数据根 | 独立目录（`.sandbox-data/` 已 gitignore），可随时删除重建 |
| 端口 | 8766（正式 8765），可同时运行 |
| 对外能力 | 简报 / Git / IM 通知默认关闭；开放 API 默认关闭（设置中心可单独开启） |
| 标识 | `GET /api/health` 返回 `sandbox: true`，便于脚本区分实例 |
| 边界 | **不是代码沙箱**：进程权限与正式实例相同，只做数据根隔离与开关默认值，不提供资源/权限隔离 |
