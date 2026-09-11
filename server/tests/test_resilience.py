"""resilience 最小回归：重试退避 + 熔断三态。运行：`.venv\\Scripts\\python -m pytest tests -q`"""
from __future__ import annotations

import pytest

from app.resilience import CircuitBreaker, CircuitOpenError, with_retry


def _flaky(calls, fail_until, exc=ConnectionError):
    def fn():
        calls[0] += 1
        if calls[0] <= fail_until:
            raise exc("boom")
        return "ok"
    return fn


def test_retry_succeeds_after_transient_failures():
    calls = [0]
    res = with_retry(_flaky(calls, 2), attempts=3, base_delay=0, jitter=0)
    assert res == "ok" and calls[0] == 3


def test_retry_exhausts_and_raises():
    calls = [0]
    with pytest.raises(ConnectionError):
        with_retry(_flaky(calls, 5), attempts=3, base_delay=0, jitter=0)
    assert calls[0] == 3


def test_circuit_opens_then_half_open_then_closes():
    b = CircuitBreaker(fail_threshold=2, cooldown=0.1, name="t")
    calls = [0]
    with pytest.raises(CircuitOpenError):
        # 2 次失败触发熔断，第 3 次被拦截（快速失败，不再发请求）
        with_retry(_flaky(calls, 5), attempts=3, breaker=b,
                   expect=(ConnectionError,), base_delay=0, jitter=0)
    assert calls[0] == 2 and b.open
    # 冷却结束 -> half-open 放行 1 次试探
    b._next_retry = 0
    assert b.acquire()
    b.record_success()
    assert not b.open


def test_circuit_success_resets_failure_count():
    b = CircuitBreaker(fail_threshold=2, cooldown=0.1)
    b.record_failure()
    b.record_failure()
    assert b.open
    b.record_success()
    assert not b.open