"""父图通用节点。"""

from __future__ import annotations

import asyncio
import json
import shlex
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from langgraph.types import interrupt
from pydantic import ValidationError

from bugfix_platform.application.errors import HumanInputValidationError
from bugfix_platform.bootstrap import get_container
from bugfix_platform.config import get_settings
from bugfix_platform.domain.models import ApprovalDecision, BugTicket, WorkspaceRef
from bugfix_platform.workflows.bugfix.state import BugFixState

_APPROVAL_EXAMPLES = (
    '{"approved": true}',
    '{"approved": false, "feedback": "请补充边界测试"}',
)
_DEFAULT_BUG_TITLE = "待推断的应用问题"
_DEFAULT_BUG_DESCRIPTION = (
    "用户未提供明确 Bug 描述。请结合项目代码、现有测试、项目内 BUG.md/"
    "README 等线索，以及测试执行结果，主动推断最可能的问题。若证据不足以形成"
    "可验证修复，请在分诊阶段请求人工补充信息。"
)


def _approval_input_error(
    code: str,
    message: str,
    *,
    received_type: str,
) -> HumanInputValidationError:
    """创建格式统一、可被前端直接展示的人工审批异常。"""

    return HumanInputValidationError(
        code,
        message,
        received_type=received_type,
        examples=_APPROVAL_EXAMPLES,
    )


def parse_approval_response(response: Any) -> ApprovalDecision:
    """把 Studio/API 的多种常见输入规范化为严格的审批模型。

    支持 JSON 对象、JSON 字符串和直接布尔值。对象内的 ``approved`` 必须是
    真正的布尔值，不能使用字符串 ``"true"``/``"false"``，避免 Python 将
    非空字符串错误地判断为批准。
    """

    normalized: object = response
    if isinstance(response, str):
        stripped = response.strip()
        if not stripped:
            raise _approval_input_error(
                "APPROVAL_EMPTY_INPUT",
                "人工审批输入为空，请在当前 Interrupt 的 Response 中填写审批 JSON",
                received_type="empty string",
            )
        try:
            normalized = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise _approval_input_error(
                "APPROVAL_INVALID_JSON",
                f"人工审批输入不是合法 JSON（第 {exc.lineno} 行第 {exc.colno} 列）",
                received_type="string",
            ) from exc

    if type(normalized) is bool:
        normalized = {"approved": normalized}

    if not isinstance(normalized, Mapping):
        raise _approval_input_error(
            "APPROVAL_EXPECTED_OBJECT",
            "人工审批结果必须是 JSON 对象或布尔值",
            received_type=type(normalized).__name__,
        )

    payload = dict(normalized)
    if "approved" not in payload:
        raise _approval_input_error(
            "APPROVAL_MISSING_FIELD",
            "人工审批结果缺少必填字段 approved",
            received_type="object",
        )
    if type(payload["approved"]) is not bool:
        raise _approval_input_error(
            "APPROVAL_INVALID_BOOLEAN",
            "approved 必须是 JSON 布尔值 true 或 false，不能使用带引号的字符串",
            received_type=f"object.approved={type(payload['approved']).__name__}",
        )

    feedback = payload.get("feedback", "")
    if not isinstance(feedback, str):
        raise _approval_input_error(
            "APPROVAL_INVALID_FEEDBACK",
            "feedback 必须是字符串",
            received_type=f"object.feedback={type(feedback).__name__}",
        )
    payload["feedback"] = feedback.strip()
    if payload["approved"] is False and not payload["feedback"]:
        raise _approval_input_error(
            "APPROVAL_FEEDBACK_REQUIRED",
            "拒绝修复时必须填写非空 feedback，供 Fixer 下一轮返工",
            received_type="object",
        )

    try:
        return ApprovalDecision.model_validate(payload)
    except ValidationError as exc:
        raise _approval_input_error(
            "APPROVAL_SCHEMA_INVALID",
            f"人工审批数据不符合约束：{exc.errors(include_url=False)}",
            received_type="object",
        ) from exc


def _optional_text(state: BugFixState, key: str) -> str:
    """读取可选输入字段，并把 None/空白统一视为缺失。"""

    value = state.get(key)
    return value.strip() if isinstance(value, str) else ""


def _optional_steps(state: BugFixState) -> list[str]:
    """读取可选复现步骤，过滤空行和非字符串值。"""

    steps = state.get("reproduction_steps", [])
    if not isinstance(steps, list):
        return []
    return [step.strip() for step in steps if isinstance(step, str) and step.strip()]


def _build_bug_ticket(state: BugFixState) -> BugTicket:
    """把可能很粗糙的外部输入整理为 Agent 可消费的 Bug 单。"""

    title = _optional_text(state, "bug_title") or _DEFAULT_BUG_TITLE
    provided_description = _optional_text(state, "bug_description")
    description_parts = [provided_description] if provided_description else []

    expected_behavior = _optional_text(state, "expected_behavior")
    actual_behavior = _optional_text(state, "actual_behavior")
    reproduction_steps = _optional_steps(state)

    if not description_parts:
        description_parts.append(_DEFAULT_BUG_DESCRIPTION)
    if expected_behavior:
        description_parts.append(f"用户提供的预期行为：{expected_behavior}")
    if actual_behavior:
        description_parts.append(f"用户提供的实际行为：{actual_behavior}")
    if reproduction_steps:
        description_parts.append("用户提供的复现线索：\n" + "\n".join(reproduction_steps))

    return BugTicket(
        title=title,
        description="\n\n".join(description_parts),
        reproduction_steps=reproduction_steps,
        expected_behavior=expected_behavior or None,
        actual_behavior=actual_behavior or None,
    )


async def intake(state: BugFixState) -> dict[str, Any]:
    """校验输入并创建隔离工作区；同一 Run 恢复时保持幂等。"""

    run_id = state.get("run_id") or uuid.uuid4().hex
    bug = _build_bug_ticket(state)
    source = Path(state["project_path"])
    if not source.is_absolute():
        source = get_settings().local_projects_root / source
    services = get_container()
    workspace = await asyncio.to_thread(
        services.repository.prepare_workspace,
        source,
        run_id,
    )
    skill_observation = await asyncio.to_thread(
        services.skill_observer.begin_run,
        run_id,
    )

    command = state.get("test_command", ["python", "-m", "pytest", "-q"])
    normalized_command = shlex.split(command) if isinstance(command, str) else command
    if not normalized_command:
        raise ValueError("测试命令不能为空")

    return {
        "run_id": run_id,
        "bug": bug.model_dump(mode="json"),
        "workspace": workspace.model_dump(mode="json"),
        "test_command": normalized_command,
        "iteration": state.get("iteration", 0),
        "risk_override": state.get("risk_override", False),
        "skill_observation": skill_observation,
        "final_status": "running",
        "diagnostics": [{"stage": "intake", "message": "输入与隔离工作区已准备"}],
    }


async def observe_skills(state: BugFixState) -> dict[str, Any]:
    """记录 Hermes 生成 Skill 在本次 Run 中的变化。"""

    observation = await asyncio.to_thread(
        get_container().skill_observer.complete_run,
        state["run_id"],
        state.get("skill_observation", {}),
    )
    summary = observation.get("summary", {})
    generated_added = int(summary.get("generated_added_count", 0))
    generated_modified = int(summary.get("generated_modified_count", 0))
    conflict_count = int(summary.get("conflict_count", 0))
    return {
        "skill_observation": observation,
        "diagnostics": [
            {
                "stage": "skill_observation",
                "message": (
                    "Skill 观测完成："
                    f"新增 {generated_added}，修改 {generated_modified}，"
                    f"冲突 {conflict_count}"
                ),
            }
        ],
    }


def request_more_information(state: BugFixState) -> dict[str, Any]:
    """暂停工作流，让人工补充信息或显式接受高风险。"""

    triage = state["triage"]
    response = interrupt(
        {
            "kind": "bug_information_required",
            "run_id": state["run_id"],
            "risk_level": triage["risk_level"],
            "missing_information": triage["missing_information"],
            "reasoning": triage["reasoning"],
            "instructions": (
                "请补充 additional_description；若仅因高风险暂停，"
                "可设置 allow_high_risk=true。"
            ),
        }
    )
    if not isinstance(response, dict):
        raise ValueError("人工补充信息必须是 JSON 对象")

    bug = dict(state["bug"])
    additional = str(response.get("additional_description", "")).strip()
    if additional:
        bug["description"] = f"{bug['description']}\n\n人工补充：{additional}"
    return {
        "bug": bug,
        "risk_override": bool(response.get("allow_high_risk", False)),
        "diagnostics": [{"stage": "human_info", "message": "已接收人工补充信息"}],
    }


def human_approval(state: BugFixState) -> dict[str, Any]:
    """展示真实 Diff 和验证结论，并以可恢复方式等待人工审批。"""

    workspace = WorkspaceRef.model_validate(state["workspace"])
    diff = get_container().repository.build_diff(workspace)
    approval_payload: dict[str, Any] = {
        "kind": "patch_approval",
        "run_id": state["run_id"],
        "iteration": state["iteration"],
        "diff": diff,
        "test_report": state["test_report"],
        "review": state["review"],
        "review_results": state.get("review_results", []),
        "quality_gate_report": state.get("quality_gate_report", {}),
        "skill_observation": state.get("skill_observation", {}),
        "response_schema": {
            "type": "object",
            "required": ["approved"],
            "properties": {
                "approved": {"type": "boolean"},
                "feedback": {"type": "string"},
            },
        },
        "examples": list(_APPROVAL_EXAMPLES),
        "instructions": (
            "请在当前 Interrupt 的 Response 输入框提交 JSON。"
            "批准：{\"approved\": true}；拒绝时必须同时填写 feedback。"
        ),
    }
    response = interrupt(approval_payload)

    # 人工误输入属于可恢复的业务事件，不应让整个 LangGraph Run 进入 Error。
    # 每次校验失败都创建新的 Interrupt；恢复时 LangGraph 会按顺序重放旧输入，
    # 最终在新的 Interrupt 位置接收修正后的审批值。
    while True:
        try:
            decision = parse_approval_response(response)
            break
        except HumanInputValidationError as exc:
            response = interrupt(
                {
                    **approval_payload,
                    "kind": "patch_approval_correction_required",
                    "input_error": exc.as_payload(),
                    "instructions": (
                        f"上一次审批输入无效：{exc.message}。"
                        "请在这个新的 Interrupt 的 Response 输入框重新提交；"
                        "不要在工作流普通 Input 中填写。"
                    ),
                }
            )

    approved = decision.approved
    feedback = decision.feedback
    updates: dict[str, Any] = {
        "approval": decision.model_dump(mode="json"),
        "diagnostics": [
            {
                "stage": "approval",
                "message": "人工批准" if approved else "人工拒绝并要求返工",
            }
        ],
    }
    if not approved:
        updates["validation_feedback"] = [feedback or "人工审核未通过"]
    return updates


def deliver(state: BugFixState) -> dict[str, Any]:
    """生成最终 Patch 和运行摘要。"""

    services = get_container()
    workspace = WorkspaceRef.model_validate(state["workspace"])
    diff = services.repository.build_diff(workspace)
    patch_path = services.artifacts.write_text(state["run_id"], "changes.patch", diff)
    summary = {
        "run_id": state["run_id"],
        "status": "approved",
        "iteration": state["iteration"],
        "workspace": str(workspace.host_path),
        "triage": state["triage"],
        "investigation_results": state.get("investigation_results", []),
        "repair_plan": state.get("repair_plan", {}),
        "code_repair": state.get("code_repair", {}),
        "test_repair": state.get("test_repair", {}),
        "repair": state["repair"],
        "test_report": state["test_report"],
        "review_results": state.get("review_results", []),
        "review": state["review"],
        "quality_gate_report": state.get("quality_gate_report", {}),
        "approval": state["approval"],
        "skill_observation": state.get("skill_observation", {}),
    }
    summary_path = services.artifacts.write_json(state["run_id"], "summary.json", summary)
    return {
        "final_status": "approved",
        "artifact_refs": {
            "patch": str(patch_path),
            "summary": str(summary_path),
            "workspace": str(workspace.host_path),
        },
        "diagnostics": [{"stage": "deliver", "message": "最终产物已生成"}],
    }


def fail_run(state: BugFixState) -> dict[str, Any]:
    """返工次数耗尽后的终止节点。"""

    return {
        "final_status": "failed",
        "diagnostics": [
            {
                "stage": "failed",
                "message": f"已达到最大修复轮次：{state['iteration']}",
            }
        ],
    }


def platform_failure(state: BugFixState) -> dict[str, Any]:
    """外部服务或 Agent 执行异常重试耗尽后的终止节点。"""

    errors = state.get("platform_errors", [])
    components = "、".join(
        sorted({str(error.get("component", "unknown")) for error in errors})
    )
    return {
        "final_status": "platform_error",
        "diagnostics": [
            {
                "stage": "platform_failure",
                "message": (
                    f"平台组件执行失败：{components or 'unknown'}；"
                    "未消耗额外代码修复轮次，请修复服务后创建新 Run 或重试该节点"
                ),
            }
        ],
    }
