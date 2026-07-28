"""本地目录白名单、隔离复制与 Diff 测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from bugfix_platform.infrastructure.repositories.local_directory import (
    LocalDirectoryRepositoryProvider,
)


def test_workspace_is_copied_and_diff_is_generated(
    tmp_path: Path,
    sample_root: Path,
) -> None:
    """修改运行副本后应产生 Patch，源文件保持不变。"""

    provider = LocalDirectoryRepositoryProvider(
        allowed_root=sample_root,
        workspace_root=tmp_path / "workspaces",
        agent_workspace_root=Path("/workspace-data"),
    )
    source = sample_root / "division_bug"
    workspace = provider.prepare_workspace(source, "run-1")
    target = workspace.host_path / "src" / "calculator" / "core.py"
    original = (source / "src" / "calculator" / "core.py").read_text(encoding="utf-8")
    target.write_text(original.replace("return 0", 'raise ValueError("zero")'), encoding="utf-8")

    diff = provider.build_diff(workspace)

    assert "raise ValueError" in diff
    assert provider.changed_files(workspace) == ["src/calculator/core.py"]
    assert provider.fingerprint(workspace)
    assert (source / "src" / "calculator" / "core.py").read_text(encoding="utf-8") == original


def test_workspace_rejects_path_outside_allowlist(
    tmp_path: Path,
    sample_root: Path,
) -> None:
    """任意宿主路径不能绕过 LOCAL_PROJECTS_ROOT。"""

    provider = LocalDirectoryRepositoryProvider(
        allowed_root=sample_root,
        workspace_root=tmp_path / "workspaces",
        agent_workspace_root=Path("/workspace-data"),
    )
    outside = tmp_path / "outside"
    outside.mkdir()

    with pytest.raises(ValueError, match="白名单"):
        provider.prepare_workspace(outside, "run-2")
