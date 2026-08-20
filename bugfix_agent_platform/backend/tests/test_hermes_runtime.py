"""Hermes Runs API Adapter 合约测试。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from bugfix_platform.application.errors import RetryableExternalServiceError
from bugfix_platform.application.ports.agent_runtime import AgentRequest
from bugfix_platform.domain.models import AgentStatus, WorkspaceRef
from bugfix_platform.infrastructure.runtimes.hermes import (
    HermesHttpRuntime,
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
async def test_hermes_invalid_output_is_relaxed_when_possible() -> None:
    """Hermes 返回成功但字段轻微不合法时，平台可整理后继续流转。"""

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

    result = await runtime.execute(request_fixture())

    assert result.status == AgentStatus.SUCCEEDED
    assert result.structured_output == {"ready": True}
    await client.aclose()


@pytest.mark.asyncio
async def test_hermes_non_json_output_falls_back_for_test_engineer() -> None:
    """执行型 Agent 没有返回 JSON 时，保留原文摘要并让后续门禁判断。"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"run_id": "remote-3", "status": "started"})
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "output": "测试已修改，但最终忘记输出 JSON。",
            },
        )

    request = request_fixture().model_copy(
        update={
            "node_id": "test_engineer:1",
            "output_schema": {
                "type": "object",
                "additionalProperties": False,
                "required": ["summary", "changed_files", "tests_suggested"],
                "properties": {
                    "summary": {"type": "string"},
                    "changed_files": {"type": "array", "items": {"type": "string"}},
                    "tests_suggested": {
                        "type": "array",
                        "items": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "metadata": {"agent_id": "test_engineer", "context": {}},
        }
    )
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

    result = await runtime.execute(request, collect)

    assert result.status == AgentStatus.SUCCEEDED
    assert result.structured_output["changed_files"] == []
    assert result.structured_output["tests_suggested"] == []
    assert "测试已修改" in result.structured_output["summary"]
    assert any(event.get("event") == "hermes_output_relaxed" for event in events)
    await client.aclose()


@pytest.mark.asyncio
async def test_hermes_failed_run_collects_events_diagnostics() -> None:
    """Run 详情只有顶层 500 时，应补查 events 获取真实上游错误。"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/runs":
            return httpx.Response(200, json={"run_id": "remote-failed"})
        if request.method == "GET" and request.url.path == "/v1/runs/remote-failed":
            return httpx.Response(
                200,
                json={
                    "status": "failed",
                    "model": "bugfix-readonly",
                    "error": "HTTP 500: Internal Server Error",
                },
            )
        if (
            request.method == "GET"
            and request.url.path == "/v1/runs/remote-failed/events"
        ):
            return httpx.Response(
                200,
                json={
                    "events": [
                        {"type": "tool_started", "name": "model_gateway"},
                        {
                            "type": "tool_failed",
                            "error": {
                                "type": "upstream_model_error",
                                "upstream_status_code": 402,
                                "upstream_body": {
                                    "error": {"message": "Insufficient Balancer"}
                                },
                            },
                        },
                    ]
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

    assert result.status == AgentStatus.FAILED
    assert result.remote_run_id == "remote-failed"
    assert result.model == "bugfix-readonly"
    assert "HTTP 500" in str(result.error_message)
    assert "upstream_model_error" in str(result.error_message)
    assert "Insufficient Balancer" in str(result.error_message)
    assert any(event.get("event") == "hermes_failure_diagnostics" for event in events)
    await client.aclose()


@pytest.mark.asyncio
async def test_hermes_timeout_includes_remote_run_diagnostics() -> None:
    """Run 超时时不能只抛空 TimeoutError，应保留 remote_run_id。"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/v1/runs":
            return httpx.Response(200, json={"run_id": "remote-timeout"})
        if request.method == "GET" and request.url.path == "/v1/runs/remote-timeout":
            return httpx.Response(200, json={"status": "running"})
        if (
            request.method == "GET"
            and request.url.path == "/v1/runs/remote-timeout/events"
        ):
            return httpx.Response(
                200,
                text='data: {"event":"model_call_started"}\n\n',
                headers={"content-type": "text/event-stream"},
            )
        if (
            request.method == "POST"
            and request.url.path == "/v1/runs/remote-timeout/stop"
        ):
            return httpx.Response(200, json={"status": "stopping"})
        raise AssertionError(f"未预期请求：{request.method} {request.url.path}")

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
    request = request_fixture().model_copy(update={"timeout_seconds": 0.02})

    with pytest.raises(RetryableExternalServiceError) as captured:
        await runtime.execute(request)

    assert captured.value.code == "HERMES_RUN_TIMEOUT"
    assert "remote_run_id=remote-timeout" in str(captured.value)
    assert "model_call_started" in str(captured.value)
    await client.aclose()


@pytest.mark.parametrize(
    ("raw_output", "expected"),
    [
        ('{"ready": true}', {"ready": True}),
        ('```json\n{"ready": true}\n```', {"ready": True}),
        (
            '分析完成，结果如下：\n\n```json\n{"ready": true}\n```\n请继续。',
            {"ready": True},
        ),
        (
            '说明中包含无效花括号 {not-json}，最终结果：{"ready": true}',
            {"ready": True},
        ),
        (
            '```json\n{"ready": true, "reason": "无法区分"0除以0"和正常结果"}\n```',
            {"ready": True, "reason": '无法区分"0除以0"和正常结果'},
        ),
    ],
)
def test_parse_json_accepts_real_model_wrappers(
    raw_output: str,
    expected: dict[str, Any],
) -> None:
    """适配器应兼容真实模型添加的说明文字与 Markdown 围栏。"""

    assert HermesHttpRuntime._parse_json(raw_output) == expected


def test_hermes_terminal_error_collects_gateway_diagnostics() -> None:
    """Hermes 终态失败时，应保留网关透传的上游错误详情。"""

    message = HermesHttpRuntime._terminal_error_message(
        {
            "status": "failed",
            "error": "HTTP 500: Internal Server Error",
            "output": {
                "error": {
                    "type": "upstream_model_error",
                    "provider": "deepseek",
                    "configured_model": "deepseek-v4-pro",
                    "upstream_status_code": 402,
                    "upstream_body": {
                        "error": {"message": "Insufficient Balancer"}
                    },
                }
            },
        },
        "failed",
    )

    assert "HTTP 500" in message
    assert "upstream_model_error" in message
    assert "Insufficient Balancer" in message


def test_hermes_http_error_extracts_json_body() -> None:
    """Hermes HTTP 错误正文为 JSON 时，应格式化后返回给平台日志。"""

    response = httpx.Response(
        500,
        json={
            "detail": {
                "provider": "deepseek",
                "upstream_body": {"error": {"message": "rate limit"}},
            }
        },
    )

    message = HermesHttpRuntime._response_error(response)

    assert "deepseek" in message
    assert "rate limit" in message
