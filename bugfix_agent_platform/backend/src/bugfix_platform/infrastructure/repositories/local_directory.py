"""白名单本地目录的隔离复制与 Diff 实现。"""

from __future__ import annotations

import difflib
import hashlib
import shutil
from pathlib import Path

from bugfix_platform.domain.models import WorkspaceRef

_IGNORED_NAMES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "node_modules",
}


class LocalDirectoryRepositoryProvider:
    """只允许读取 `LOCAL_PROJECTS_ROOT` 下的 Python 项目。"""

    def __init__(
        self,
        *,
        allowed_root: Path,
        workspace_root: Path,
        agent_workspace_root: Path,
    ) -> None:
        self._allowed_root = allowed_root.resolve()
        self._workspace_root = workspace_root.resolve()
        self._agent_workspace_root = agent_workspace_root

    def prepare_workspace(self, source_path: Path, run_id: str) -> WorkspaceRef:
        """校验白名单后复制项目；绝不在源目录中执行 Agent。"""

        source = source_path.resolve()
        if not source.is_relative_to(self._allowed_root):
            raise ValueError(
                f"项目目录必须位于白名单根目录 {self._allowed_root} 下，收到：{source}"
            )
        if not source.is_dir():
            raise ValueError(f"项目目录不存在：{source}")

        destination = self._workspace_root / run_id / "project"
        if destination.exists():
            # 同一 Run 恢复时复用工作区，防止覆盖已完成的 Agent 修改。
            return self._workspace_ref(source, destination, run_id)

        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(
            source,
            destination,
            ignore=shutil.ignore_patterns(*_IGNORED_NAMES),
        )
        return self._workspace_ref(source, destination, run_id)

    def build_diff(self, workspace: WorkspaceRef) -> str:
        """对文本文件生成统一 Diff，并标记新增或删除文件。"""

        source_files = self._relative_files(workspace.source_path)
        work_files = self._relative_files(workspace.host_path)
        chunks: list[str] = []
        for relative in sorted(source_files | work_files):
            before_path = workspace.source_path / relative
            after_path = workspace.host_path / relative
            before = self._read_text(before_path)
            after = self._read_text(after_path)
            if before is None and after is None:
                continue
            if before == after:
                continue
            chunks.extend(
                difflib.unified_diff(
                    [] if before is None else before.splitlines(keepends=True),
                    [] if after is None else after.splitlines(keepends=True),
                    fromfile=f"a/{relative}",
                    tofile=f"b/{relative}",
                )
            )
        return "".join(chunks)

    def changed_files(self, workspace: WorkspaceRef) -> list[str]:
        """列出全部真实变更，包括无法进入文本 Patch 的二进制文件。"""

        source_files = self._relative_files(workspace.source_path)
        work_files = self._relative_files(workspace.host_path)
        changed: list[str] = []
        for relative in sorted(source_files | work_files):
            before_path = workspace.source_path / relative
            after_path = workspace.host_path / relative
            if not before_path.exists() or not after_path.exists():
                changed.append(relative.as_posix())
                continue
            if before_path.read_bytes() != after_path.read_bytes():
                changed.append(relative.as_posix())
        return changed

    def fingerprint(self, workspace: WorkspaceRef) -> str:
        """对相对路径和文件内容计算稳定 SHA-256。"""

        digest = hashlib.sha256()
        for relative in sorted(self._relative_files(workspace.host_path)):
            digest.update(relative.as_posix().encode("utf-8"))
            digest.update(b"\0")
            with (workspace.host_path / relative).open("rb") as file:
                while chunk := file.read(1024 * 1024):
                    digest.update(chunk)
            digest.update(b"\0")
        return digest.hexdigest()

    def _workspace_ref(self, source: Path, destination: Path, run_id: str) -> WorkspaceRef:
        return WorkspaceRef(
            run_id=run_id,
            source_path=source,
            host_path=destination,
            agent_path=self._agent_workspace_root / run_id / "project",
        )

    @staticmethod
    def _relative_files(root: Path) -> set[Path]:
        return {
            path.relative_to(root)
            for path in root.rglob("*")
            if path.is_file() and not any(part in _IGNORED_NAMES for part in path.parts)
        }

    @staticmethod
    def _read_text(path: Path) -> str | None:
        if not path.exists():
            return None
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            # 二进制文件不进入文本 Patch，后续可扩展为独立 Artifact。
            return None
