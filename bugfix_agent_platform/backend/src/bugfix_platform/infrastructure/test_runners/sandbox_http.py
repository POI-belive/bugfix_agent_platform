"""调用独立 Sandbox Runner 的 HTTP TestRunner。"""

from __future__ import annotations

import httpx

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

        response = await self._client.post(
            "/v1/tests/run",
            json={
                "workspace_relative": f"{workspace.run_id}/project",
                "command": command,
                "timeout_seconds": timeout_seconds,
                "image": self._image,
                "network_enabled": False,
            },
        )
        response.raise_for_status()
        return TestReport.model_validate(response.json())
