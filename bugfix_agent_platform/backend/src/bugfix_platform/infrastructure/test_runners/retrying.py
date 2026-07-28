"""为 TestRunner 增加统一的暂时性故障重试。"""

from __future__ import annotations

from bugfix_platform.application.errors import RetryableExternalServiceError
from bugfix_platform.application.ports.test_runner import TestRunner
from bugfix_platform.application.reliability import RetryPolicy, execute_with_retry
from bugfix_platform.domain.models import TestReport, WorkspaceRef


class RetryingTestRunner:
    """仅重试连接失败等可安全分类的基础设施错误。"""

    def __init__(
        self,
        delegate: TestRunner,
        *,
        policy: RetryPolicy,
    ) -> None:
        self._delegate = delegate
        self._policy = policy

    async def run(
        self,
        workspace: WorkspaceRef,
        command: list[str],
        timeout_seconds: float,
    ) -> TestReport:
        """复用统一指数退避策略执行测试请求。"""

        async def operation(_: int) -> TestReport:
            return await self._delegate.run(
                workspace,
                command,
                timeout_seconds,
            )

        return await execute_with_retry(
            operation,
            service="test_runner",
            policy=self._policy,
            is_retryable=lambda exc: isinstance(
                exc,
                RetryableExternalServiceError,
            ),
        )
