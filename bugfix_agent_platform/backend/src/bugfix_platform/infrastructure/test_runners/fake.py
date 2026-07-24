"""工作流测试使用的确定性 TestRunner。"""

from __future__ import annotations

from collections import deque

from bugfix_platform.domain.models import TestReport, WorkspaceRef


class FakeTestRunner:
    """可注入连续测试结果，用来稳定复现返工路径。"""

    def __init__(self, outcomes: list[bool] | None = None) -> None:
        self._outcomes = deque(outcomes or [True])

    async def run(
        self,
        workspace: WorkspaceRef,
        command: list[str],
        timeout_seconds: float,
    ) -> TestReport:
        """返回预设结果，耗尽后沿用最后一次结果。"""

        passed = self._outcomes[0]
        if len(self._outcomes) > 1:
            passed = self._outcomes.popleft()
        return TestReport(
            passed=passed,
            command=command,
            exit_code=0 if passed else 1,
            stdout="Fake tests passed." if passed else "Fake tests failed.",
            stderr="",
            duration_seconds=0,
        )

