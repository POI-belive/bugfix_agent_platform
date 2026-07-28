"""沙箱测试、独立 Reviewer 与质量门禁组成的验证子图。"""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from bugfix_platform.workflows.bugfix.nodes.agents import (
    aggregate_reviews,
    reviewer_agent,
    test_reviewer_agent,
)
from bugfix_platform.workflows.bugfix.nodes.validation import quality_gate, run_tests
from bugfix_platform.workflows.bugfix.state import (
    ValidationInput,
    ValidationOutput,
    ValidationState,
)


def build_validation_subgraph() -> CompiledStateGraph[Any, Any, Any, Any]:
    """构建顺序验证与显式质量门禁。

    Reviewer 在沙箱测试之后执行，因此可以直接审核真实测试报告，不需要在
    Agent 容器里重复执行包管理器或测试命令，避免污染工作区。
    """

    builder = StateGraph(
        ValidationState,
        input_schema=ValidationInput,
        output_schema=ValidationOutput,
    )
    builder.add_node("run_tests", run_tests)
    builder.add_node("reviewer_agent", reviewer_agent)
    builder.add_node("test_reviewer_agent", test_reviewer_agent)
    builder.add_node("aggregate_reviews", aggregate_reviews)
    builder.add_node("quality_gate", quality_gate)
    builder.add_edge(START, "run_tests")
    builder.add_edge("run_tests", "reviewer_agent")
    builder.add_edge("run_tests", "test_reviewer_agent")
    builder.add_edge("reviewer_agent", "aggregate_reviews")
    builder.add_edge("test_reviewer_agent", "aggregate_reviews")
    builder.add_edge("aggregate_reviews", "quality_gate")
    builder.add_edge("quality_gate", END)
    return builder.compile()
