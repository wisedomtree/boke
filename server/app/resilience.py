"""健壮性基础：外部依赖（LLM / Embedding）的重试、超时与熔断。

动机（健壮性改进 #2）：DeepSeek/OpenAI 兼容接口属于「不可控的外部网络依赖」。
- 瞬时抖动：补重试（指数退避 + 抖动），避免一次失败即整链路中断；
- 持续故障：用熔断器（连续失败达到阈值 -> 熔断一段时间，快速失败），
  避免在故障期间反复慢请求拖垮主进程与资源。

统一收口在这里，`llm_adapter` 与 `embedder` 复用，不在业务各处复制重试逻辑。
"""
from __future__ import annotations

import logging
import random
import threading
import time
from typing import Any, Callable, TypeVar

logger = logging.getLogger("boke.resilience")

T = TypeVar("T")


class CircuitOpenError(RuntimeError):
    """熔断器处于打开态，快速失败（不发起真实请求）。"""


class CircuitBreaker:
    """简单计数熔断器。

    状态机：closed -> open -> half-open -> closed。
    - closed：正常放行，连续失败 `fail_threshold` 次后进入 open；
    - open：`cooldown` 秒内一律快速失败（CircuitOpenError）；
    - half-open：冷却结束放行一次试探，成功则复位 closed，否则回到 open（重置冷却）。
    线程安全：用锁保护状态读写（FastAPI/Asyncio 多线程下被多协程调用）。
    """

    def __init__(self, fail_threshold: int = 3, cooldown: float = 30.0,
                 name: str = "circuit"):
        self._name = name
        self._fail_threshold = max(1, fail_threshold)
        self._cooldown = max(0.0, cooldown)
        self._fails = 0
        self._next_retry = 0.0
        self._open = False
        self._lock = threading.Lock()

    def _is_halfopen(self) -> bool:
        return self._open and time.monotonic() >= self._next_retry

    def acquire(self) -> bool:
        """能否放行一次调用（False = 熔断打开且未到冷却结束）。"""
        with self._lock:
            if not self._open:
                return True
            if self._is_halfopen():
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            self._open = False
            self._fails = 0
            self._next_retry = 0.0

    def record_failure(self) -> None:
        with self._lock:
            if self._open:
                # 处于 half-open 试探失败：重新熔断并重置冷却
                self._next_retry = time.monotonic() + self._cooldown
                return
            self._fails += 1
            if self._fails >= self._fail_threshold:
                self._open = True
                self._next_retry = time.monotonic() + self._cooldown
                logger.warning("熔断器[%s]打开：连续 %d 次失败，熔断 %.0fs",
                               self._name, self._fails, self._cooldown)

    @property
    def open(self) -> bool:
        with self._lock:
            return self._open

    def reset(self) -> None:
        with self._lock:
            self._open = False
            self._fails = 0
            self._next_retry = 0.0


def with_retry(func: Callable[..., T], *, attempts: int = 3, base_delay: float = 0.4,
               max_delay: float = 3.0, jitter: float = 0.3, breaker: CircuitBreaker | None = None,
               expect: tuple[type[Exception], ...] = (Exception,)) -> T:
    """同步重试执行。

    参数：
      func:     需重试的可调用对象；
      attempts: 最大尝试次数（含首次）；
      base_delay / max_delay / jitter: 指数退避参数，间隔 = min(max_delay,
               base_delay * 2**(n-1)) * (1 + U(-jitter, +jitter))；
      breaker:  可选熔断器，熔断打开时快速失败不重试；
      expect:   仅对该异常类型重试（None 表示不重试）。
    返回 func 的返回值；attempts 次均失败则抛出最后一次异常。
    """
    import time as _t
    for n in range(1, attempts + 1):
        if breaker is not None and not breaker.acquire():
            raise CircuitOpenError(f"熔断器[{breaker._name}]打开，已快速失败")
        try:
            result = func()
        except expect as e:
            if breaker is not None:
                breaker.record_failure()
            if n == attempts:
                logger.error("重试 %d 次后仍失败（%s）：%s", attempts, func.__name__, e)
                raise
            delay = min(max_delay, base_delay * (2 ** (n - 1)))
            if jitter:
                delay *= 1 + (random.random() * 2 - 1) * jitter
            logger.warning("调用 %s 第 %d 次失败（%s），%.2fs 后重试", func.__name__, n, e, delay)
            _t.sleep(delay)
        else:
            if breaker is not None:
                breaker.record_success()
            return result
    raise RuntimeError("with_retry 未收敛（不应到达）")


def throttle_and_forward(session, timeout: float | None = None):
    """（预留）统一为外部请求注入超时；当前直接用各自客户端的 timeout 参数。"""
    return session