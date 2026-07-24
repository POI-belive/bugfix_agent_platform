"""通过 Hermes Runs API 执行真实专业 Agent。"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, ClassVar, cast

import httpx
from jsonschema import ValidationError, validate

from bugfix_platform.application.ports.agent_runtime import (
    AgentRequest,
    ProgressCallback,
)
from bugfix_platform.domain.models import AgentResult, AgentStatus

_JSON_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class HermesRuntimeError(RuntimeError):
    """Hermes 连接、执行或输出错误。"""


class HermesHttpRuntime:
    """使用 Runs API，支持长任务轮询、取消和进度事件。"""

    TERMINAL_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {"completed", "failed", "cancelled"}
    )

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        poll_interval_seconds: float = 2,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._poll_interval = poll_interval_seconds
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(30, read=30),
        )

    async def execute(
        self,
        request: AgentRequest,
        on_progress: ProgressCallback | None = None,
    ) -> AgentResult:
        """提交 Hermes Run，轮询到终态并校验结构化输出。"""

        payload = {
            "input": request.task,
            "session_id": f"{request.run_id}:{request.node_id}",
            "instructions": request.instructions,
        }
        headers = {
            "Idempotency-Key": f"{request.run_id}:{request.node_id}",
            "X-Hermes-Session-Key": (
                f"bugfix:{request.run_id}:{request.metadata['agent_id']}"
            ),
        }
        response = await self._client.post("/v1/runs", json=payload, headers=headers)
        response.raise_for_status()
        remote_run_id = str(response.json()["run_id"])
        await self._emit(
            on_progress,
            {
                "event": "hermes_run_started",
                "agent_id": request.metadata["agent_id"],
                "remote_run_id": remote_run_id,
            },
        )

        try:
            async with asyncio.timeout(request.timeout_seconds):
                terminal = await self._poll_until_terminal(
                    remote_run_id,
                    request,
                    on_progress,
                )
        except (TimeoutError, asyncio.CancelledError):
            await self._stop(remote_run_id)
            raise

        status = str(terminal.get("status"))
        if status != "completed":
            return AgentResult(
                status=(
                    AgentStatus.CANCELLED if status == "cancelled" else AgentStatus.FAILED
                ),
                runtime="hermes",
                provider="deepseek",
                model=str(terminal.get("model", self._model)),
                remote_run_id=remote_run_id,
                raw_output=str(terminal.get("output", "")),
                error_code=f"hermes_{status}",
                error_message=str(terminal.get("error", f"Hermes Run 状态为 {status}")),
            )

        raw_output = str(terminal.get("output", ""))
        try:
            structured_output = self._parse_json(raw_output)
            validate(structured_output, request.output_schema)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            raise HermesRuntimeError(
                f"Hermes 输出不符合 {request.metadata['agent_id']} Schema：{exc}"
            ) from exc

        await self._emit(
            on_progress,
            {
                "event": "hermes_run_completed",
                "agent_id": request.metadata["agent_id"],
                "remote_run_id": remote_run_id,
            },
        )
        return AgentResult(
            status=AgentStatus.SUCCEEDED,
            structured_output=structured_output,
            raw_output=raw_output,
            runtime="hermes",
            provider="deepseek",
            model=str(terminal.get("model", self._model)),
            remote_run_id=remote_run_id,
            usage=terminal.get("usage") or {},
        )

    async def health(self) -> dict[str, Any]:
        """读取 Hermes 详细健康状态。"""

        response = await self._client.get("/health/detailed")
        response.raise_for_status()
        return cast(dict[str, Any], response.json())

    async def aclose(self) -> None:
        """只关闭由当前 Adapter 创建的客户端。"""

        if self._owns_client:
            await self._client.aclose()

    async def _poll_until_terminal(
        self,
        remote_run_id: str,
        request: AgentRequest,
        on_progress: ProgressCallback | None,
    ) -> dict[str, Any]:
        last_status: str | None = None
        while True:
            response = await self._client.get(f"/v1/runs/{remote_run_id}")
            response.raise_for_status()
            current = cast(dict[str, Any], response.json())
            status = str(current.get("status"))
            if status != last_status:
                await self._emit(
                    on_progress,
                    {
                        "event": "hermes_status_changed",
                        "agent_id": request.metadata["agent_id"],
                        "remote_run_id": remote_run_id,
                        "status": status,
                    },
                )
                last_status = status
            if status in self.TERMINAL_STATUSES:
                return current
            await asyncio.sleep(self._poll_interval)

    async def _stop(self, remote_run_id: str) -> None:
        try:
            await self._client.post(f"/v1/runs/{remote_run_id}/stop")
        except httpx.HTTPError:
            # 原始超时或取消更重要；停止失败由 Hermes 健康监控继续暴露。
            return

    @staticmethod
    async def _emit(
        callback: ProgressCallback | None,
        event: dict[str, Any],
    ) -> None:
        if callback is not None:
            await callback(event)

    @staticmethod
    def _parse_json(raw_output: str) -> dict[str, Any]:
        """兼容模型偶尔返回的 JSON Markdown 围栏。"""

        cleaned = _JSON_FENCE.sub("", raw_output.strip()).strip()
        value = json.loads(cleaned)
        if not isinstance(value, dict):
            raise ValueError("顶层输出必须是 JSON 对象")
        return cast(dict[str, Any], value)
