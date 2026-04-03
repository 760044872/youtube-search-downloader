from __future__ import annotations

import logging
from typing import Any

from langgraph.graph import END, StateGraph

from agent_app.agent.nodes import AgentNodes
from agent_app.agent.state import AgentState
from agent_app.config.settings import Settings
from agent_app.llm.llm_client import BailianLLMClient
from agent_app.middleware import MiddlewareManager
from agent_app.memory.memory_manager import MemoryManager
from agent_app.tools.registry import ToolRegistry



def build_agent_graph(
    *,
    settings: Settings,
    tool_registry: ToolRegistry,
    memory_manager: MemoryManager,
    llm_client: BailianLLMClient,
    middleware_manager: MiddlewareManager | None = None,
    logger: logging.Logger | None = None,
) -> Any:
    nodes = AgentNodes(
        settings=settings,
        tool_registry=tool_registry,
        memory_manager=memory_manager,
        llm_client=llm_client,
        middleware_manager=middleware_manager,
        logger=logger,
    )

    graph = StateGraph(AgentState)
    graph.add_node('prepare_context', nodes.prepare_context)
    graph.add_node('call_model', nodes.call_model)
    graph.add_node('execute_tools', nodes.execute_tools)
    graph.add_node('finalize', nodes.finalize)

    graph.set_entry_point('prepare_context')
    graph.add_edge('prepare_context', 'call_model')
    graph.add_conditional_edges(
        'call_model',
        nodes.should_continue,
        {
            'execute_tools': 'execute_tools',
            'finalize': 'finalize',
        },
    )
    graph.add_edge('execute_tools', 'call_model')
    graph.add_edge('finalize', END)
    return graph.compile()
