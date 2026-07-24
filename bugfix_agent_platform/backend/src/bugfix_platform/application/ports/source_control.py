"""为第二阶段 GitLab 分支、Commit 与 Merge Request 预留的端口。"""

from __future__ import annotations

from typing import Protocol

from bugfix_platform.domain.models import WorkspaceRef


class SourceControlProvider(Protocol):
    """工作流只依赖该协议，不直接依赖 GitLab SDK。"""

    async def create_branch(self, workspace: WorkspaceRef, branch_name: str) -> str:
        """创建修复分支并返回分支引用。"""

    async def commit(self, workspace: WorkspaceRef, message: str) -> str:
        """提交当前工作区并返回 Commit SHA。"""

    async def push(self, workspace: WorkspaceRef, branch_name: str) -> None:
        """推送修复分支。"""

    async def create_merge_request(
        self,
        *,
        branch_name: str,
        target_branch: str,
        title: str,
        description: str,
    ) -> str:
        """创建 Merge Request 并返回 URL 或平台 ID。"""

    async def merge_after_approval(self, merge_request_id: str) -> str:
        """在审批与 CI 均通过后合并，并返回合并 Commit SHA。"""

