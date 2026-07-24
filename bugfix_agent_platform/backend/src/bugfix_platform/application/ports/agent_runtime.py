"""Agent Runtime 端口，屏蔽 Hermes、Codex CLI 等具体实现。"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from pydantic import BaseModel, Field

from bugfix_platform.domain.models import AgentResult, WorkspaceRef

ProgressCallback = Callable[[dict[str, Any]], Awaitable[None]]


class AgentRequest(BaseModel):
    """平台发给任意 Agent Runtime 的标准请求。"""

    run_id: str
    node_id: str
    role: str
    instructions: str
    task: str
    output_schema: dict[str, Any]
    workspace: WorkspaceRef
    timeout_seconds: float = Field(gt=0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AgentRuntime(Protocol):
    """所有 Agent Runtime Adapter 都必须实现的协议。"""

    async def execute(
        self,
        request: AgentRequest,
        on_progress: ProgressCallback | None = None,
    ) -> AgentResult:
        """执行单个专业 Agent。"""

    async def health(self) -> dict[str, Any]:
        """返回运行时能力和健康状态。"""

