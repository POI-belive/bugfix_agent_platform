"""父图通用节点。"""

from __future__ import annotations

import shlex
import uuid
from pathlib import Path
from typing import Any

from langgraph.types import interrupt

from bugfix_platform.bootstrap import get_container
from bugfix_platform.config import get_settings
from bugfix_platform.domain.models import BugTicket, WorkspaceRef
from bugfix_platform.workflows.bugfix.state import BugFixState


def intake(state: BugFixState) -> dict[str, Any]:
    """校验输入并创建隔离工作区；同一 Run 恢复时保持幂等。"""

    run_id = state.get("run_id") or uuid.uuid4().hex
    bug = BugTicket(
        title=state["bug_title"],
        description=state["bug_description"],
        reproduction_steps=state.get("reproduction_steps", []),
        expected_behavior=state.get("expected_behavior") or None,
        actual_behavior=state.get("actual_behavior") or None,
    )
    source = Path(state["project_path"])
    if not source.is_absolute():
        source = get_settings().local_projects_root / source
    workspace = get_container().repository.prepare_workspace(source, run_id)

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
        "final_status": "running",
        "diagnostics": [{"stage": "intake", "message": "输入与隔离工作区已准备"}],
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
    """展示真实 Diff 和验证结论，并等待人工批准或拒绝。"""

    workspace = WorkspaceRef.model_validate(state["workspace"])
    diff = get_container().repository.build_diff(workspace)
    response = interrupt(
        {
            "kind": "patch_approval",
            "run_id": state["run_id"],
            "iteration": state["iteration"],
            "diff": diff,
            "test_report": state["test_report"],
            "review": state["review"],
            "instructions": "请提交 approved=true，或 approved=false 并填写 feedback。",
        }
    )
    if not isinstance(response, dict) or "approved" not in response:
        raise ValueError("人工审批结果必须包含 approved 布尔值")
    approved = bool(response["approved"])
    feedback = str(response.get("feedback", "")).strip()
    updates: dict[str, Any] = {
        "approval": {"approved": approved, "feedback": feedback},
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
        "repair": state["repair"],
        "test_report": state["test_report"],
        "review": state["review"],
        "approval": state["approval"],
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

