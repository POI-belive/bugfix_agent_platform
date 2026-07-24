"""分诊子图。"""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from bugfix_platform.workflows.bugfix.nodes.agents import triage_agent
from bugfix_platform.workflows.bugfix.state import TriageInput, TriageOutput, TriageState


def build_triage_subgraph() -> CompiledStateGraph[Any, Any, Any, Any]:
    """构建只负责分诊阶段的子图。"""

    builder = StateGraph(
        TriageState,
        input_schema=TriageInput,
        output_schema=TriageOutput,
    )
    builder.add_node("triage_agent", triage_agent)
    builder.add_edge(START, "triage_agent")
    builder.add_edge("triage_agent", END)
    return builder.compile()
