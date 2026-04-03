from __future__ import annotations

from langgraph.graph import END, StateGraph

from .client import MCPToolbox
from .config import WorkflowSettings
from .nodes import WorkflowNodes
from .state import WorkflowState, build_initial_state


def build_workflow(toolbox: MCPToolbox | None = None):
    toolbox = toolbox or MCPToolbox()
    nodes = WorkflowNodes(toolbox)

    graph = StateGraph(WorkflowState)
    graph.add_node("search", nodes.search)
    graph.add_node("select", nodes.select)
    graph.add_node("download", nodes.submit_download)
    graph.add_node("poll", nodes.poll_download)
    graph.add_node("finalize", nodes.finalize)

    graph.set_entry_point("search")
    graph.add_edge("search", "select")
    graph.add_conditional_edges(
        "select",
        _route_after_select,
        {
            "download": "download",
            "finalize": "finalize",
        },
    )
    graph.add_edge("download", "poll")
    graph.add_conditional_edges(
        "poll",
        _route_after_poll,
        {
            "download": "download",
            "finalize": "finalize",
        },
    )
    graph.add_edge("finalize", END)

    return graph.compile()


async def run_workflow(settings: WorkflowSettings):
    app = build_workflow()
    initial_state = build_initial_state(settings)
    return await app.ainvoke(initial_state)


def _route_after_select(state: WorkflowState) -> str:
    if state.get("pending_results"):
        return "download"
    return "finalize"


def _route_after_poll(state: WorkflowState) -> str:
    if state.get("pending_results"):
        return "download"
    return "finalize"
