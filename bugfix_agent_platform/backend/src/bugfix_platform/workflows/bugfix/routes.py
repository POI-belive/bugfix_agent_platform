"""父图和子图的条件路由。"""

from __future__ import annotations

from typing import Literal

from langgraph.types import Send

from bugfix_platform.config import get_settings
from bugfix_platform.workflows.bugfix.state import BugFixState, InvestigationState


def route_after_triage(
    state: BugFixState,
) -> Literal["request_more_information", "investigation"]:
    """信息不足或未获豁免的高风险 Bug 进入人工补充。"""

    triage = state["triage"]
    if not triage["ready"]:
        return "request_more_information"
    if triage["risk_level"] == "high" and not state.get("risk_override", False):
        return "request_more_information"
    return "investigation"


def dispatch_investigations(state: InvestigationState) -> list[Send]:
    """把主管计划动态扇出为多个 Investigator 节点。"""

    shared = {
        "run_id": state["run_id"],
        "bug": state["bug"],
        "workspace": state["workspace"],
    }
    return [
        Send("investigator_agent", {**shared, "investigation_task": task})
        for task in state["investigation_plan"]["tasks"]
    ]


def route_after_validation(
    state: BugFixState,
) -> Literal["human_approval", "repair", "fail_run", "platform_failure"]:
    """按验证失败类型路由，平台异常不得消耗代码修复轮次。"""

    outcome = state.get("validation_outcome")
    if outcome == "platform_error":
        return "platform_failure"
    if outcome == "passed" or state["validation_passed"]:
        return "human_approval"
    if state["iteration"] >= get_settings().max_repair_iterations:
        return "fail_run"
    return "repair"


def route_after_approval(
    state: BugFixState,
) -> Literal["deliver", "repair", "fail_run"]:
    """人工拒绝时携带反馈返回 Fixer。"""

    if state["approval"]["approved"]:
        return "deliver"
    if state["iteration"] >= get_settings().max_repair_iterations:
        return "fail_run"
    return "repair"
