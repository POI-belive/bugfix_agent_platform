"""LangGraph 父图、子图、返工与人工中断测试。"""

from __future__ import annotations

import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from bugfix_platform.application.errors import RetryExhaustedError
from bugfix_platform.application.ports.agent_runtime import AgentRequest
from bugfix_platform.bootstrap import set_container
from bugfix_platform.domain.models import AgentResult, AgentStatus, WorkspaceRef
from bugfix_platform.domain.models import TestReport as DomainTestReport
from bugfix_platform.workflows.bugfix.graph import build_graph
from bugfix_platform.workflows.bugfix.nodes.agents import _agent_failure_message


def workflow_input() -> dict[str, Any]:
    """返回 Studio 也可直接使用的最小输入。"""

    return {
        "project_path": "division_bug",
        "bug_title": "除零错误被静默吞掉",
        "bug_description": "safe_divide(10, 0) 应抛出 ValueError，当前返回 0。",
        "test_command": ["python", "-m", "pytest", "-q"],
    }


def test_agent_failure_message_keeps_hermes_diagnostics() -> None:
    """Agent 失败进入 LangGraph Error 时，也要保留远端 Run 排障线索。"""

    message = _agent_failure_message(
        "triage",
        AgentResult(
            status=AgentStatus.FAILED,
            runtime="hermes",
            provider="deepseek",
            model="deepseek-v4-pro",
            remote_run_id="remote-triage-1",
            raw_output='{"error":{"type":"upstream_model_error"}}',
            error_code="hermes_failed",
            error_message="HTTP 500: Internal Server Error",
            attempts=2,
        ),
    )

    assert "Agent triage 执行失败" in message
    assert "remote_run_id=remote-triage-1" in message
    assert "provider=deepseek" in message
    assert "model=deepseek-v4-pro" in message
    assert "attempts=2" in message
    assert "upstream_model_error" in message


@pytest.mark.asyncio
async def test_sparse_bug_input_is_normalized_for_agent_inference(
    install_container,
) -> None:
    """用户只给项目和测试命令时，工作流应构造待推断 Bug 单继续分诊。"""

    install_container()
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "sparse-input"}}

    waiting = await graph.ainvoke(
        {
            "project_path": "division_bug",
            "test_command": ["python", "-m", "pytest", "-q"],
        },
        config,
    )

    assert waiting["bug"]["title"] == "待推断的应用问题"
    assert "主动推断最可能的问题" in waiting["bug"]["description"]
    assert waiting["triage"]["ready"] is True
    assert waiting["__interrupt__"][0].value["kind"] == "patch_approval"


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
    assert waiting["repair_plan"]["code_tasks"]
    assert waiting["code_repair"]["changed_files"] == ["src/calculator/core.py"]
    assert waiting["test_repair"]["changed_files"] == ["tests/test_calculator.py"]
    assert {item["reviewer_id"] for item in waiting["review_results"]} == {
        "code_reviewer",
        "test_reviewer",
    }
    assert waiting["quality_gate_report"]["passed"] is True
    assert all(
        check["passed"] for check in waiting["quality_gate_report"]["checks"]
    )
    assert source_file.read_text(encoding="utf-8") == original

    completed = await graph.ainvoke(Command(resume={"approved": True}), config)

    assert completed["final_status"] == "approved"
    assert set(completed["artifact_refs"]) == {"patch", "summary", "workspace"}
    assert Path(completed["artifact_refs"]["summary"]).is_file()


@pytest.mark.asyncio
async def test_invalid_approval_creates_recoverable_correction_interrupt(
    install_container,
) -> None:
    """人工误输入后应返回带错误说明的新中断，而不是让 Run 进入 Error。"""

    install_container()
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "approval-correction"}}
    await graph.ainvoke(workflow_input(), config)

    correction = await graph.ainvoke(Command(resume=""), config)

    assert correction["__interrupt__"][0].value["kind"] == (
        "patch_approval_correction_required"
    )
    error = correction["__interrupt__"][0].value["input_error"]
    assert error["code"] == "APPROVAL_EMPTY_INPUT"
    assert error["received_type"] == "empty string"
    assert error["examples"]

    completed = await graph.ainvoke(Command(resume={"approved": True}), config)
    assert completed["final_status"] == "approved"


@pytest.mark.asyncio
async def test_approval_accepts_json_string(install_container) -> None:
    """Studio 将输入作为 JSON 字符串发送时也应正确解析。"""

    install_container()
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "approval-json-string"}}
    await graph.ainvoke(workflow_input(), config)

    completed = await graph.ainvoke(
        Command(resume='{"approved": true}'),
        config,
    )

    assert completed["final_status"] == "approved"
    assert completed["approval"] == {"approved": True, "feedback": ""}


@pytest.mark.asyncio
async def test_approval_rejects_string_boolean_with_clear_error(
    install_container,
) -> None:
    """字符串 false 不能被 Python 当作真值误判为批准。"""

    install_container()
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "approval-strict-boolean"}}
    await graph.ainvoke(workflow_input(), config)

    correction = await graph.ainvoke(
        Command(resume={"approved": "false"}),
        config,
    )

    error = correction["__interrupt__"][0].value["input_error"]
    assert error["code"] == "APPROVAL_INVALID_BOOLEAN"
    assert "不能使用带引号的字符串" in error["message"]


@pytest.mark.asyncio
async def test_rejection_requires_feedback(install_container) -> None:
    """人工拒绝但未说明原因时应继续等待补充，而不是无信息返工。"""

    install_container()
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "approval-feedback-required"}}
    await graph.ainvoke(workflow_input(), config)

    correction = await graph.ainvoke(
        Command(resume={"approved": False}),
        config,
    )

    error = correction["__interrupt__"][0].value["input_error"]
    assert error["code"] == "APPROVAL_FEEDBACK_REQUIRED"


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


@pytest.mark.asyncio
async def test_workspace_fingerprint_does_not_block_event_loop(
    install_container,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """异步 Agent 节点必须在线程池计算工作区指纹。"""

    container = install_container()
    event_loop_thread = threading.get_ident()
    fingerprint_threads: list[int] = []
    original_fingerprint = container.repository.fingerprint

    def observed_fingerprint(*args: Any, **kwargs: Any) -> str:
        fingerprint_threads.append(threading.get_ident())
        return original_fingerprint(*args, **kwargs)

    monkeypatch.setattr(container.repository, "fingerprint", observed_fingerprint)
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "non-blocking-fingerprint"}}

    await graph.ainvoke(workflow_input(), config)

    assert fingerprint_threads
    assert all(thread_id != event_loop_thread for thread_id in fingerprint_threads)


@pytest.mark.asyncio
async def test_reviewer_receives_complete_evidence_without_workspace_tools(
    install_container,
) -> None:
    """Reviewer 在测试后只接收完整证据，不获得工作区工具权限。"""

    reviewer_requests: list[AgentRequest] = []

    def reviewer_responder(request: AgentRequest) -> dict[str, Any]:
        reviewer_requests.append(request)
        return {
            "approved": True,
            "summary": "已基于完整 Diff 和沙箱报告完成审查。",
            "findings": [],
        }

    install_container(responders={"reviewer": reviewer_responder})
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "reviewer-readonly-context"}}

    await graph.ainvoke(workflow_input(), config)

    assert len(reviewer_requests) == 1
    request = reviewer_requests[0]
    context = request.metadata["context"]
    assert context["test_report"]["passed"] is True
    assert "workspace_diff" in context
    assert "actual_changed_files" in context
    assert request.workspace.agent_path == Path(
        f"/workspace-data/{request.run_id}/project"
    )
    assert "workspace" not in context
    assert request.metadata["tools"] == []
    assert request.metadata["project_skills"] is False
    assert request.metadata["generated_skills"] is False


@pytest.mark.asyncio
async def test_undeclared_real_changes_fail_quality_gate(install_container) -> None:
    """实际变更与 Fixer 声明不一致时，即使测试和审查通过也必须返工。"""

    def fixer_with_undeclared_file(request: AgentRequest) -> dict[str, Any]:
        (request.workspace.host_path / "UNDECLARED.txt").write_text(
            "不应被漏审",
            encoding="utf-8",
        )
        return {
            "summary": "故意漏报变更文件。",
            "changed_files": [],
            "tests_suggested": [],
        }

    install_container(responders={"fixer": fixer_with_undeclared_file})
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "undeclared-change-gate"}}

    completed = await graph.ainvoke(workflow_input(), config)

    assert completed["final_status"] == "failed"
    assert completed["iteration"] == 3
    assert completed["actual_changed_files"] == [
        "UNDECLARED.txt",
        "tests/test_calculator.py",
    ]
    assert "未声明" in completed["validation_feedback"][0]


@pytest.mark.asyncio
async def test_test_reviewer_rejection_returns_to_repair_team(
    install_container,
) -> None:
    """测试 Reviewer 拒绝时必须进入完整修复团队，而不是只重跑测试。"""

    test_review_calls = 0
    repair_plan_calls = 0

    def reject_tests(_: AgentRequest) -> dict[str, Any]:
        nonlocal test_review_calls
        test_review_calls += 1
        return {
            "approved": False,
            "summary": "测试没有覆盖关键边界。",
            "findings": ["请补充负零和浮点零测试。"],
        }

    def record_repair_plan(_: AgentRequest) -> dict[str, Any]:
        nonlocal repair_plan_calls
        repair_plan_calls += 1
        return {
            "strategy": "按反馈完善代码与测试。",
            "code_tasks": [
                {
                    "id": "code",
                    "objective": "保持最小代码修复。",
                    "target_files": ["src/calculator/core.py"],
                    "constraints": [],
                }
            ],
            "test_tasks": [
                {
                    "id": "tests",
                    "objective": "覆盖零值边界。",
                    "scenarios": ["0", "0.0", "-0.0"],
                    "target_files": ["tests/test_calculator.py"],
                }
            ],
            "acceptance_criteria": ["所有零值场景均抛出 ValueError"],
            "forbidden_changes": [".env"],
        }

    install_container(
        responders={
            "test_reviewer": reject_tests,
            "repair_supervisor": record_repair_plan,
        }
    )
    graph = build_graph(checkpointer=InMemorySaver())
    completed = await graph.ainvoke(
        workflow_input(),
        {"configurable": {"thread_id": "test-review-rework"}},
    )

    assert completed["final_status"] == "failed"
    assert completed["iteration"] == 3
    assert test_review_calls == 3
    assert repair_plan_calls == 3
    assert any(
        "test_reviewer" in feedback
        for feedback in completed["validation_feedback"]
    )


@pytest.mark.asyncio
async def test_reviewer_platform_failure_does_not_consume_repair_iterations(
    install_container,
) -> None:
    """Reviewer 重试耗尽属于平台错误，不能误导 Repair Team 修改代码。"""

    reviewer_calls = 0
    repair_plan_calls = 0

    def unavailable_reviewer(_: AgentRequest) -> dict[str, Any]:
        nonlocal reviewer_calls
        reviewer_calls += 1
        raise RetryExhaustedError(
            service="agent_runtime",
            attempts=3,
            last_error=RuntimeError("DeepSeek empty stream"),
        )

    def record_repair_plan(_: AgentRequest) -> dict[str, Any]:
        nonlocal repair_plan_calls
        repair_plan_calls += 1
        return {
            "strategy": "只执行一次正常修复。",
            "code_tasks": [
                {
                    "id": "code",
                    "objective": "修复除零行为。",
                    "target_files": ["src/calculator/core.py"],
                    "constraints": [],
                }
            ],
            "test_tasks": [
                {
                    "id": "tests",
                    "objective": "补充回归测试。",
                    "scenarios": ["0"],
                    "target_files": ["tests/test_calculator.py"],
                }
            ],
            "acceptance_criteria": ["沙箱测试通过"],
            "forbidden_changes": [".env"],
        }

    install_container(
        responders={
            "reviewer": unavailable_reviewer,
            "repair_supervisor": record_repair_plan,
        }
    )
    graph = build_graph(checkpointer=InMemorySaver())

    completed = await graph.ainvoke(
        workflow_input(),
        {"configurable": {"thread_id": "reviewer-platform-failure"}},
    )

    assert completed["final_status"] == "platform_error"
    assert completed["validation_outcome"] == "platform_error"
    assert completed["iteration"] == 1
    assert reviewer_calls == 1
    assert repair_plan_calls == 1
    assert completed["platform_errors"][0]["component"] == "code_reviewer"
    assert completed["quality_gate_report"]["outcome"] == "platform_error"


@pytest.mark.asyncio
async def test_sandbox_platform_failure_does_not_trigger_code_repair(
    install_container,
) -> None:
    """Sandbox 连接重试耗尽后应停止为平台错误，而不是反复修改代码。"""

    class UnavailableTestRunner:
        async def run(
            self,
            workspace: WorkspaceRef,
            command: list[str],
            timeout_seconds: float,
        ) -> DomainTestReport:
            raise RetryExhaustedError(
                service="test_runner",
                attempts=3,
                last_error=RuntimeError("Sandbox unavailable"),
            )

    container = install_container()
    set_container(replace(container, test_runner=UnavailableTestRunner()))
    graph = build_graph(checkpointer=InMemorySaver())

    completed = await graph.ainvoke(
        workflow_input(),
        {"configurable": {"thread_id": "sandbox-platform-failure"}},
    )

    assert completed["final_status"] == "platform_error"
    assert completed["validation_outcome"] == "platform_error"
    assert completed["iteration"] == 1
    assert completed["platform_errors"][0]["component"] == "sandbox_runner"
    sandbox_check = next(
        check
        for check in completed["quality_gate_report"]["checks"]
        if check["id"] == "sandbox_tests_passed"
    )
    assert sandbox_check["failure_type"] == "platform"


@pytest.mark.asyncio
async def test_sensitive_file_change_is_blocked_by_quality_gate(
    install_container,
) -> None:
    """即使 Agent 声明了敏感文件，确定性门禁也必须阻止交付。"""

    def unsafe_test_engineer(request: AgentRequest) -> dict[str, Any]:
        test_file = request.workspace.host_path / "tests" / "test_calculator.py"
        content = test_file.read_text(encoding="utf-8")
        if "# regression" not in content:
            test_file.write_text(content + "\n# regression\n", encoding="utf-8")
        (request.workspace.host_path / ".env").write_text(
            "SECRET=unsafe",
            encoding="utf-8",
        )
        return {
            "summary": "错误地修改了敏感文件。",
            "changed_files": ["tests/test_calculator.py", ".env"],
            "tests_suggested": [["python", "-m", "pytest", "-q"]],
        }

    install_container(responders={"test_engineer": unsafe_test_engineer})
    graph = build_graph(checkpointer=InMemorySaver())
    completed = await graph.ainvoke(
        workflow_input(),
        {"configurable": {"thread_id": "sensitive-file-gate"}},
    )

    assert completed["final_status"] == "failed"
    sensitive_check = next(
        check
        for check in completed["quality_gate_report"]["checks"]
        if check["id"] == "sensitive_files_unchanged"
    )
    assert sensitive_check["passed"] is False
    assert ".env" in sensitive_check["message"]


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
        "platform_failure",
    }.issubset(node_names)
