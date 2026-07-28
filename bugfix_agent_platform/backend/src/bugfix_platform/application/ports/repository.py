"""代码来源与隔离工作区端口。"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from bugfix_platform.domain.models import WorkspaceRef


class RepositoryProvider(Protocol):
    """第一阶段由本地目录实现，后续可替换为 GitLab。"""

    def prepare_workspace(self, source_path: Path, run_id: str) -> WorkspaceRef:
        """从只读源项目创建独立可写副本。"""

    def build_diff(self, workspace: WorkspaceRef) -> str:
        """生成源项目与运行副本之间的统一 Diff。"""

    def changed_files(self, workspace: WorkspaceRef) -> list[str]:
        """返回相对源项目发生变化的全部文件路径。"""

    def fingerprint(self, workspace: WorkspaceRef) -> str:
        """计算工作区内容指纹，用于检测只读 Agent 越权修改。"""
