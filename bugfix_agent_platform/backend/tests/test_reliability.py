"""统一重试策略和 Runtime 装饰器测试。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from bugfix_platform.application.errors import (
    RetryableExternalServiceError,
    RetryExhaustedError,
)
from bugfix_platform.application.ports.agent_runtime import AgentRequest
from bugfix_platform.application.reliability import RetryPolicy, execute_with_retry
from bugfix_platform.domain.models import AgentResult, AgentStatus, WorkspaceRef
from bugfix_platform.infrastructure.runtimes.retrying import RetryingAgentRuntime


@pytest.mark.asyncio
async def test_retry_policy_recovers_and_emits_attempt_events() -> None:
    """暂时性错误应指数重试，并把每次计划写入事件流。"""

    attempts: list[int] = []
    events: list[dict[str, object]] = []

    async def operation(attempt: int) -> str:
        attempts.append(attempt)
        if attempt < 3:
            raise RetryableExternalServiceError(
                "UPSTREAM_BUSY",
                "上游繁忙",
                service="test",
            )
        return "ok"

    async def collect(event: dict[str, object]) -> None:
        events.append(event)

    result = await execute_with_retry(
        operation,
        service="test",
        policy=RetryPolicy(
            max_attempts=3,
            initial_delay_seconds=0,
            max_delay_seconds=0,
            jitter_ratio=0,
        ),
        is_retryable=lambda exc: isinstance(
            exc,
            RetryableExternalServiceError,
        ),
        on_retry=collect,
    )

    assert result == "ok"
    assert attempts == [1, 2, 3]
    assert [event["next_attempt"] for event in events] == [2, 3]


@pytest.mark.asyncio
async def test_retry_policy_raises_structured_error_after_exhaustion() -> None:
    """重试耗尽后必须保留服务名、次数和最后错误。"""

    async def operation(_: int) -> None:
        raise RetryableExternalServiceError(
            "TIMEOUT",
            "连接超时",
            service="hermes",
        )

    with pytest.raises(RetryExhaustedError) as captured:
        await execute_with_retry(
            operation,
            service="agent_runtime",
            policy=RetryPolicy(
                max_attempts=2,
                initial_delay_seconds=0,
                max_delay_seconds=0,
                jitter_ratio=0,
            ),
            is_retryable=lambda exc: isinstance(
                exc,
                RetryableExternalServiceError,
            ),
        )

    assert captured.value.attempts == 2
    assert captured.value.code == "RETRY_EXHAUSTED"
    assert captured.value.service == "agent_runtime"


class FlakyRuntime:
    """前两次失败、第三次成功的底层 Runtime。"""

    def __init__(self) -> None:
        self.calls = 0
        self.runtime_attempts: list[int] = []

    async def execute(self, request: AgentRequest, on_progress=None) -> AgentResult:
        self.calls += 1
        self.runtime_attempts.append(int(request.metadata["runtime_attempt"]))
        if self.calls < 3:
            raise RetryableExternalServiceError(
                "MODEL_BUSY",
                "模型繁忙",
                service="hermes",
            )
        return AgentResult(status=AgentStatus.SUCCEEDED, runtime="flaky")

    async def health(self) -> dict[str, Any]:
        return {"status": "ok"}


@pytest.mark.asyncio
async def test_retrying_agent_runtime_records_actual_attempts() -> None:
    """Runtime 装饰器必须使用 Agent Spec 策略并记录实际尝试次数。"""

    delegate = FlakyRuntime()
    runtime = RetryingAgentRuntime(
        delegate,
        default_policy=RetryPolicy(),
    )
    request = AgentRequest(
        run_id="run-1",
        node_id="triage:1",
        role="测试",
        instructions="测试",
        task="测试",
        output_schema={"type": "object"},
        workspace=WorkspaceRef(
            run_id="run-1",
            source_path=Path("/source"),
            host_path=Path("/host"),
            agent_path=Path("/workspace-data/run-1/project"),
        ),
        timeout_seconds=30,
        metadata={
            "agent_id": "triage",
            "retry": {
                "max_attempts": 3,
                "initial_delay_seconds": 0,
                "max_delay_seconds": 0,
                "jitter_ratio": 0,
            },
        },
    )

    result = await runtime.execute(request)

    assert delegate.calls == 3
    assert delegate.runtime_attempts == [1, 2, 3]
    assert result.attempts == 3
