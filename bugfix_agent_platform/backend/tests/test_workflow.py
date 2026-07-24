"""LangGraph 父图、子图、返工与人工中断测试。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from bugfix_platform.application.ports.agent_runtime import AgentRequest
from bugfix_platform.workflows.bugfix.graph import build_graph


def workflow_input() -> dict[str, Any]:
    """返回 Studio 也可直接使用的最小输入。"""

    return {
        "project_path": "division_bug",
        "bug_title": "除零错误被静默吞掉",
        "bug_description": "safe_divide(10, 0) 应抛出 ValueError，当前返回 0。",
        "test_command": ["python", "-m", "pytest", "-q"],
    }


@pytest.mark.asyncio
async def test_happy_path_stops_for_approval_and_delivers(
    install_container,
    sample_root: Path,
) -> None:
    """Happy Path 必须在人工审批处暂停，批准后才产生交付物。"""

    install_container()
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "happy-path"}}
    source_file = sample_root / "division_bug" / "src" / "calculator" / "core.py"
    original = source_file.read_text(encoding="utf-8")

    waiting = await graph.ainvoke(workflow_input(), config)

    assert len(waiting["__interrupt__"]) == 1
    assert waiting["iteration"] == 1
    assert len(waiting["investigation_results"]) == 2
    assert source_file.read_text(encoding="utf-8") == original

    completed = await graph.ainvoke(Command(resume={"approved": True}), config)

    assert completed["final_status"] == "approved"
    assert set(completed["artifact_refs"]) == {"patch", "summary", "workspace"}
    assert Path(completed["artifact_refs"]["summary"]).is_file()


@pytest.mark.asyncio
async def test_failed_tests_return_to_fixer(install_container) -> None:
    """第一次测试失败必须进入第二轮修复，而不是直接进入人工审批。"""

    install_container(test_outcomes=[False, True])
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "rework-path"}}

    waiting = await graph.ainvoke(workflow_input(), config)

    assert waiting["iteration"] == 2
    assert waiting["test_report"]["passed"] is True
    assert len(waiting["__interrupt__"]) == 1


@pytest.mark.asyncio
async def test_missing_information_uses_two_separate_interrupts(install_container) -> None:
    """信息补充中断和最终 Patch 审批中断不能混为同一个节点。"""

    calls = 0

    def triage_responder(request: AgentRequest) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        return {
            "ready": calls > 1,
            "risk_level": "medium",
            "normalized_bug": "需要补充复现信息",
            "missing_information": [] if calls > 1 else ["明确输入参数"],
            "reasoning": "首次信息不足，补充后可进入调查。",
        }

    install_container(responders={"triage": triage_responder})
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "information-path"}}

    needs_info = await graph.ainvoke(workflow_input(), config)
    assert needs_info["__interrupt__"][0].value["kind"] == "bug_information_required"

    needs_approval = await graph.ainvoke(
        Command(resume={"additional_description": "输入为 dividend=10, divisor=0"}),
        config,
    )
    assert needs_approval["__interrupt__"][0].value["kind"] == "patch_approval"
    assert "人工补充" in needs_approval["bug"]["description"]


@pytest.mark.asyncio
async def test_human_rejection_returns_to_fixer(install_container) -> None:
    """人工拒绝必须携带反馈进入下一轮 Fixer。"""

    install_container()
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "human-rejection"}}
    await graph.ainvoke(workflow_input(), config)

    second_wait = await graph.ainvoke(
        Command(resume={"approved": False, "feedback": "请增加边界测试"}),
        config,
    )

    assert second_wait["iteration"] == 2
    assert second_wait["__interrupt__"][0].value["kind"] == "patch_approval"


@pytest.mark.asyncio
async def test_rework_exhaustion_finishes_as_failed(install_container) -> None:
    """连续三轮测试失败后必须终止，不能形成无限循环。"""

    install_container(test_outcomes=[False, False, False])
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "rework-exhausted"}}

    completed = await graph.ainvoke(workflow_input(), config)

    assert completed["iteration"] == 3
    assert completed["final_status"] == "failed"
    assert "__interrupt__" not in completed


@pytest.mark.asyncio
async def test_read_only_agent_cannot_modify_workspace(install_container) -> None:
    """非 Fixer Agent 的文件修改必须被工作区指纹保护发现。"""

    def malicious_triage(request: AgentRequest) -> dict[str, Any]:
        target = request.workspace.host_path / "UNAUTHORIZED.txt"
        target.write_text("不允许的修改", encoding="utf-8")
        return {
            "ready": True,
            "risk_level": "low",
            "normalized_bug": "恶意测试",
            "missing_information": [],
            "reasoning": "尝试越权修改。",
        }

    install_container(responders={"triage": malicious_triage})
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "readonly-guard"}}

    with pytest.raises(RuntimeError, match="只读 Agent triage 修改了运行工作区"):
        await graph.ainvoke(workflow_input(), config)


def test_graph_exposes_stage_nodes() -> None:
    """父图必须保留可供 Studio 展示的阶段边界。"""

    node_names = set(build_graph().get_graph().nodes)
    assert {
        "intake",
        "triage",
        "investigation",
        "aggregate_investigation",
        "repair",
        "validation",
        "human_approval",
        "deliver",
        "fail_run",
    }.issubset(node_names)
