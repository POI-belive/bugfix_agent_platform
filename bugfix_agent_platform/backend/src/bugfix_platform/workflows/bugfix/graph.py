"""BugFix 父图。

本文件只注册节点、子图、边和条件路由，不包含模型、HTTP、Shell 或文件操作。
"""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from bugfix_platform.workflows.bugfix.nodes.agents import aggregate_investigation
from bugfix_platform.workflows.bugfix.nodes.common import (
    deliver,
    fail_run,
    human_approval,
    intake,
    observe_skills,
    platform_failure,
    request_more_information,
)
from bugfix_platform.workflows.bugfix.routes import (
    route_after_approval,
    route_after_triage,
    route_after_validation,
)
from bugfix_platform.workflows.bugfix.state import BugFixState
from bugfix_platform.workflows.bugfix.subgraphs import (
    build_investigation_subgraph,
    build_repair_subgraph,
    build_triage_subgraph,
    build_validation_subgraph,
)


def build_graph(
    *,
    checkpointer: Any | None = None,
) -> CompiledStateGraph[Any, Any, Any, Any]:
    """构建父图；测试可传入内存 Checkpointer 验证 interrupt 恢复。"""

    builder = StateGraph(BugFixState)
    builder.add_node("intake", intake)
    builder.add_node("triage", build_triage_subgraph())
    builder.add_node("request_more_information", request_more_information)
    builder.add_node("investigation", build_investigation_subgraph())
    builder.add_node("aggregate_investigation", aggregate_investigation)
    builder.add_node("repair", build_repair_subgraph())
    builder.add_node("validation", build_validation_subgraph())
    builder.add_node("observe_skills", observe_skills)
    builder.add_node("human_approval", human_approval)
    builder.add_node("deliver", deliver)
    builder.add_node("fail_run", fail_run)
    builder.add_node("platform_failure", platform_failure)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "triage")
    builder.add_conditional_edges("triage", route_after_triage)
    builder.add_edge("request_more_information", "triage")
    builder.add_edge("investigation", "aggregate_investigation")
    builder.add_edge("aggregate_investigation", "repair")
    builder.add_edge("repair", "validation")
    builder.add_conditional_edges("validation", route_after_validation)
    builder.add_edge("observe_skills", "human_approval")
    builder.add_conditional_edges("human_approval", route_after_approval)
    builder.add_edge("deliver", END)
    builder.add_edge("fail_run", END)
    builder.add_edge("platform_failure", END)
    return builder.compile(checkpointer=checkpointer)


# `langgraph.json` 引用该变量，Studio 会自动读取图结构。
graph = build_graph()
