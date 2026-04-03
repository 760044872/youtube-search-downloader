from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar


T = TypeVar('T')
AsyncNextCallable = Callable[[], Awaitable[T]]


@dataclass(slots=True)
class AgentRunContext:
    session_id: str
    user_input: str
    initial_state: dict[str, Any]
    result: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    error: Exception | None = None


@dataclass(slots=True)
class ModelCallContext:
    session_id: str
    step_count: int
    messages: list[Any]
    response: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    error: Exception | None = None


@dataclass(slots=True)
class ToolCallContext:
    tool_name: str
    arguments: dict[str, Any]
    tool_source: str = ''
    session_id: str = ''
    step_count: int = 0
    tool_call_id: str = ''
    raw_tool_call: dict[str, Any] = field(default_factory=dict)
    result: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)
    error: Exception | None = None


class AgentMiddleware:
    async def before_agent(self, context: AgentRunContext) -> None:
        return None

    async def after_agent(self, context: AgentRunContext) -> None:
        return None

    async def before_model(self, context: ModelCallContext) -> None:
        return None

    async def after_model(self, context: ModelCallContext) -> None:
        return None

    async def before_tool(self, context: ToolCallContext) -> None:
        return None

    async def after_tool(self, context: ToolCallContext) -> None:
        return None

    async def wrap_model_call(
        self,
        context: ModelCallContext,
        call_next: AsyncNextCallable[T],
    ) -> T:
        return await call_next()

    async def wrap_tool_call(
        self,
        context: ToolCallContext,
        call_next: AsyncNextCallable[T],
    ) -> T:
        return await call_next()
