from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from agent_app.middleware.base import (
    AgentMiddleware,
    AgentRunContext,
    AsyncNextCallable,
    ModelCallContext,
    T,
    ToolCallContext,
)


class MiddlewareManager:
    def __init__(self, middlewares: Iterable[AgentMiddleware] | None = None) -> None:
        self._middlewares: list[AgentMiddleware] = list(middlewares or [])

    def register(self, middleware: AgentMiddleware) -> AgentMiddleware:
        self._middlewares.append(middleware)
        return middleware

    def extend(self, middlewares: Iterable[AgentMiddleware]) -> None:
        for middleware in middlewares:
            self.register(middleware)

    def list_middlewares(self) -> tuple[AgentMiddleware, ...]:
        return tuple(self._middlewares)

    async def run_before_agent(self, context: AgentRunContext) -> None:
        await self._dispatch('before_agent', context)

    async def run_after_agent(self, context: AgentRunContext) -> None:
        await self._dispatch('after_agent', context)

    async def run_before_model(self, context: ModelCallContext) -> None:
        await self._dispatch('before_model', context)

    async def run_after_model(self, context: ModelCallContext) -> None:
        await self._dispatch('after_model', context)

    async def run_before_tool(self, context: ToolCallContext) -> None:
        await self._dispatch('before_tool', context)

    async def run_after_tool(self, context: ToolCallContext) -> None:
        await self._dispatch('after_tool', context)

    async def wrap_model_call(
        self,
        context: ModelCallContext,
        call_next: AsyncNextCallable[T],
    ) -> T:
        return await self._wrap('wrap_model_call', context, call_next)

    async def wrap_tool_call(
        self,
        context: ToolCallContext,
        call_next: AsyncNextCallable[T],
    ) -> T:
        return await self._wrap('wrap_tool_call', context, call_next)

    async def _dispatch(self, hook_name: str, context: Any) -> None:
        for middleware in self._middlewares:
            hook = getattr(middleware, hook_name)
            await hook(context)

    async def _wrap(
        self,
        hook_name: str,
        context: Any,
        call_next: AsyncNextCallable[T],
    ) -> T:
        wrapped = call_next
        for middleware in reversed(self._middlewares):
            wrapper = getattr(middleware, hook_name)
            previous = wrapped

            async def _wrapped(
                *,
                wrapper=wrapper,
                previous=previous,
            ) -> T:
                return await wrapper(context, previous)

            wrapped = _wrapped
        return await wrapped()
