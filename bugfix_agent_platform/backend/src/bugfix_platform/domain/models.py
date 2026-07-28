"""不依赖 LangGraph 或基础设施的领域模型。"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class AgentStatus(StrEnum):
    """统一描述 Agent 执行结果。"""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BugTicket(BaseModel):
    """进入工作流后的规范化 Bug 单。"""

    title: str = Field(min_length=1, max_length=300)
    description: str = Field(min_length=1)
    reproduction_steps: list[str] = Field(default_factory=list)
    expected_behavior: str | None = None
    actual_behavior: str | None = None


class WorkspaceRef(BaseModel):
    """同一工作区在平台宿主机和 Hermes 容器中的地址。"""

    run_id: str
    source_path: Path
    host_path: Path
    agent_path: Path


class AgentResult(BaseModel):
    """不同 Agent Runtime 必须返回的统一结果。"""

    status: AgentStatus
    structured_output: dict[str, Any] = Field(default_factory=dict)
    raw_output: str = ""
    runtime: str
    provider: str | None = None
    model: str | None = None
    remote_run_id: str | None = None
    usage: dict[str, int | float] = Field(default_factory=dict)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    attempts: int = Field(default=1, ge=1)


class TestReport(BaseModel):
    """一次隔离测试执行的报告。"""

    passed: bool
    command: list[str]
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0
    timed_out: bool = False


class ReviewDecision(BaseModel):
    """代码审核 Agent 的结构化结论。"""

    approved: bool
    summary: str
    findings: list[str] = Field(default_factory=list)


class ApprovalDecision(BaseModel):
    """人工审批输入经过边界层校验后的统一模型。"""

    approved: bool = Field(strict=True)
    feedback: str = Field(default="", max_length=4000)
