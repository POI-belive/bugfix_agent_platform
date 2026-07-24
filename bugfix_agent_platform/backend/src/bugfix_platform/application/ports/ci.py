"""为第二阶段 GitLab CI 预留的端口。"""

from __future__ import annotations

from typing import Any, Protocol


class CiProvider(Protocol):
    """屏蔽 GitLab Pipeline API 和未来其他 CI 实现。"""

    async def trigger(self, repository_id: str, ref: str) -> str:
        """触发 Pipeline 并返回 ID。"""

    async def get_status(self, pipeline_id: str) -> dict[str, Any]:
        """查询 Pipeline 状态与失败 Job 摘要。"""

