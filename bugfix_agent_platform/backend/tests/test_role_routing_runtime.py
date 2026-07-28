"""Agent 角色到最小权限 Hermes 运行时的路由测试。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from bugfix_platform.application.ports.agent_runtime import AgentRequest
from bugfix_platform.domain.models import AgentResult, AgentStatus, WorkspaceRef
from bugfix_platform.infrastructure.runtimes.routing import RoleRoutingAgentRuntime


class RecordingRuntime:
    """记录收到的 Agent ID，模拟一个已成功的底层运行时。"""

    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[str] = []

    async def execute(self, request: AgentRequest, on_progress=None) -> AgentResult:
        self.calls.append(str(request.metadata["agent_id"]))
        return AgentResult(
            status=AgentStatus.SUCCEEDED,
            runtime=self.name,
        )

    async def health(self) -> dict[str, Any]:
        return {"status": "ok", "name": self.name}


def request_for(agent_id: str) -> AgentRequest:
    """构造最小的标准 Agent 请求。"""

    return AgentRequest(
        run_id="run-1",
        node_id=f"{agent_id}:1",
        role="测试角色",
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
        metadata={"agent_id": agent_id},
    )


@pytest.mark.asyncio
async def test_only_repair_writers_are_routed_to_writable_runtime() -> None:
    """代码和测试工程师进入可写运行时，其余 Agent 必须保持只读。"""

    read_only = RecordingRuntime("read-only")
    fixer = RecordingRuntime("fixer")
    router = RoleRoutingAgentRuntime(
        read_only_runtime=read_only,
        fixer_runtime=fixer,
    )

    triage_result = await router.execute(request_for("triage"))
    fixer_result = await router.execute(request_for("fixer"))
    test_engineer_result = await router.execute(request_for("test_engineer"))

    assert triage_result.runtime == "read-only"
    assert fixer_result.runtime == "fixer"
    assert test_engineer_result.runtime == "fixer"
    assert read_only.calls == ["triage"]
    assert fixer.calls == ["fixer", "test_engineer"]
