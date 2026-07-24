"""用于图路由测试的确定性 Agent Runtime。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from jsonschema import validate

from bugfix_platform.application.ports.agent_runtime import (
    AgentRequest,
    ProgressCallback,
)
from bugfix_platform.domain.models import AgentResult, AgentStatus

FakeResponder = Callable[[AgentRequest], dict[str, Any]]


class FakeAgentRuntime:
    """不访问模型的 Runtime，可按 Agent ID 注入响应。"""

    def __init__(self, responders: dict[str, FakeResponder] | None = None) -> None:
        self._responders = responders or {}

    async def execute(
        self,
        request: AgentRequest,
        on_progress: ProgressCallback | None = None,
    ) -> AgentResult:
        """生成确定性结果，并同样执行 JSON Schema 校验。"""

        agent_id = str(request.metadata["agent_id"])
        if on_progress is not None:
            await on_progress(
                {
                    "event": "fake_agent_started",
                    "agent_id": agent_id,
                    "node_id": request.node_id,
                }
            )
        responder = self._responders.get(agent_id)
        output = responder(request) if responder else self._default_output(agent_id, request)
        validate(output, request.output_schema)
        if on_progress is not None:
            await on_progress(
                {
                    "event": "fake_agent_completed",
                    "agent_id": agent_id,
                    "node_id": request.node_id,
                }
            )
        return AgentResult(
            status=AgentStatus.SUCCEEDED,
            structured_output=output,
            raw_output="Fake Runtime 结构化输出",
            runtime="fake",
            provider="fake",
            model="deterministic",
        )

    async def health(self) -> dict[str, Any]:
        """Fake Runtime 始终健康。"""

        return {"status": "ok", "runtime": "fake"}

    @staticmethod
    def _default_output(agent_id: str, request: AgentRequest) -> dict[str, Any]:
        """提供能覆盖完整 Happy Path 的默认输出。"""

        context = request.metadata.get("context", {})
        outputs: dict[str, dict[str, Any]] = {
            "triage": {
                "ready": True,
                "risk_level": "medium",
                "normalized_bug": "已规范化的 Python 应用 Bug",
                "missing_information": [],
                "reasoning": "样例输入包含标题、描述和可访问项目。",
            },
            "supervisor": {
                "strategy": "并行检查实现与测试，最后合并证据。",
                "tasks": [
                    {
                        "id": "implementation",
                        "focus": "实现逻辑",
                        "question": "哪个函数违反了 Bug 描述中的预期行为？",
                    },
                    {
                        "id": "tests",
                        "focus": "回归测试",
                        "question": "现有测试为何未覆盖该问题，应增加什么断言？",
                    },
                ],
            },
            "investigator": {
                "task_id": str(context.get("investigation_task", {}).get("id", "unknown")),
                "findings": ["Fake Runtime 已完成确定性调查。"],
                "evidence": ["样例证据：src 与 tests 目录需要联合检查。"],
                "root_cause_hypothesis": "边界条件处理与预期不一致。",
            },
            "fixer": {
                "summary": "Fake Runtime 不修改文件，仅用于验证工作流控制逻辑。",
                "changed_files": [],
                "tests_suggested": [["python", "-m", "pytest", "-q"]],
            },
            "reviewer": {
                "approved": True,
                "summary": "Fake Runtime 审查通过。",
                "findings": [],
            },
        }
        try:
            return outputs[agent_id]
        except KeyError as exc:
            raise ValueError(f"没有为 Agent {agent_id!r} 配置 Fake 输出") from exc

