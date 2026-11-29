"""FastAPI 入口：装配路由、中间件（CORS/安全头）、静态托管与生命周期。"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db.database import db, init_db
from .errors import install_error_handlers
from .logging_conf import setup_logging
from .auth import require_auth
from .routers import (
    about, account, admin, agent, ai, auth as auth_router, blog, collect,
    comments_admin, domains, eval as eval_router, export, git, graph, interactions, links, llmwiki,
    memory, music, music_account, open_api, personal, search, settings as settings_router, showcase,
    stats, upload, workbench,
)

setup_logging()
logger = logging.getLogger("boke.main")


def next_briefing_delay(hhmm: str, now: datetime | None = None) -> float:
    """距离下一次 HH:MM 的秒数（当日已过则顺延到明天）；格式非法回退 08:30。"""
    now = now or datetime.now()
    try:
        hour, minute = (int(x) for x in hhmm.split(":"))
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    except Exception:  # noqa: BLE001 配置写错不该影响进程
        target = now.replace(hour=8, minute=30, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def _briefing_loop() -> None:
    """P2-6：每天按配置时间生成一次简报；关闭时此协程根本不会被创建。"""
    while True:
        await asyncio.sleep(next_briefing_delay(settings.workbench_briefing_time))
        try:
            from .knowledge import workbench_service
            await asyncio.to_thread(workbench_service.generate_briefing, None,
                                    language=settings.workbench_briefing_language)
            logger.info("briefing_generated")
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 抓取失败只记日志，不影响服务
            logger.warning("briefing_failed", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    settings.ensure_dirs()
    logger.info("boke_started", extra={"extra": {"host": settings.host,
                                                 "port": settings.port,
                                                 "data_root": str(settings.data_root),
                                                 "llm": "configured" if settings.llm_api_key else "demo"}})
    _warn_open_cors()
    # 批次 B：清理超保留期的访问明细（追加型日志，非事实源，可安全清理）
    try:
        from .knowledge import stats_service
        stats_service.cleanup()
    except Exception:  # noqa: BLE001 清理失败不影响启动
        logger.exception("analytics_cleanup_failed")
    # M1：启动后台增量重建（OKF 事实源 → 派生索引）。进程内 daemon 线程，不阻塞启动；
    # manifest 即断点：无变更时毫秒级跳过，中断后下次按 hash 续建。
    if settings.rebuild_on_startup:
        try:
            from .knowledge import rebuild
            rebuild.start_rebuild(full=False)
        except Exception:  # noqa: BLE001（重建失败不应阻止服务启动）
            logger.exception("startup_rebuild_failed")
    briefing_task = None
    if settings.workbench_briefing_enabled:
        briefing_task = asyncio.create_task(_briefing_loop())
    yield
    if briefing_task is not None:
        briefing_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await briefing_task


app = FastAPI(title="Boke API", version="0.1.0", lifespan=lifespan,
              docs_url="/api/docs" if settings.docs_enabled else None,
              redoc_url="/redoc" if settings.docs_enabled else None,
              openapi_url="/api/openapi.json" if settings.docs_enabled else None)

# C-8：统一错误形态 {"detail": {"code", "message"}}（成功响应结构不变）
install_error_handlers(app)

# 上传静态资源可长缓存；Vite 产物文件名带 hash，可 immutable；SPA 入口用 no-cache 走协商缓存
_UPLOAD_PREFIXES = ("/api/static/", "/api/images/")
_HASHED_ASSET_PREFIXES = ("/assets/",)


def _cache_control(path: str) -> str:
    """按路径分级缓存：动态接口不缓存，上传物 7 天，hash 产物 1 年，页面入口协商缓存。"""
    if path.startswith(_UPLOAD_PREFIXES):
        return "public, max-age=604800"
    if path.startswith(_HASHED_ASSET_PREFIXES):
        return "public, max-age=31536000, immutable"
    if path.startswith("/api/"):
        return "no-store"
    return "no-cache"


# 安全头（本地工具也默认加固）
@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    # SAMEORIGIN：允许展示页 iframe 嵌入同源的上传 HTML（站外仍禁止）
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = _cache_control(request.url.path)
    if settings.xss_sanitize_html:
        response.headers["Content-Security-Policy"] = \
            "default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'"
    return response


# P2-1 慢请求日志：只记方法/路径/状态/耗时；**不记查询串与请求体**（搜索词属隐私）
@app.middleware("http")
async def slow_request_log(request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    ms = int((time.perf_counter() - started) * 1000)
    threshold = int(settings.slow_request_ms)
    # 0 表示「记录所有请求」（基准/排查用）；负数关闭
    if threshold >= 0 and ms >= threshold:
        logger.warning("slow_request", extra={"extra": {
            "method": request.method, "path": request.url.path,
            "status": response.status_code, "ms": ms}})
    return response


def _access_group(path: str) -> str:
    """接入计数按路由模板归并：避免 /runs/<id> 这类路径把基数打散。"""
    if path.startswith("/api/agent/runs/"):
        return "/api/agent/runs/:id"
    return path


def _bump_access(path: str, status: int) -> None:
    from datetime import date

    from .db.database import db
    with db() as con:
        con.execute(
            "INSERT INTO access_counters (day, path, status, count) VALUES (?,?,?,1)"
            " ON CONFLICT(day, path, status) DO UPDATE SET count = count + 1",
            (date.today().isoformat(), _access_group(path), int(status)))


# Agent 接入计数（P2）：只统计 /api/agent*，只记路径模板与状态码，不记 query/请求体
@app.middleware("http")
async def agent_access_count(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/agent"):
        try:
            _bump_access(request.url.path, response.status_code)
        except Exception:  # noqa: BLE001 统计失败不能影响请求
            pass
    return response


def _warn_open_cors() -> None:
    """非本机部署且 CORS 仍为通配时提示收紧（allow_credentials=False 只降说明问题，不消除暴露）。"""
    if settings.allow_origins != ["*"]:
        return
    host = settings.host
    if host in ("127.0.0.1", "localhost", "::1"):
        return
    logger.warning("CORS 通配 allow_origins=['*'] 且 BOKE_HOST=%r 非本机 —— "
                   "请用 BOKE_ALLOW_ORIGINS 显式收敛白名单（逗号分隔）", host)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allow_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

for r in (personal.router, blog.router, llmwiki.router, search.router,
          agent.router, graph.router, account.router, collect.router, collect.raw_router, upload.router,
          about.router, showcase.router, ai.router, settings_router.router, auth_router.router,
          git.router, eval_router.router, music.router, admin.router,
          interactions.router, comments_admin.router, stats.router, domains.router,
          links.router, music_account.router, memory.router, workbench.router, export.router,
          open_api.router, open_api.public_router):
    app.include_router(r)

# 头像 / 编辑器图片等用户上传文件静态服务（必须先于 "/" 全局挂载注册）
settings.ensure_dirs()
app.mount("/api/static", StaticFiles(directory=str(settings.avatars_dir)), name="avatars")
app.mount("/api/images", StaticFiles(directory=str(settings.images_dir)), name="images")


@app.get("/api/health")
def health():
    """存活探针：语义永远是 200，db/index 仅作附加诊断，避免探针失败被守护进程误重启。"""
    db_state = "ok"
    index_state = None
    try:
        with db() as con:
            con.execute("SELECT 1").fetchone()
            row = con.execute(
                "SELECT status FROM index_meta ORDER BY version DESC LIMIT 1").fetchone()
            index_state = row["status"] if row else "empty"
    except Exception:  # noqa: BLE001 探针失败只降级字段，不改变 200 语义
        logger.exception("health_probe_failed")
        db_state = "error"
    return {"status": "ok", "llm": bool(settings.llm_api_key),
            "db": db_state, "index": index_state,
            # 沙箱实例标识（ADR-99）：前端/运维据此区分灰度实例，不代表安全隔离
            "sandbox": bool(settings.sandbox)}


# 静态托管（有构建产物时挂载，否则仅 API）
if settings.web_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(settings.web_dist), html=True), name="web")