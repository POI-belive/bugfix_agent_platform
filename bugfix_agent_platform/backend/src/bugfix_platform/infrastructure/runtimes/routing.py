"""按 Agent 角色路由到不同权限边界的运行时。"""

from __future__ import annotations

from typing import Any

from bugfix_platform.application.ports.agent_runtime import (
    AgentRequest,
    AgentRuntime,
    ProgressCallback,
)
from bugfix_platform.domain.models import AgentResult


class RoleRoutingAgentRuntime:
    """Fixer 使用可写 Hermes，其余角色使用只读 Hermes。

    工具白名单和 Prompt 仍用于约束模型行为，但真正的写权限由两个独立
    Docker 容器的挂载模式保证，避免共享会话或模型误操作绕过角色边界。
    """

    def __init__(
        self,
        *,
        read_only_runtime: AgentRuntime,
        fixer_runtime: AgentRuntime,
    ) -> None:
        self._read_only_runtime = read_only_runtime
        self._fixer_runtime = fixer_runtime
        self._writable_agent_ids = frozenset({"fixer", "test_engineer"})

    async def execute(
        self,
        request: AgentRequest,
        on_progress: ProgressCallback | None = None,
    ) -> AgentResult:
        """根据声明式 Agent ID 选择最小权限运行时。"""

        runtime = (
            self._fixer_runtime
            if request.metadata.get("agent_id") in self._writable_agent_ids
            else self._read_only_runtime
        )
        return await runtime.execute(request, on_progress)

    async def health(self) -> dict[str, Any]:
        """同时返回两个权限域的健康状态。"""

        return {
            "status": "ok",
            "read_only": await self._read_only_runtime.health(),
            "fixer": await self._fixer_runtime.health(),
        }
