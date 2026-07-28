"""代码修复子图。"""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from bugfix_platform.workflows.bugfix.nodes.agents import (
    aggregate_repair,
    begin_repair_iteration,
    fixer_agent,
    repair_supervisor_agent,
    test_engineer_agent,
)
from bugfix_platform.workflows.bugfix.state import RepairInput, RepairOutput, RepairState


def build_repair_subgraph() -> CompiledStateGraph[Any, Any, Any, Any]:
    """构建修复主管、代码工程师和测试工程师顺序协作的修复团队。"""

    builder = StateGraph(
        RepairState,
        input_schema=RepairInput,
        output_schema=RepairOutput,
    )
    builder.add_node("begin_iteration", begin_repair_iteration)
    builder.add_node("repair_supervisor_agent", repair_supervisor_agent)
    builder.add_node("fixer_agent", fixer_agent)
    builder.add_node("test_engineer_agent", test_engineer_agent)
    builder.add_node("aggregate_repair", aggregate_repair)
    builder.add_edge(START, "begin_iteration")
    builder.add_edge("begin_iteration", "repair_supervisor_agent")
    builder.add_edge("repair_supervisor_agent", "fixer_agent")
    builder.add_edge("fixer_agent", "test_engineer_agent")
    builder.add_edge("test_engineer_agent", "aggregate_repair")
    builder.add_edge("aggregate_repair", END)
    return builder.compile()
