"""本地文件系统产物存储。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class LocalArtifactStore:
    """以 Run ID 隔离保存 Patch、报告和测试日志。"""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def write_text(self, run_id: str, name: str, content: str) -> Path:
        """原子需求较低的开发态文本写入。"""

        path = self._target(run_id, name)
        path.write_text(content, encoding="utf-8")
        return path

    def write_json(self, run_id: str, name: str, content: dict[str, Any]) -> Path:
        """使用 UTF-8 和可读缩进保存 JSON。"""

        return self.write_text(
            run_id,
            name,
            json.dumps(content, ensure_ascii=False, indent=2),
        )

    def _target(self, run_id: str, name: str) -> Path:
        if "/" in name or "\\" in name or name in {".", ".."}:
            raise ValueError(f"非法产物名称：{name}")
        directory = self._root / run_id
        directory.mkdir(parents=True, exist_ok=True)
        return directory / name

