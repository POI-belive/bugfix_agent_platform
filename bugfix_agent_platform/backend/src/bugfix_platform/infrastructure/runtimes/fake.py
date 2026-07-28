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
        if agent_id == "fixer":
            return FakeAgentRuntime._apply_default_code_fix(request)
        if agent_id == "test_engineer":
            return FakeAgentRuntime._apply_default_test_fix(request)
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
            "repair_supervisor": {
                "strategy": "生产代码与回归测试由两个写入 Agent 顺序完成。",
                "code_tasks": [
                    {
                        "id": "fix-zero-division",
                        "objective": "除数为零时抛出 ValueError。",
                        "target_files": ["src/calculator/core.py"],
                        "constraints": ["不得修改测试文件"],
                    }
                ],
                "test_tasks": [
                    {
                        "id": "test-zero-division",
                        "objective": "增加除零回归测试。",
                        "scenarios": ["整数零", "浮点零", "负零"],
                        "target_files": ["tests/test_calculator.py"],
                    }
                ],
                "acceptance_criteria": [
                    "除数为零时抛出 ValueError",
                    "现有测试和新增测试全部通过",
                ],
                "forbidden_changes": [".env", "依赖锁文件"],
            },
            "reviewer": {
                "approved": True,
                "summary": "Fake Runtime 代码审查通过。",
                "findings": [],
            },
            "test_reviewer": {
                "approved": True,
                "summary": "Fake Runtime 测试审查通过。",
                "findings": [],
            },
        }
        try:
            return outputs[agent_id]
        except KeyError as exc:
            raise ValueError(f"没有为 Agent {agent_id!r} 配置 Fake 输出") from exc

    @staticmethod
    def _apply_default_code_fix(request: AgentRequest) -> dict[str, Any]:
        """在测试工作区中幂等模拟代码工程师的真实修改。"""

        relative = "src/calculator/core.py"
        target = request.workspace.host_path / relative
        if target.is_file():
            content = target.read_text(encoding="utf-8")
            content = content.replace(
                "        # 故意保留的 Bug：返回 0 会掩盖调用方输入错误。\n"
                "        return 0\n",
                '        raise ValueError("除数不能为零")\n',
            )
            target.write_text(content, encoding="utf-8")
        return {
            "summary": "已将除零静默返回改为抛出 ValueError。",
            "changed_files": [relative],
            "tests_suggested": [["python", "-m", "pytest", "-q"]],
        }

    @staticmethod
    def _apply_default_test_fix(request: AgentRequest) -> dict[str, Any]:
        """在测试工作区中幂等模拟测试工程师补充回归测试。"""

        relative = "tests/test_calculator.py"
        target = request.workspace.host_path / relative
        if target.is_file():
            content = target.read_text(encoding="utf-8")
            if "import pytest" not in content:
                content = content.replace(
                    "from calculator import safe_divide\n",
                    "import pytest\n\nfrom calculator import safe_divide\n",
                )
            if "test_safe_divide_by_zero" not in content:
                content += (
                    "\n\n@pytest.mark.parametrize(\"divisor\", [0, 0.0, -0.0])\n"
                    "def test_safe_divide_by_zero(divisor: float) -> None:\n"
                    "    with pytest.raises(ValueError):\n"
                    "        safe_divide(10, divisor)\n"
                )
            target.write_text(content, encoding="utf-8")
        return {
            "summary": "已补充整数零、浮点零和负零的参数化回归测试。",
            "changed_files": [relative],
            "tests_suggested": [
                [
                    "python",
                    "-m",
                    "pytest",
                    "-q",
                    "tests/test_calculator.py",
                ]
            ],
        }
