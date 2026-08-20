"""BugFix 工作流的可序列化状态。"""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def merge_investigation_results(
    current: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """按任务 ID 合并并行调查结果，每个任务只保留最后一次有效结果。"""

    merged = {str(item["task_id"]): item for item in current}
    for item in incoming:
        merged[str(item["task_id"])] = item
    return list(merged.values())


def merge_review_results(
    current: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """按 Reviewer ID 合并并行审查结果。"""

    merged = {str(item["reviewer_id"]): item for item in current}
    for item in incoming:
        merged[str(item["reviewer_id"])] = item
    return list(merged.values())


def merge_unique_strings(
    current: list[str],
    incoming: list[str],
) -> list[str]:
    """合并并行节点返回的文件路径并保持确定性顺序。"""

    return sorted({*current, *incoming})


def merge_platform_errors(
    current: list[dict[str, Any]],
    incoming: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """按组件合并并行验证节点产生的平台错误。"""

    merged = {str(item["component"]): item for item in current}
    for item in incoming:
        merged[str(item["component"])] = item
    return list(merged.values())


class BugFixState(TypedDict, total=False):
    """父图和子图共享的状态。

    大日志、完整代码和 Patch 不直接放入 State，只保存产物路径或必要摘要。
    """

    # Studio 输入
    project_path: str
    bug_title: str
    bug_description: str
    reproduction_steps: list[str]
    expected_behavior: str
    actual_behavior: str
    test_command: list[str] | str

    # 运行上下文
    run_id: str
    bug: dict[str, Any]
    workspace: dict[str, Any]
    risk_override: bool
    skill_observation: dict[str, Any]

    # Agent 阶段产物
    triage: dict[str, Any]
    investigation_plan: dict[str, Any]
    investigation_task: dict[str, Any]
    investigation_results: Annotated[
        list[dict[str, Any]],
        merge_investigation_results,
    ]
    repair_plan: dict[str, Any]
    code_repair: dict[str, Any]
    test_repair: dict[str, Any]
    repair: dict[str, Any]
    review_results: Annotated[
        list[dict[str, Any]],
        merge_review_results,
    ]
    review: dict[str, Any]
    actual_changed_files: Annotated[list[str], merge_unique_strings]

    # 验证、返工和人工审批
    iteration: int
    test_report: dict[str, Any]
    validation_passed: bool
    validation_outcome: str
    validation_feedback: list[str]
    quality_gate_report: dict[str, Any]
    platform_errors: list[dict[str, Any]]
    approval: dict[str, Any]

    # 最终输出
    final_status: str
    artifact_refs: dict[str, str]
    diagnostics: Annotated[list[dict[str, Any]], operator.add]


class TriageInput(TypedDict):
    """分诊子图输入。"""

    run_id: str
    bug: dict[str, Any]
    workspace: dict[str, Any]


class TriageState(TriageInput, total=False):
    """分诊子图内部状态。"""

    triage: dict[str, Any]


class TriageOutput(TypedDict):
    """分诊子图只向父图返回结论。"""

    triage: dict[str, Any]


class InvestigationInput(TypedDict):
    """调查子图输入，不携带旧调查结果。"""

    run_id: str
    bug: dict[str, Any]
    triage: dict[str, Any]
    workspace: dict[str, Any]


class InvestigationState(InvestigationInput, total=False):
    """调查子图内部状态。"""

    investigation_plan: dict[str, Any]
    investigation_task: dict[str, Any]
    investigation_results: Annotated[
        list[dict[str, Any]],
        merge_investigation_results,
    ]


class InvestigationOutput(TypedDict):
    """调查子图输出。"""

    investigation_plan: dict[str, Any]
    investigation_results: list[dict[str, Any]]


class RepairInput(TypedDict):
    """修复子图输入。"""

    run_id: str
    bug: dict[str, Any]
    workspace: dict[str, Any]
    investigation_results: list[dict[str, Any]]
    validation_feedback: list[str]
    iteration: int


class RepairState(RepairInput, total=False):
    """修复子图内部状态。"""

    repair_plan: dict[str, Any]
    code_repair: dict[str, Any]
    test_repair: dict[str, Any]
    repair: dict[str, Any]


class RepairOutput(TypedDict):
    """修复子图输出。"""

    repair_plan: dict[str, Any]
    code_repair: dict[str, Any]
    test_repair: dict[str, Any]
    repair: dict[str, Any]
    iteration: int


class ValidationInput(TypedDict):
    """验证子图输入。"""

    run_id: str
    bug: dict[str, Any]
    workspace: dict[str, Any]
    investigation_results: list[dict[str, Any]]
    repair: dict[str, Any]
    iteration: int
    test_command: list[str] | str


class ValidationState(ValidationInput, total=False):
    """验证子图内部状态。"""

    test_report: dict[str, Any]
    review_results: Annotated[
        list[dict[str, Any]],
        merge_review_results,
    ]
    review: dict[str, Any]
    actual_changed_files: Annotated[list[str], merge_unique_strings]
    validation_passed: bool
    validation_outcome: str
    validation_feedback: list[str]
    quality_gate_report: dict[str, Any]
    platform_errors: Annotated[
        list[dict[str, Any]],
        merge_platform_errors,
    ]


class ValidationOutput(TypedDict):
    """验证子图输出。"""

    test_report: dict[str, Any]
    review_results: list[dict[str, Any]]
    review: dict[str, Any]
    actual_changed_files: list[str]
    validation_passed: bool
    validation_outcome: str
    validation_feedback: list[str]
    quality_gate_report: dict[str, Any]
    platform_errors: list[dict[str, Any]]
