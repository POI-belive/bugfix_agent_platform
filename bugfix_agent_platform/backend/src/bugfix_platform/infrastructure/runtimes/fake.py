"""用于图路由测试的确定性 Agent Runtime。"""

from __future__ import annotations

import textwrap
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
        scenario = _detect_sample_scenario(request)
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
                "code_tasks": [_sample_code_task(scenario)],
                "test_tasks": [_sample_test_task(scenario)],
                "acceptance_criteria": _sample_acceptance_criteria(scenario),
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

        scenario = _detect_sample_scenario(request)
        relative = _sample_code_file(scenario)
        target = request.workspace.host_path / relative
        if target.is_file():
            content = target.read_text(encoding="utf-8")
            content = _fixed_code_content(scenario, content)
            target.write_text(content, encoding="utf-8")
        return {
            "summary": _sample_code_summary(scenario),
            "changed_files": [relative],
            "tests_suggested": [["python", "-m", "pytest", "-q"]],
        }

    @staticmethod
    def _apply_default_test_fix(request: AgentRequest) -> dict[str, Any]:
        """在测试工作区中幂等模拟测试工程师补充回归测试。"""

        scenario = _detect_sample_scenario(request)
        relative = _sample_test_file(scenario)
        target = request.workspace.host_path / relative
        if target.is_file():
            content = target.read_text(encoding="utf-8")
            content = _fixed_test_content(scenario, content)
            target.write_text(content, encoding="utf-8")
        return {
            "summary": _sample_test_summary(scenario),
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


def _detect_sample_scenario(request: AgentRequest) -> str:
    """根据样例项目文件识别 Fake Runtime 应执行的确定性修复。"""

    root = request.workspace.host_path
    if (root / "src" / "calculator" / "core.py").is_file():
        return "division_bug"
    if (root / "src" / "texttools" / "slug.py").is_file():
        return "slug_normalizer"
    if (root / "src" / "shopcart" / "cart.py").is_file():
        return "price_cart"
    if (root / "src" / "statslite" / "summary.py").is_file():
        return "ambiguous_stats_bug"
    return "division_bug"


def _sample_code_file(scenario: str) -> str:
    return {
        "division_bug": "src/calculator/core.py",
        "slug_normalizer": "src/texttools/slug.py",
        "price_cart": "src/shopcart/cart.py",
        "ambiguous_stats_bug": "src/statslite/summary.py",
    }[scenario]


def _sample_test_file(scenario: str) -> str:
    return {
        "division_bug": "tests/test_calculator.py",
        "slug_normalizer": "tests/test_slug.py",
        "price_cart": "tests/test_cart.py",
        "ambiguous_stats_bug": "tests/test_summary.py",
    }[scenario]


def _sample_code_task(scenario: str) -> dict[str, Any]:
    objectives = {
        "division_bug": "除数为零时抛出 ValueError。",
        "slug_normalizer": "合并连续分隔符并去掉首尾连字符。",
        "price_cart": "购物车总价按 price * quantity 累加。",
        "ambiguous_stats_bug": "空数据集平均值抛出 ValueError。",
    }
    return {
        "id": f"fix-{scenario}",
        "objective": objectives[scenario],
        "target_files": [_sample_code_file(scenario)],
        "constraints": ["不得修改测试文件", "保持最小修改"],
    }


def _sample_test_task(scenario: str) -> dict[str, Any]:
    scenarios = {
        "division_bug": ["整数零", "浮点零", "负零"],
        "slug_normalizer": ["连续空白", "标点符号", "非 ASCII 字符"],
        "price_cart": ["数量大于 1", "缺省 quantity"],
        "ambiguous_stats_bug": ["空列表"],
    }
    return {
        "id": f"test-{scenario}",
        "objective": "补充能复现并验证本 Bug 的回归测试。",
        "scenarios": scenarios[scenario],
        "target_files": [_sample_test_file(scenario)],
    }


def _sample_acceptance_criteria(scenario: str) -> list[str]:
    return {
        "division_bug": ["除数为零时抛出 ValueError", "现有测试和新增测试全部通过"],
        "slug_normalizer": ["Slug 不包含连续或首尾连字符", "现有测试和新增测试全部通过"],
        "price_cart": ["总价正确乘以 quantity", "现有测试和新增测试全部通过"],
        "ambiguous_stats_bug": ["空数据集抛出 ValueError", "现有测试和新增测试全部通过"],
    }[scenario]


def _fixed_code_content(scenario: str, content: str) -> str:
    if scenario == "division_bug":
        return content.replace(
            "        # 故意保留的 Bug：返回 0 会掩盖调用方输入错误。\n"
            "        return 0\n",
            '        raise ValueError("除数不能为零")\n',
        )
    if scenario == "slug_normalizer":
        return textwrap.dedent(
            '''\
            """包含待修复 Bug 的 Slug 生成器。"""

            import re


            def slugify(value: str) -> str:
                """把标题转换为 URL slug。"""

                normalized = re.sub(r"[^a-z0-9]+", "-", value.lower())
                return normalized.strip("-")
            '''
        )
    if scenario == "price_cart":
        return content.replace(
            "    # 故意保留的 Bug：忽略 quantity，导致多件商品只按一件计价。\n"
            "    return sum(float(item[\"price\"]) for item in items)\n",
            "    return sum(\n"
            "        float(item[\"price\"]) * int(item.get(\"quantity\", 1))\n"
            "        for item in items\n"
            "    )\n",
        )
    if scenario == "ambiguous_stats_bug":
        return content.replace(
            "        # 故意保留的 Bug：静默返回 0 会混淆“无数据”和“真实平均值为 0”。\n"
            "        return 0.0\n",
            '        raise ValueError("空数据集无法计算平均值")\n',
        )
    return content


def _fixed_test_content(scenario: str, content: str) -> str:
    if scenario == "division_bug":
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
        return content
    if scenario == "slug_normalizer":
        if "test_slugify_collapses_separators" not in content:
            content += (
                "\n\ndef test_slugify_collapses_separators() -> None:\n"
                "    assert slugify(\" Hello,  AI   World!! \") == \"hello-ai-world\"\n"
                "    assert slugify(\"BugFix Agent 平台\") == \"bugfix-agent\"\n"
            )
        return content
    if scenario == "price_cart":
        if "test_cart_total_multiplies_quantity" not in content:
            content += (
                "\n\ndef test_cart_total_multiplies_quantity() -> None:\n"
                "    assert cart_total([\n"
                "        {\"name\": \"book\", \"price\": 12.5, \"quantity\": 3},\n"
                "        {\"name\": \"pen\", \"price\": 2.0},\n"
                "    ]) == 39.5\n"
            )
        return content
    if scenario == "ambiguous_stats_bug":
        if "import pytest" not in content:
            content = content.replace(
                "from statslite import average\n",
                "import pytest\n\nfrom statslite import average\n",
            )
        if "test_average_empty_values_raises" not in content:
            content += (
                "\n\ndef test_average_empty_values_raises() -> None:\n"
                "    with pytest.raises(ValueError):\n"
                "        average([])\n"
            )
        return content
    return content


def _sample_code_summary(scenario: str) -> str:
    return {
        "division_bug": "已将除零静默返回改为抛出 ValueError。",
        "slug_normalizer": "已合并连续分隔符并去掉首尾连字符。",
        "price_cart": "已按 price * quantity 计算购物车总价。",
        "ambiguous_stats_bug": "已将空数据集平均值改为抛出 ValueError。",
    }[scenario]


def _sample_test_summary(scenario: str) -> str:
    return {
        "division_bug": "已补充整数零、浮点零和负零的参数化回归测试。",
        "slug_normalizer": "已补充连续分隔符、标点和非 ASCII 字符回归测试。",
        "price_cart": "已补充数量大于 1 和缺省 quantity 的回归测试。",
        "ambiguous_stats_bug": "已补充空数据集抛出 ValueError 的回归测试。",
    }[scenario]
