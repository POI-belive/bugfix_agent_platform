"""代码修复子图。"""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from bugfix_platform.workflows.bugfix.nodes.agents import fixer_agent
from bugfix_platform.workflows.bugfix.state import RepairInput, RepairOutput, RepairState


def build_repair_subgraph() -> CompiledStateGraph[Any, Any, Any, Any]:
    """构建可被质量门禁反复调用的修复阶段。"""

    builder = StateGraph(
        RepairState,
        input_schema=RepairInput,
        output_schema=RepairOutput,
    )
    builder.add_node("fixer_agent", fixer_agent)
    builder.add_edge(START, "fixer_agent")
    builder.add_edge("fixer_agent", END)
    return builder.compile()
