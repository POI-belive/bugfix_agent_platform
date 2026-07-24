"""Sandbox Runner 输入边界测试。"""

import pytest
from pydantic import ValidationError

from bugfix_platform.sandbox_runner.app import SandboxRequest


def test_sandbox_request_rejects_parent_path() -> None:
    """Runner 不接受 `..` 路径逃逸。"""

    with pytest.raises(ValidationError):
        SandboxRequest(
            workspace_relative="../other-project",
            command=["python", "-m", "pytest"],
            image="python:3.12-slim",
        )


def test_sandbox_request_requires_argv() -> None:
    """测试命令必须是参数数组，不能传入 Shell 字符串。"""

    with pytest.raises(ValidationError):
        SandboxRequest.model_validate(
            {
                "workspace_relative": "run/project",
                "command": "pytest -q",
                "image": "python:3.12-slim",
            }
        )

