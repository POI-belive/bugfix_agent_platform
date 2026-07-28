"""为任意 AgentRuntime 增加统一重试和进度事件。"""

from __future__ import annotations

from typing import Any

from bugfix_platform.application.errors import RetryableExternalServiceError
from bugfix_platform.application.ports.agent_runtime import (
    AgentRequest,
    AgentRuntime,
    ProgressCallback,
)
from bugfix_platform.application.reliability import RetryPolicy, execute_with_retry
from bugfix_platform.domain.models import AgentResult


class RetryingAgentRuntime:
    """不侵入具体模型 Adapter 的可靠性装饰器。"""

    def __init__(
        self,
        delegate: AgentRuntime,
        *,
        default_policy: RetryPolicy,
    ) -> None:
        self._delegate = delegate
        self._default_policy = default_policy

    async def execute(
        self,
        request: AgentRequest,
        on_progress: ProgressCallback | None = None,
    ) -> AgentResult:
        """按照 Agent Spec 重试暂时性错误，并记录实际尝试次数。"""

        raw_retry = request.metadata.get("retry")
        retry_mapping = raw_retry if isinstance(raw_retry, dict) else None
        policy = RetryPolicy.from_mapping(
            retry_mapping,
            fallback=self._default_policy,
        )
        completed_attempt = 1

        async def operation(attempt: int) -> AgentResult:
            nonlocal completed_attempt
            completed_attempt = attempt
            # 每次平台重试必须生成新的上游 Run。attempt 写入元数据后，
            # Hermes Adapter 会把它加入幂等键，避免第二次请求复用第一次
            # 已失败的远端 Run。
            attempt_request = request.model_copy(
                update={
                    "metadata": {
                        **request.metadata,
                        "runtime_attempt": attempt,
                    }
                }
            )
            return await self._delegate.execute(attempt_request, on_progress)

        result = await execute_with_retry(
            operation,
            service="agent_runtime",
            policy=policy,
            is_retryable=lambda exc: isinstance(
                exc,
                RetryableExternalServiceError,
            ),
            on_retry=on_progress,
        )
        return result.model_copy(update={"attempts": completed_attempt})

    async def health(self) -> dict[str, Any]:
        """透传底层 Runtime 健康状态。"""

        return await self._delegate.health()
