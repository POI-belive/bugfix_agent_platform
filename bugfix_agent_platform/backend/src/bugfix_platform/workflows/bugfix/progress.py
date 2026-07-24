"""把 Agent Runtime 进度转换为 LangGraph Custom Stream。"""

from __future__ import annotations

from typing import Any

from langgraph.config import get_stream_writer

from bugfix_platform.application.ports.agent_runtime import ProgressCallback


def progress_callback(node_id: str) -> ProgressCallback:
    """创建带节点标识的异步进度回调。"""

    writer = get_stream_writer()

    async def emit(event: dict[str, Any]) -> None:
        writer({"node_id": node_id, **event})

    return emit

