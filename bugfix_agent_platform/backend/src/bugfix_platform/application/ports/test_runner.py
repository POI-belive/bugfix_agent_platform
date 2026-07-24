"""隔离测试执行端口。"""

from __future__ import annotations

from typing import Protocol

from bugfix_platform.domain.models import TestReport, WorkspaceRef


class TestRunner(Protocol):
    """测试必须通过受控实现执行，工作流节点不直接运行 Shell。"""

    async def run(
        self,
        workspace: WorkspaceRef,
        command: list[str],
        timeout_seconds: float,
    ) -> TestReport:
        """在指定工作区执行测试并返回结构化报告。"""

