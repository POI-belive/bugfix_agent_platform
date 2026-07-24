"""测试和 Reviewer 并行执行的验证子图。"""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from bugfix_platform.workflows.bugfix.nodes.agents import reviewer_agent
from bugfix_platform.workflows.bugfix.nodes.validation import quality_gate, run_tests
from bugfix_platform.workflows.bugfix.state import (
    ValidationInput,
    ValidationOutput,
    ValidationState,
)


def build_validation_subgraph() -> CompiledStateGraph[Any, Any, Any, Any]:
    """构建并行验证与显式汇合门禁。"""

    builder = StateGraph(
        ValidationState,
        input_schema=ValidationInput,
        output_schema=ValidationOutput,
    )
    builder.add_node("run_tests", run_tests)
    builder.add_node("reviewer_agent", reviewer_agent)
    builder.add_node("quality_gate", quality_gate)
    builder.add_edge(START, "run_tests")
    builder.add_edge(START, "reviewer_agent")
    builder.add_edge(["run_tests", "reviewer_agent"], "quality_gate")
    builder.add_edge("quality_gate", END)
    return builder.compile()
