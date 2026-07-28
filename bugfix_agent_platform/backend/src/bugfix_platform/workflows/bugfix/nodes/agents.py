"""调用专业 Agent 的节点。"""

from __future__ import annotations

import asyncio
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

_WRITABLE_AGENT_IDS = frozenset({"fixer", "test_engineer"})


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
    """让代码 Fixer 按修复计划修改生产代码。"""

    result = await _execute(
        "fixer",
        f"fixer:{state['iteration']}",
        state,
        {
            "bug": state["bug"],
            "investigation_results": state.get("investigation_results", []),
            "repair_plan": state["repair_plan"],
            "validation_feedback": state.get("validation_feedback", []),
            "iteration": state["iteration"],
            "workspace": state["workspace"],
        },
    )
    return {"code_repair": result}


def begin_repair_iteration(state: RepairState) -> dict[str, Any]:
    """在修复团队启动前只增加一次迭代计数。"""

    return {"iteration": state.get("iteration", 0) + 1}


async def repair_supervisor_agent(state: RepairState) -> dict[str, Any]:
    """由修复主管把根因拆分为代码任务、测试任务和验收标准。"""

    result = await _execute(
        "repair_supervisor",
        f"repair_supervisor:{state['iteration']}",
        state,
        {
            "bug": state["bug"],
            "investigation_results": state.get("investigation_results", []),
            "validation_feedback": state.get("validation_feedback", []),
            "iteration": state["iteration"],
            "workspace": state["workspace"],
        },
    )
    return {"repair_plan": result}


async def test_engineer_agent(state: RepairState) -> dict[str, Any]:
    """测试工程师基于修复计划和实际代码修改独立补充回归测试。"""

    result = await _execute(
        "test_engineer",
        f"test_engineer:{state['iteration']}",
        state,
        {
            "bug": state["bug"],
            "investigation_results": state.get("investigation_results", []),
            "repair_plan": state["repair_plan"],
            "code_repair": state["code_repair"],
            "validation_feedback": state.get("validation_feedback", []),
            "iteration": state["iteration"],
            "workspace": state["workspace"],
        },
    )
    return {"test_repair": result}


def aggregate_repair(state: RepairState) -> dict[str, Any]:
    """合并两个写入 Agent 的声明，供后续确定性门禁核验。"""

    code_repair = state["code_repair"]
    test_repair = state["test_repair"]
    changed_files = sorted(
        {
            *(str(path) for path in code_repair.get("changed_files", [])),
            *(str(path) for path in test_repair.get("changed_files", [])),
        }
    )
    tests_suggested: list[list[str]] = []
    seen_commands: set[tuple[str, ...]] = set()
    for report in (code_repair, test_repair):
        for command in report.get("tests_suggested", []):
            normalized = tuple(str(part) for part in command)
            if normalized and normalized not in seen_commands:
                tests_suggested.append(list(normalized))
                seen_commands.add(normalized)
    return {
        "repair": {
            "summary": (
                f"代码工程师：{code_repair.get('summary', '')}\n"
                f"测试工程师：{test_repair.get('summary', '')}"
            ),
            "changed_files": changed_files,
            "tests_suggested": tests_suggested,
            "plan": state["repair_plan"],
            "code_repair": code_repair,
            "test_repair": test_repair,
        }
    }


async def reviewer_agent(state: ValidationState) -> dict[str, Any]:
    """独立 Reviewer 检查真实工作区，不复用 Fixer 结论。"""

    services = get_container()
    workspace = WorkspaceRef.model_validate(state["workspace"])
    # Reviewer 必须看到平台按源目录计算的完整 Diff，不能只相信 Fixer
    # 自报的 changed_files，否则构建产物或依赖文件等越界变更可能被漏审。
    workspace_diff = await asyncio.to_thread(
        services.repository.build_diff,
        workspace,
    )
    actual_changed_files = await asyncio.to_thread(
        services.repository.changed_files,
        workspace,
    )
    try:
        result = await _execute(
            "reviewer",
            f"reviewer:{state['iteration']}",
            state,
            {
                "bug": state["bug"],
                "investigation_results": state.get("investigation_results", []),
                "repair": state["repair"],
                "workspace_diff": workspace_diff,
                "actual_changed_files": actual_changed_files,
                "test_report": state["test_report"],
            },
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        return {
            "platform_errors": [_agent_platform_error("code_reviewer", exc)],
            "actual_changed_files": actual_changed_files,
        }
    return {
        "review_results": [{"reviewer_id": "code_reviewer", **result}],
        "actual_changed_files": actual_changed_files,
    }


async def test_reviewer_agent(state: ValidationState) -> dict[str, Any]:
    """测试 Reviewer 独立检查回归测试质量和测试报告可信度。"""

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
    try:
        result = await _execute(
            "test_reviewer",
            f"test_reviewer:{state['iteration']}",
            state,
            {
                "bug": state["bug"],
                "investigation_results": state.get("investigation_results", []),
                "repair": state["repair"],
                "workspace_diff": workspace_diff,
                "actual_changed_files": actual_changed_files,
                "test_report": state["test_report"],
            },
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        return {
            "platform_errors": [_agent_platform_error("test_reviewer", exc)],
            "actual_changed_files": actual_changed_files,
        }
    return {
        "review_results": [{"reviewer_id": "test_reviewer", **result}],
        "actual_changed_files": actual_changed_files,
    }


def aggregate_reviews(state: ValidationState) -> dict[str, Any]:
    """把并行 Reviewer 结论聚合成兼容父图的统一审查结果。"""

    reviews = state.get("review_results", [])
    approved = bool(reviews) and all(
        bool(review.get("approved")) for review in reviews
    )
    findings = [
        f"[{review['reviewer_id']}] {finding}"
        for review in reviews
        for finding in review.get("findings", [])
    ]
    summary = "；".join(
        f"{review['reviewer_id']}：{review.get('summary', '')}"
        for review in reviews
    )
    return {
        "review": {
            "approved": approved,
            "summary": summary,
            "findings": findings,
        }
    }


def _agent_platform_error(component: str, exc: Exception) -> dict[str, Any]:
    """将 Reviewer 调用异常转换为质量门禁可分类的平台错误。"""

    attempts = getattr(exc, "attempts", None)
    return {
        "component": component,
        "service": str(getattr(exc, "service", "agent_runtime")),
        "code": str(getattr(exc, "code", type(exc).__name__)),
        "message": (str(exc).strip() or type(exc).__name__)[-2000:],
        "attempts": attempts if isinstance(attempts, int) else 1,
    }


async def _execute(
    agent_id: str,
    node_id: str,
    state: Mapping[str, Any],
    variables: dict[str, Any],
) -> dict[str, Any]:
    workspace = WorkspaceRef.model_validate(state["workspace"])
    services = get_container()
    read_only_agent = agent_id not in _WRITABLE_AGENT_IDS
    # fingerprint 会递归扫描并读取工作区文件，不能直接阻塞 ASGI 事件循环。
    before = (
        await asyncio.to_thread(services.repository.fingerprint, workspace)
        if read_only_agent
        else None
    )
    result = await services.agent_service.execute(
        agent_id=agent_id,
        run_id=state["run_id"],
        node_id=node_id,
        workspace=workspace,
        variables=variables,
        on_progress=progress_callback(node_id),
    )
    after = (
        await asyncio.to_thread(services.repository.fingerprint, workspace)
        if before is not None
        else None
    )
    if before is not None and after != before:
        raise RuntimeError(
            f"只读 Agent {agent_id} 修改了运行工作区，已阻止该 Run 继续执行"
        )
    if result.status != AgentStatus.SUCCEEDED:
        raise RuntimeError(
            f"Agent {agent_id} 执行失败：{result.error_code} {result.error_message}"
        )
    return result.structured_output
