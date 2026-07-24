"""主管动态派发 Investigator 的调查子图。"""

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from bugfix_platform.workflows.bugfix.nodes.agents import (
    investigator_agent,
    supervisor_agent,
)
from bugfix_platform.workflows.bugfix.routes import dispatch_investigations
from bugfix_platform.workflows.bugfix.state import (
    InvestigationInput,
    InvestigationOutput,
    InvestigationState,
)


def build_investigation_subgraph() -> CompiledStateGraph[Any, Any, Any, Any]:
    """构建主管计划和动态扇出；父图负责阶段级汇合。"""

    builder = StateGraph(
        InvestigationState,
        input_schema=InvestigationInput,
        output_schema=InvestigationOutput,
    )
    builder.add_node("supervisor_agent", supervisor_agent)
    builder.add_node("investigator_agent", investigator_agent)
    builder.add_edge(START, "supervisor_agent")
    builder.add_conditional_edges("supervisor_agent", dispatch_investigations)
    builder.add_edge("investigator_agent", END)
    return builder.compile()
