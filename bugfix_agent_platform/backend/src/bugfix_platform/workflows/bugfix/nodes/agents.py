"""调用专业 Agent 的节点。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from bugfix_platform.bootstrap import get_container
from bugfix_platform.domain.models import AgentStatus, WorkspaceRef
from bugfix_platform.workflows.bugfix.progress import progress_callback
from bugfix_platform.workflows.bugfix.state import (
    BugFixState,
    InvestigationState,
    RepairState,
    TriageState,
    ValidationState,
)


async def triage_agent(state: TriageState) -> dict[str, Any]:
    """调用分诊 Agent 规范化 Bug 并判断完整性。"""

    result = await _execute(
        "triage",
        "triage_agent",
        state,
        {"bug": state["bug"], "workspace": state["workspace"]},
    )
    return {"triage": result}


async def supervisor_agent(state: InvestigationState) -> dict[str, Any]:
    """调用主管 Agent 生成动态调查计划。"""

    result = await _execute(
        "supervisor",
        "supervisor_agent",
        state,
        {
            "bug": state["bug"],
            "triage": state["triage"],
            "workspace": state["workspace"],
        },
    )
    return {
        "investigation_plan": result,
    }


async def investigator_agent(state: InvestigationState) -> dict[str, Any]:
    """执行主管分发的单个调查任务。"""

    task = state["investigation_task"]
    result = await _execute(
        "investigator",
        f"investigator:{task['id']}",
        state,
        {
            "bug": state["bug"],
            "investigation_task": task,
            "workspace": state["workspace"],
        },
    )
    return {"investigation_results": [result]}


def aggregate_investigation(state: BugFixState) -> dict[str, Any]:
    """显式标记并行调查汇合点，便于 Studio 查看。"""

    return {
        "diagnostics": [
            {
                "stage": "investigation_aggregate",
                "message": f"已汇总 {len(state.get('investigation_results', []))} 项调查结果",
            }
        ]
    }


async def fixer_agent(state: RepairState) -> dict[str, Any]:
    """让 Fixer 在隔离工作区直接修改 Python 代码。"""

    iteration = state.get("iteration", 0) + 1
    result = await _execute(
        "fixer",
        f"fixer:{iteration}",
        state,
        {
            "bug": state["bug"],
            "investigation_results": state.get("investigation_results", []),
            "validation_feedback": state.get("validation_feedback", []),
            "iteration": iteration,
            "workspace": state["workspace"],
        },
    )
    return {
        "repair": result,
        "iteration": iteration,
    }


async def reviewer_agent(state: ValidationState) -> dict[str, Any]:
    """独立 Reviewer 检查真实工作区，不复用 Fixer 结论。"""

    result = await _execute(
        "reviewer",
        f"reviewer:{state['iteration']}",
        state,
        {
            "bug": state["bug"],
            "investigation_results": state.get("investigation_results", []),
            "repair": state["repair"],
            "workspace": state["workspace"],
        },
    )
    return {"review": result}


async def _execute(
    agent_id: str,
    node_id: str,
    state: Mapping[str, Any],
    variables: dict[str, Any],
) -> dict[str, Any]:
    workspace = WorkspaceRef.model_validate(state["workspace"])
    services = get_container()
    read_only_agent = agent_id != "fixer"
    before = services.repository.fingerprint(workspace) if read_only_agent else None
    result = await services.agent_service.execute(
        agent_id=agent_id,
        run_id=state["run_id"],
        node_id=node_id,
        workspace=workspace,
        variables=variables,
        on_progress=progress_callback(node_id),
    )
    if before is not None and services.repository.fingerprint(workspace) != before:
        raise RuntimeError(
            f"只读 Agent {agent_id} 修改了运行工作区，已阻止该 Run 继续执行"
        )
    if result.status != AgentStatus.SUCCEEDED:
        raise RuntimeError(
            f"Agent {agent_id} 执行失败：{result.error_code} {result.error_message}"
        )
    return result.structured_output
