"""测试、审查汇合与质量门禁节点。"""

from __future__ import annotations

from typing import Any

from bugfix_platform.bootstrap import get_container
from bugfix_platform.domain.models import WorkspaceRef
from bugfix_platform.workflows.bugfix.state import ValidationState


async def run_tests(state: ValidationState) -> dict[str, Any]:
    """通过 TestRunner 执行测试，节点本身不运行 Shell。"""

    workspace = WorkspaceRef.model_validate(state["workspace"])
    command = state["test_command"]
    if isinstance(command, str):
        raise TypeError("intake 节点应已将 test_command 规范化为参数数组")
    report = await get_container().test_runner.run(
        workspace=workspace,
        command=command,
        timeout_seconds=600,
    )
    return {"test_report": report.model_dump(mode="json")}


def quality_gate(state: ValidationState) -> dict[str, Any]:
    """只有测试和独立审查同时通过才能进入人工审批。"""

    feedback: list[str] = []
    if not state["test_report"]["passed"]:
        feedback.append(
            "测试失败："
            + (state["test_report"].get("stderr") or state["test_report"].get("stdout", ""))
        )
    if not state["review"]["approved"]:
        feedback.extend(state["review"].get("findings", []))
        if not state["review"].get("findings"):
            feedback.append(state["review"].get("summary", "Reviewer 未批准"))
    passed = not feedback
    return {
        "validation_passed": passed,
        "validation_feedback": feedback,
    }
