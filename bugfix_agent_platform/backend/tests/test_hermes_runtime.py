"""Hermes Runs API Adapter 合约测试。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from bugfix_platform.application.ports.agent_runtime import AgentRequest
from bugfix_platform.domain.models import AgentStatus, WorkspaceRef
from bugfix_platform.infrastructure.runtimes.hermes import (
    HermesHttpRuntime,
    HermesRuntimeError,
)


def request_fixture() -> AgentRequest:
    """构造最小 Hermes 请求。"""

    return AgentRequest(
        run_id="run-1",
        node_id="triage_agent",
        role="Bug 分诊工程师",
        instructions="只返回 JSON",
        task="分析 Bug",
        output_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["ready"],
            "properties": {"ready": {"type": "boolean"}},
        },
        workspace=WorkspaceRef(
            run_id="run-1",
            source_path=Path("/source"),
            host_path=Path("/workspace"),
            agent_path=Path("/workspace-data/run-1/project"),
        ),
        timeout_seconds=5,
        metadata={"agent_id": "triage"},
    )


@pytest.mark.asyncio
async def test_hermes_run_is_polled_and_validated() -> None:
    """Adapter 应提交、轮询、发出状态事件并校验 JSON Schema。"""

    poll_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        if request.method == "POST" and request.url.path == "/v1/runs":
            assert request.headers["idempotency-key"] == "run-1:triage_agent"
            return httpx.Response(200, json={"run_id": "remote-1", "status": "started"})
        if request.method == "GET" and request.url.path == "/v1/runs/remote-1":
            poll_count += 1
            if poll_count == 1:
                return httpx.Response(200, json={"status": "running"})
            return httpx.Response(
                200,
                json={
                    "status": "completed",
                    "model": "deepseek-v4-pro",
                    "output": '{"ready": true}',
                    "usage": {"input_tokens": 10, "output_tokens": 2},
                },
            )
        raise AssertionError(f"未预期请求：{request.method} {request.url.path}")

    events: list[dict[str, Any]] = []

    async def collect(event: dict[str, Any]) -> None:
        events.append(event)

    client = httpx.AsyncClient(
        base_url="http://hermes.test",
        transport=httpx.MockTransport(handler),
    )
    runtime = HermesHttpRuntime(
        base_url="http://hermes.test",
        api_key="test-secret",
        model="deepseek-v4-pro",
        poll_interval_seconds=0.01,
        client=client,
    )

    result = await runtime.execute(request_fixture(), collect)

    assert result.status == AgentStatus.SUCCEEDED
    assert result.structured_output == {"ready": True}
    assert result.remote_run_id == "remote-1"
    assert any(event.get("status") == "running" for event in events)
    await client.aclose()


@pytest.mark.asyncio
async def test_hermes_invalid_output_is_rejected() -> None:
    """Hermes 返回成功但 Schema 不合法时，节点仍必须失败。"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"run_id": "remote-2", "status": "started"})
        return httpx.Response(
            200,
            json={"status": "completed", "output": '{"ready": "yes"}'},
        )

    client = httpx.AsyncClient(
        base_url="http://hermes.test",
        transport=httpx.MockTransport(handler),
    )
    runtime = HermesHttpRuntime(
        base_url="http://hermes.test",
        api_key="test-secret",
        model="deepseek-v4-pro",
        poll_interval_seconds=0.01,
        client=client,
    )

    with pytest.raises(HermesRuntimeError, match="Schema"):
        await runtime.execute(request_fixture())
    await client.aclose()

