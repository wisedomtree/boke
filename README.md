# Boke

以 **Markdown 为事实源**的本地优先个人知识博客：前台是公开博客，后台是个人知识库；同一份数据既供人阅读，也供 AI 检索、问答与整理。

- **事实源**：`BOKE_DATA_ROOT` 下的 Markdown 文件（`kb/`、`collect/`、`domains/`、`llmwiki/`、`memory/` 等）。
- **派生索引**：`boke.db`（SQLite + FTS5 + 向量 BLOB），可随时删除重建。
- **形态**：单机、单 worker；生产环境 nginx 终止 HTTPS 并托管前端构建产物，uvicorn 只监听回环。

需求基线见 [requirements-boke-v2.0.md](requirements-boke-v2.0.md)，部署细节见 [deploy/README.md](deploy/README.md)。

## 技术栈

| 层 | 技术 |
| :--- | :--- |
| 前端 | Vue 3 + Pinia + Vue Router + Vite + TypeScript；Vditor / Milkdown、markdown-it + DOMPurify |
| 后端 | FastAPI + uvicorn + SQLite（stdlib）；httpx、LangGraph（已安装，无 Key 时走 demo 回退） |
| 桌面 | Electron 壳（`electron/`，手动启动） |

## 本地启动

前置：Python 3.11+、Node.js 18+。

```bash
# 1. 后端依赖（仓库内已有 server/.venv 时可直接用）
python -m venv server/.venv
server/.venv/bin/pip install -r server/requirements.txt        # Windows: server\.venv\Scripts\pip.exe

# 2. 数据目录（默认 ~/BokeData；开发建议指到仓库内被忽略的目录）
#    Windows PowerShell:
$env:BOKE_DATA_ROOT = ".boke-data-dev"
#    bash:
export BOKE_DATA_ROOT="$PWD/.boke-data-dev"

# 3. 启动后端（在 server/ 目录下执行）
cd server
.venv/bin/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8765
# Windows: .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8765

# 4. 启动前端（另开终端，Vite 已把 /api 代理到 8765）
cd web
npm install
npm run dev            # http://localhost:5173
```

首次打开后注册的第一个账号自动成为 `author`（站主），后续注册为 `reader`。

> `.env` 不会被自动加载（项目零 dotenv 依赖）。本地用 shell 注入变量，生产用 systemd `EnvironmentFile=` 注入。
> 变量样例见 [.env.example](.env.example)。

### 一键演示（含示例数据）

```powershell
# 初始化独立数据根 → 写入示例文章/收集文件 → 启动后端
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1

# 同时拉起前端 dev（另开窗口）
powershell -ExecutionPolicy Bypass -File scripts\demo.ps1 -WithFrontend
```

### Docker（单镜像）

```powershell
docker build -t boke:local .
docker run --rm -p 8765:8765 -v boke-data:/data boke:local
# 或：docker compose up --build
```

只跑单 worker（SQLite 单写者 + 进程内重建）；挂卷首次启动会把镜像内前端产物复制到数据根 `web_dist/`。

## 目录导览

```
server/app/          FastAPI 后端（main.py 入口，routers/ 路由，knowledge/ 检索与知识流程）
server/tests/        pytest 用例
web/src/             Vue 前端（blog/ 前台、kb/ 知识库、components/widgets/ 侧栏组件）
electron/            Electron 桌面壳
deploy/              nginx / systemd / 备份脚本与部署手册
docs/design/         设计文档（架构、前端、后端）
docs/process/        计划、验收、变更记录
project-memory/      项目记忆库（功能设计 / 代码结构 / 决策记录）
requirements-boke-v2.0.md   唯一需求基线
```

`BOKE_DATA_ROOT` 下的数据目录：

| 目录/文件 | 内容 | 事实源 |
| :--- | :--- | :--: |
| `kb/` | 记录 Markdown（博客为其中 `public: true` 子集） | ✅ |
| `kb_trash/` | 回收站：删除的记录文件（可恢复 / 彻底清除） | ✅ |
| `collect/` + `collect_md/` | 收集原始文件 + 归一化 Markdown 镜像 | 原始 ✅ / 镜像 ❌ |
| `domains/` | 动态域（`pinned` / 谱系） | ✅ |
| `llmwiki/raw/`、`llmwiki/wiki/` | 摄入原文与编译词条 | ✅ |
| `memory/` | 记忆 Markdown 事实源 | ✅ |
| `images/`、`avatars/`、`music/`、`showcase/` | 媒体与展示数据 | ✅ |
| `account.md`、`about.md`、`settings.json` | 账号 / 关于 / 运行时设置（含 LLM Key，权限 600） | ✅ |
| `boke.db`、`web_dist/` | 派生索引与前端产物 | ❌ 可重建 |

## 配置

全部配置项与默认值见 [.env.example](.env.example)。生产环境必改项：

| 变量 | 生产建议 |
| :--- | :--- |
| `BOKE_DATA_ROOT` | 独立数据盘路径（勿放仓库内） |
| `BOKE_HOST` / `BOKE_PORT` | `127.0.0.1` / `8765`（只由 nginx 反代） |
| `BOKE_ALLOW_ORIGINS` | `https://你的域名` |
| `BOKE_TRUSTED_PROXIES` | `127.0.0.1`（限流取真实客户端 IP） |
| `BOKE_DOCS_ENABLED` | `0`（关闭 `/api/docs`） |
| `BOKE_LLM_KEY` 等 | 按需配置；未配置时 AI 能力回退离线 demo |

## 测试

```bash
# 后端（在 server/ 下）
.venv/bin/python -m pytest tests -q

# 前端（在 web/ 下）
npx vue-tsc --noEmit
npx vitest run
```

## 构建与部署

```bash
cd web && npm run build          # 产物 web/dist
```

生产部署（nginx + HTTPS + systemd + 备份）按 [deploy/README.md](deploy/README.md) 执行；最小流程：

1. 构建前端并拷贝到 `$BOKE_DATA_ROOT/web_dist`（保留上一版 `web_dist.prev` 便于回滚）。
2. 安装 `deploy/boke.service`，单 worker 常驻。
3. 安装 `deploy/nginx.conf`（替换域名/路径占位符）并启用 HTTPS。
4. 配置 `deploy/backup.sh` 定时备份事实源，并完成一次恢复演练。
