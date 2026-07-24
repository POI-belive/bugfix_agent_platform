"""运行产物持久化端口。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol


class ArtifactStore(Protocol):
    """保存大对象，LangGraph State 只保留引用。"""

    def write_text(self, run_id: str, name: str, content: str) -> Path:
        """保存文本产物。"""

    def write_json(self, run_id: str, name: str, content: dict[str, Any]) -> Path:
        """保存 JSON 产物。"""
