"""调用独立 Sandbox Runner 的 HTTP TestRunner。"""

from __future__ import annotations

import hashlib
import json

import httpx

from bugfix_platform.application.errors import (
    ExternalServiceError,
    RetryableExternalServiceError,
)
from bugfix_platform.domain.models import TestReport, WorkspaceRef


class SandboxHttpTestRunner:
    """LangGraph 只提交受限测试请求，不接触 Docker Socket。"""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        image: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._image = image
        self._client = client or httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(30, read=900),
        )

    async def run(
        self,
        workspace: WorkspaceRef,
        command: list[str],
        timeout_seconds: float,
    ) -> TestReport:
        """以 Run 相对路径调用 Runner，避免传入任意宿主路径。"""

        command_hash = hashlib.sha256(
            json.dumps(command, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        try:
            response = await self._client.post(
                "/v1/tests/run",
                json={
                    "workspace_relative": f"{workspace.run_id}/project",
                    "command": command,
                    "timeout_seconds": timeout_seconds,
                    "image": self._image,
                    "network_enabled": False,
                },
                headers={
                    "Idempotency-Key": f"{workspace.run_id}:test:{command_hash}"
                },
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
            # 只重试尚未建立连接的情况；ReadTimeout 可能意味着测试仍在服务端运行。
            raise RetryableExternalServiceError(
                "SANDBOX_CONNECT_ERROR",
                str(exc),
                service="sandbox",
            ) from exc
        if response.status_code in {502, 503, 504}:
            raise RetryableExternalServiceError(
                f"SANDBOX_HTTP_{response.status_code}",
                response.text[-2000:],
                service="sandbox",
            )
        if response.is_error:
            raise ExternalServiceError(
                f"SANDBOX_HTTP_{response.status_code}",
                response.text[-2000:],
                service="sandbox",
            )
        return TestReport.model_validate(response.json())
