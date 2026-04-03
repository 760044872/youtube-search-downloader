from __future__ import annotations

from typing_extensions import Annotated, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    session_id: str
    user_input: str
    messages: Annotated[list[AnyMessage], add_messages]
    tool_summaries: str
    final_response: str
    error: str
    step_count: int
    memory_path: str


def build_initial_state(session_id: str, user_input: str) -> AgentState:
    return {
        'session_id': session_id,
        'user_input': user_input,
        'messages': [],
        'tool_summaries': '',
        'final_response': '',
        'error': '',
        'step_count': 0,
        'memory_path': '',
    }
