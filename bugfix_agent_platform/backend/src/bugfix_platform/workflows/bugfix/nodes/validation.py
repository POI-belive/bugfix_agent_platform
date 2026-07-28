"""测试、审查汇合与质量门禁节点。"""

from __future__ import annotations

import asyncio
from pathlib import PurePosixPath
from typing import Any

from bugfix_platform.bootstrap import get_container
from bugfix_platform.config import get_settings
from bugfix_platform.domain.models import WorkspaceRef
from bugfix_platform.workflows.bugfix.state import ValidationState

_SENSITIVE_FILE_NAMES = {
    ".env",
    "id_dsa",
    "id_ed25519",
    "id_rsa",
}
_SENSITIVE_SUFFIXES = {".key", ".pem", ".p12", ".pfx"}


async def run_tests(state: ValidationState) -> dict[str, Any]:
    """通过 TestRunner 执行测试，节点本身不运行 Shell。"""

    workspace = WorkspaceRef.model_validate(state["workspace"])
    command = state["test_command"]
    if isinstance(command, str):
        raise TypeError("intake 节点应已将 test_command 规范化为参数数组")
    try:
        report = await get_container().test_runner.run(
            workspace=workspace,
            command=command,
            timeout_seconds=600,
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        # 测试断言失败应由 TestRunner 返回正常 TestReport；只有连接、协议、
        # 容器启动或重试耗尽等基础设施异常才进入这里。
        return {
            "test_report": {
                "passed": False,
                "command": command,
                "exit_code": -1,
                "stdout": "",
                "stderr": "测试基础设施执行失败，未获得可信测试结果",
                "duration_seconds": 0,
                "timed_out": False,
            },
            "platform_errors": [_platform_error("sandbox_runner", exc)],
        }
    return {"test_report": report.model_dump(mode="json")}


async def quality_gate(state: ValidationState) -> dict[str, Any]:
    """执行与模型结论无关的确定性质量策略。"""

    settings = get_settings()
    services = get_container()
    workspace = WorkspaceRef.model_validate(state["workspace"])
    workspace_diff = await asyncio.to_thread(
        services.repository.build_diff,
        workspace,
    )
    actual_changed_files = await asyncio.to_thread(
        services.repository.changed_files,
        workspace,
    )

    checks: list[dict[str, Any]] = []

    def record(
        check_id: str,
        passed: bool,
        message: str,
        *,
        failure_type: str = "repair",
    ) -> None:
        checks.append(
            {
                "id": check_id,
                "passed": passed,
                "blocking": True,
                "failure_type": failure_type,
                "message": message,
            }
        )

    declared = {str(path) for path in state["repair"].get("changed_files", [])}
    actual = {str(path) for path in actual_changed_files}
    platform_errors = state.get("platform_errors", [])
    platform_components = {
        str(error.get("component", "unknown")) for error in platform_errors
    }
    record(
        "platform_execution_healthy",
        not platform_errors,
        (
            "验证阶段外部组件运行正常"
            if not platform_errors
            else "验证阶段平台执行异常："
            + "；".join(
                f"[{error.get('component', 'unknown')}] "
                f"{error.get('code', 'UNKNOWN')}: {error.get('message', '')}"
                for error in platform_errors
            )
        ),
        failure_type="platform",
    )

    mismatch_messages: list[str] = []
    if declared != actual:
        undeclared = sorted(actual - declared)
        nonexistent = sorted(declared - actual)
        if undeclared:
            mismatch_messages.append(
                "存在 Fixer 未声明的真实变更文件：" + "、".join(undeclared)
            )
        if nonexistent:
            mismatch_messages.append(
                "Fixer 声明了实际未变更的文件：" + "、".join(nonexistent)
            )
    record(
        "declared_changes_match",
        not mismatch_messages,
        "；".join(mismatch_messages) if mismatch_messages else "Agent 声明与真实变更一致",
    )

    record(
        "patch_not_empty",
        bool(workspace_diff.strip()),
        "已生成非空 Patch" if workspace_diff.strip() else "工作区没有实际代码变更",
    )
    patch_bytes = len(workspace_diff.encode("utf-8"))
    record(
        "patch_size_limit",
        patch_bytes <= settings.max_patch_bytes,
        (
            f"Patch 大小 {patch_bytes} 字节，限制 {settings.max_patch_bytes} 字节"
        ),
    )
    record(
        "changed_file_count_limit",
        0 < len(actual) <= settings.max_changed_files,
        (
            f"真实变更文件数 {len(actual)}，允许范围 1..{settings.max_changed_files}"
        ),
    )

    sensitive = sorted(path for path in actual if _is_sensitive_path(path))
    record(
        "sensitive_files_unchanged",
        not sensitive,
        (
            "未修改敏感文件"
            if not sensitive
            else "禁止修改敏感文件：" + "、".join(sensitive)
        ),
    )

    test_changes = sorted(path for path in actual if _is_test_path(path))
    record(
        "regression_tests_changed",
        not settings.require_test_changes or bool(test_changes),
        (
            "检测到回归测试变更：" + "、".join(test_changes)
            if test_changes
            else "未检测到测试文件变更"
        ),
    )

    test_report = state["test_report"]
    tests_passed = (
        bool(test_report["passed"])
        and int(test_report["exit_code"]) == 0
        and not bool(test_report.get("timed_out"))
    )
    test_failure = (
        test_report.get("stderr") or test_report.get("stdout", "")
    )[-4000:]
    record(
        "sandbox_tests_passed",
        tests_passed,
        "沙箱测试通过" if tests_passed else "沙箱测试失败：" + test_failure,
        failure_type=(
            "platform" if "sandbox_runner" in platform_components else "repair"
        ),
    )

    reviews = state.get("review_results", [])
    reviewer_platform_failure = bool(
        platform_components & {"code_reviewer", "test_reviewer"}
    )
    record(
        "reviewer_quorum",
        len(reviews) >= settings.min_validation_reviewers,
        (
            f"收到 {len(reviews)} 份独立审查，"
            f"最低要求 {settings.min_validation_reviewers} 份"
        ),
        failure_type="platform" if reviewer_platform_failure else "repair",
    )
    rejected_reviewers = [
        str(review["reviewer_id"])
        for review in reviews
        if not bool(review.get("approved"))
    ]
    review_findings = [
        f"[{review['reviewer_id']}] {finding}"
        for review in reviews
        if not bool(review.get("approved"))
        for finding in review.get("findings", [])
    ]
    record(
        "all_reviewers_approved",
        not rejected_reviewers and bool(reviews),
        (
            "所有 Reviewer 均批准"
            if not rejected_reviewers and reviews
            else "未批准的 Reviewer：" + "、".join(rejected_reviewers)
            + ("；" + "；".join(review_findings) if review_findings else "")
        ),
        failure_type="platform" if reviewer_platform_failure else "repair",
    )

    test_tasks = state["repair"].get("plan", {}).get("test_tasks", [])
    acceptance_criteria = state["repair"].get("plan", {}).get(
        "acceptance_criteria",
        [],
    )
    record(
        "repair_plan_complete",
        bool(test_tasks) and bool(acceptance_criteria),
        (
            "修复计划包含测试任务和验收标准"
            if test_tasks and acceptance_criteria
            else "修复计划缺少测试任务或验收标准"
        ),
    )

    failed_checks = [
        check for check in checks if check["blocking"] and not check["passed"]
    ]
    feedback = [str(check["message"]) for check in failed_checks]
    passed = not feedback
    outcome = (
        "passed"
        if passed
        else (
            "platform_error"
            if any(check["failure_type"] == "platform" for check in failed_checks)
            else "repair_required"
        )
    )
    return {
        "actual_changed_files": actual_changed_files,
        "validation_passed": passed,
        "validation_outcome": outcome,
        "validation_feedback": feedback,
        "platform_errors": platform_errors,
        "quality_gate_report": {
            "passed": passed,
            "outcome": outcome,
            "checks": checks,
            "policy": {
                "min_validation_reviewers": settings.min_validation_reviewers,
                "max_changed_files": settings.max_changed_files,
                "max_patch_bytes": settings.max_patch_bytes,
                "require_test_changes": settings.require_test_changes,
            },
        },
    }


def _platform_error(component: str, exc: Exception) -> dict[str, Any]:
    """把不同 Adapter 异常压缩为可序列化、可展示的平台错误。"""

    code = str(getattr(exc, "code", type(exc).__name__))
    service = str(getattr(exc, "service", component))
    attempts = getattr(exc, "attempts", None)
    message = str(exc).strip() or type(exc).__name__
    return {
        "component": component,
        "service": service,
        "code": code,
        "message": message[-2000:],
        "attempts": attempts if isinstance(attempts, int) else 1,
    }


def _is_test_path(path: str) -> bool:
    """识别 Python 测试目录与常见测试文件名。"""

    relative = PurePosixPath(path)
    return (
        "tests" in relative.parts
        or relative.name.startswith("test_")
        or relative.name.endswith("_test.py")
    )


def _is_sensitive_path(path: str) -> bool:
    """阻止 Agent 修改凭据、私钥和环境变量文件。"""

    relative = PurePosixPath(path)
    name = relative.name.lower()
    return (
        name in _SENSITIVE_FILE_NAMES
        or name.startswith(".env.")
        or relative.suffix.lower() in _SENSITIVE_SUFFIXES
        or "secrets" in {part.lower() for part in relative.parts}
    )
