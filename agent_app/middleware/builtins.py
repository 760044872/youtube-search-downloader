from __future__ import annotations

import logging
import time
from collections.abc import Iterable

from agent_app.middleware.base import AgentMiddleware, AgentRunContext, ModelCallContext, ToolCallContext
from agent_app.middleware.manager import MiddlewareManager


class LoggingMiddleware(AgentMiddleware):
    def __init__(self, logger: logging.Logger | None = None) -> None:
        self.logger = logger or logging.getLogger(__name__)

    async def before_agent(self, context: AgentRunContext) -> None:
        self.logger.info(
            'middleware.before_agent session=%s user_input=%s',
            context.session_id,
            _truncate_text(context.user_input, 120),
        )

    async def after_agent(self, context: AgentRunContext) -> None:
        self.logger.info(
            'middleware.after_agent session=%s has_error=%s final_response=%s',
            context.session_id,
            bool(context.error),
            _truncate_text(str(context.result.get('final_response', '')), 160),
        )

    async def before_model(self, context: ModelCallContext) -> None:
        self.logger.info(
            'middleware.before_model session=%s step=%s messages=%s',
            context.session_id,
            context.step_count,
            len(context.messages),
        )

    async def after_model(self, context: ModelCallContext) -> None:
        tool_calls = len(getattr(context.response, 'tool_calls', []) or []) if context.response is not None else 0
        self.logger.info(
            'middleware.after_model session=%s step=%s has_error=%s tool_calls=%s',
            context.session_id,
            context.step_count,
            bool(context.error),
            tool_calls,
        )

    async def before_tool(self, context: ToolCallContext) -> None:
        self.logger.info(
            'middleware.before_tool session=%s tool=%s source=%s',
            context.session_id,
            context.tool_name,
            context.tool_source or 'unknown',
        )

    async def after_tool(self, context: ToolCallContext) -> None:
        success = context.result.get('success') if isinstance(context.result, dict) else None
        self.logger.info(
            'middleware.after_tool session=%s tool=%s has_error=%s success=%s',
            context.session_id,
            context.tool_name,
            bool(context.error),
            success,
        )


class TimingMiddleware(AgentMiddleware):
    def __init__(self, logger: logging.Logger | None = None) -> None:
        self.logger = logger or logging.getLogger(__name__)

    async def before_agent(self, context: AgentRunContext) -> None:
        context.metadata['agent_started_at'] = time.perf_counter()

    async def after_agent(self, context: AgentRunContext) -> None:
        started_at = context.metadata.get('agent_started_at')
        if started_at is not None:
            duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
            context.metadata['agent_duration_ms'] = duration_ms
            self.logger.info('middleware.agent_duration session=%s duration_ms=%s', context.session_id, duration_ms)

    async def wrap_model_call(self, context: ModelCallContext, call_next):
        started_at = time.perf_counter()
        try:
            return await call_next()
        finally:
            duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
            context.metadata['model_call_duration_ms'] = duration_ms
            self.logger.info(
                'middleware.model_call_duration session=%s step=%s duration_ms=%s',
                context.session_id,
                context.step_count,
                duration_ms,
            )

    async def wrap_tool_call(self, context: ToolCallContext, call_next):
        started_at = time.perf_counter()
        try:
            return await call_next()
        finally:
            duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
            context.metadata['tool_call_duration_ms'] = duration_ms
            self.logger.info(
                'middleware.tool_call_duration session=%s tool=%s duration_ms=%s',
                context.session_id,
                context.tool_name,
                duration_ms,
            )



def build_logging_middleware(**kwargs) -> LoggingMiddleware:
    return LoggingMiddleware(logger=kwargs.get('logger'))



def build_timing_middleware(**kwargs) -> TimingMiddleware:
    return TimingMiddleware(logger=kwargs.get('logger'))



def build_default_middlewares(**kwargs) -> list[AgentMiddleware]:
    return [
        build_logging_middleware(**kwargs),
        build_timing_middleware(**kwargs),
    ]



def build_default_middleware_manager(logger: logging.Logger | None = None) -> MiddlewareManager:
    return MiddlewareManager(build_default_middlewares(logger=logger))



def _truncate_text(value: str, limit: int) -> str:
    text = (value or '').strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + '...'
