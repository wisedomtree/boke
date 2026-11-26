"""LLM 适配：DeepSeek / OpenAI 兼容（可选）+ 离线 demo 回退。

统一 chat / streaming / token 统计；未配置 key 时进入可演示的模板代理，保证 MVP 离线可用。
"""
from __future__ import annotations

import logging
import os
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from ..config import settings
from ..runtime_settings import llm_config as _resolve_llm
from ..resilience import CircuitBreaker, CircuitOpenError, with_retry
from . import model_router

logger = logging.getLogger("boke.llm")

# 外部 DeepSeek/OpenAI 兼容接口的熔断器（连续失败 3 次 -> 熔断 30s）
_llm_breaker = CircuitBreaker(fail_threshold=3, cooldown=30.0, name="llm_chat")
_LLM_TIMEOUT = 60.0
_RETRY_ATTEMPTS = 3

# P2-5 并发闸：单进程限制同时在途的 LLM 请求，超限快速失败而非无限排队。
# 默认 2，可调 `BOKE_LLM_MAX_CONCURRENCY`；等待 30s 仍拿不到槽位则明确报错。
_MAX_CONCURRENCY = max(1, int(os.environ.get("BOKE_LLM_MAX_CONCURRENCY", "2")))
_SEM_WAIT_S = 30.0
_sem = threading.BoundedSemaphore(_MAX_CONCURRENCY)

# P2-5 客户端按 (api_key, base_url) 缓存：每次调用新建 OpenAI 客户端会重复建连接池
_CLIENT_CACHE: dict[tuple[str, str], Any] = {}
_CLIENT_CACHE_MAX = 4


class LLMOverloaded(RuntimeError):
    """并发槽位耗尽：属于「可重试的拥塞」，不应被当成工具失败。"""


@contextmanager
def _slot():
    if not _sem.acquire(timeout=_SEM_WAIT_S):
        raise LLMOverloaded(
            f"模型并发已达上限（{_MAX_CONCURRENCY}），请稍后重试")
    try:
        yield
    finally:
        _sem.release()


def _client():
    from openai import OpenAI  # 延迟导入
    c = _resolve_llm()
    key = (c["api_key"], c["base_url"])
    cli = _CLIENT_CACHE.get(key)
    if cli is None:
        cli = OpenAI(api_key=c["api_key"], base_url=c["base_url"],
                     timeout=_LLM_TIMEOUT, max_retries=1)
        if len(_CLIENT_CACHE) >= _CLIENT_CACHE_MAX:
            _CLIENT_CACHE.clear()  # 配置轮换很少，直接清空最省心
        _CLIENT_CACHE[key] = cli
    return cli


def has_llm() -> bool:
    # UI 配置的 Key（运行时）与环境变量都算；未配置时离线 demo
    return bool(_resolve_llm()["api_key"])


def _model() -> str:
    # 走模型路由：默认档位与旧实现一致（运行时模型），小模型仅在显式配置后生效
    return model_router.resolve("chat").model


def _temperature() -> float:
    return model_router.resolve("chat").temperature


_SYSTEM = settings.llm_system_prompt


def estimate_tokens(text: str) -> int:
    # 中文近似：~1 token/汉字（略），英文按空格粗估
    zh = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
    en = len(text.split())
    return zh + en + 8


def chat(messages: list[dict[str, Any]], tools: list[dict] | None = None,
         stream: bool = False, json_mode: bool = False,
         max_tokens: int | None = None, task: str = "chat",
         mode: str | None = None) -> Any:
    """返回：stream=False -> str；stream=True -> 可迭代文本块。关闭时不联网。
    json_mode=True 时请求 OpenAI 兼容的 json_object 响应格式（结构化输出用）。
    max_tokens 用于结构化输出防截断（长词条 JSON）。
    task / mode 交给模型路由：轻任务可切小模型，未配置时与旧行为完全一致。"""
    profile = model_router.resolve(task, mode, max_tokens=max_tokens)
    payload = {"model": profile.model, "messages": messages, "stream": stream,
               "temperature": profile.temperature}
    if profile.max_tokens:
        payload["max_tokens"] = profile.max_tokens
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if not stream:
        with _slot():
            return with_retry(
                lambda: _chat_once(payload),
                attempts=_RETRY_ATTEMPTS, breaker=_llm_breaker,
                # CircuitOpenError 由 with_retry 内部拦截（熔断即快速失败，不再重试）
                expect=(ConnectionError, TimeoutError, OSError),
            )
    return _stream_gen(_client(), payload)


def _chat_once(payload: dict) -> str:
    resp = _client().chat.completions.create(**payload)
    return (resp.choices[0].message.content or "")


def _guard_breaker() -> None:
    if not _llm_breaker.acquire():
        raise CircuitOpenError("LLM 服务熔断中，请稍后再试")


def _stream_gen(client, payload: dict) -> Iterator[str]:
    # 槽位在迭代期间持有：生成器关闭/耗尽时释放（不能只包住建流那一步）
    with _slot():
        _guard_breaker()
        try:
            stream = client.chat.completions.create(**payload)
        except (ConnectionError, TimeoutError, OSError) as e:
            _llm_breaker.record_failure()
            raise
        _llm_breaker.record_success()
        for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content