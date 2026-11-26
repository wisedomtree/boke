"""统一错误码（C-8）：所有失败的 HTTP 响应都归一成 {"detail": {"code", "message"}}。

为什么只改错误形态、不动成功响应：
- 前端 API 层（`web/src/api/client.ts`）本就只读 `detail`，改成对象后在里面取 `message` 即可；
- 若全站套 `{code,message,data}` envelope，需要改所有调用点与现有测试，收益不抵风险。

用法：新代码可 `raise api_error(409, "name_taken", "名称已存在")` 显式给出稳定错误码；
历史代码里的 `HTTPException(status, "中文说明")` 由本模块按状态码自动补默认 code。
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("boke.errors")

# 状态码 → 默认错误码；前端只依赖 code 做分支，message 可自由改文案
DEFAULT_CODE_BY_STATUS: dict[int, str] = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
    503: "dependency_unavailable",
}


def default_code(status_code: int) -> str:
    return DEFAULT_CODE_BY_STATUS.get(status_code, "error")


def api_error(status_code: int, code: str, message: str) -> HTTPException:
    """构造带稳定错误码的 HTTPException（detail 已是统一结构）。"""
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _jsonable(value: Any) -> Any:
    """把校验错误里的异常对象/不可序列化值转成字符串（Pydantic 的 ctx.error 是 ValueError）。"""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    return str(value)


def _normalize_detail(status_code: int, detail: Any) -> dict:
    """把历史写法（字符串 / 列表 / 已结构化 dict）统一成 {code, message}。"""
    if isinstance(detail, dict) and "code" in detail:
        out = {"code": str(detail.get("code") or default_code(status_code)),
               "message": str(detail.get("message") or "")}
        # 保留附加字段（如字段级错误列表），前端可按需读取
        for k, v in detail.items():
            if k not in out:
                out[k] = v
        return out
    if isinstance(detail, list):  # Pydantic 校验明细（ctx.error 等需先可序列化）
        errors = _jsonable(detail)
        first = errors[0] if errors else {}
        msg = str(first.get("msg") if isinstance(first, dict) else first) or "参数校验失败"
        return {"code": "validation_error", "message": msg, "errors": errors}
    return {"code": default_code(status_code), "message": str(detail) if detail else "请求失败"}


def install_error_handlers(app: FastAPI) -> None:
    """在 app 上注册统一错误处理器；必须在路由注册前后均可调用（只影响异常分支）。"""

    @app.exception_handler(StarletteHTTPException)
    async def _http_exc(request: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code,
                            content={"detail": _normalize_detail(exc.status_code, exc.detail)},
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_exc(request: Request, exc: RequestValidationError):
        # 422 也走同一结构，避免前端两套解析
        detail = _normalize_detail(422, [dict(e) for e in exc.errors()])
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        logger.exception("unhandled_error", extra={"extra": {"path": request.url.path}})
        return JSONResponse(status_code=500,
                            content={"detail": {"code": "internal_error", "message": "内部错误"}})
