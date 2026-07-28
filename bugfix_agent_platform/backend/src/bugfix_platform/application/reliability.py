"""与具体 Runtime 无关的统一异步重试策略。"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, TypeVar

from bugfix_platform.application.errors import RetryExhaustedError

T = TypeVar("T")
RetryEventCallback = Callable[[dict[str, object]], Awaitable[None]]


@dataclass(frozen=True)
class RetryPolicy:
    """外部调用的最大次数和指数退避参数。"""

    max_attempts: int = 3
    initial_delay_seconds: float = 1.0
    max_delay_seconds: float = 15.0
    multiplier: float = 2.0
    jitter_ratio: float = 0.1

    @classmethod
    def from_mapping(
        cls,
        value: Mapping[str, Any] | None,
        *,
        fallback: RetryPolicy | None = None,
    ) -> RetryPolicy:
        """使用 Agent Spec 覆盖平台默认策略。"""

        base = fallback or cls()
        if not value:
            return base
        return cls(
            max_attempts=int(value.get("max_attempts", base.max_attempts)),
            initial_delay_seconds=float(
                value.get(
                    "initial_delay_seconds",
                    base.initial_delay_seconds,
                )
            ),
            max_delay_seconds=float(
                value.get("max_delay_seconds", base.max_delay_seconds)
            ),
            multiplier=float(value.get("multiplier", base.multiplier)),
            jitter_ratio=float(value.get("jitter_ratio", base.jitter_ratio)),
        )

    def delay_before(self, next_attempt: int) -> float:
        """计算下一次执行前的指数退避，保留少量抖动避免惊群。"""

        base = min(
            self.max_delay_seconds,
            self.initial_delay_seconds
            * (self.multiplier ** max(0, next_attempt - 2)),
        )
        if base <= 0 or self.jitter_ratio <= 0:
            return max(0.0, base)
        spread = base * self.jitter_ratio
        return max(0.0, random.uniform(base - spread, base + spread))


async def execute_with_retry(
    operation: Callable[[int], Awaitable[T]],
    *,
    service: str,
    policy: RetryPolicy,
    is_retryable: Callable[[Exception], bool],
    on_retry: RetryEventCallback | None = None,
) -> T:
    """执行外部操作；只重试被 Adapter 明确分类为暂时性的异常。"""

    for attempt in range(1, policy.max_attempts + 1):
        try:
            return await operation(attempt)
        except Exception as exc:
            if not is_retryable(exc):
                raise
            if attempt >= policy.max_attempts:
                raise RetryExhaustedError(
                    service=service,
                    attempts=attempt,
                    last_error=exc,
                ) from exc
            next_attempt = attempt + 1
            delay = policy.delay_before(next_attempt)
            if on_retry is not None:
                await on_retry(
                    {
                        "event": "retry_scheduled",
                        "service": service,
                        "attempt": attempt,
                        "next_attempt": next_attempt,
                        "max_attempts": policy.max_attempts,
                        "delay_seconds": delay,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    }
                )
            await asyncio.sleep(delay)
    raise AssertionError("重试循环不应到达此处")
