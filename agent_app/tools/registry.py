from __future__ import annotations

import importlib
import logging
import pkgutil
from typing import Any

from langchain_core.tools import BaseTool

from agent_app.config.settings import Settings
from agent_app.middleware import MiddlewareManager, ToolCallContext
from agent_app.tools.adapters import MCPToolAdapter
from agent_app.tools.base import RegisteredTool


class ToolRegistry:
    def __init__(
        self,
        settings: Settings,
        logger: logging.Logger | None = None,
        middleware_manager: MiddlewareManager | None = None,
    ) -> None:
        self.settings = settings
        self.logger = logger or logging.getLogger(__name__)
        self.middleware_manager = middleware_manager or MiddlewareManager()
        self.mcp_adapter = MCPToolAdapter(settings, logger=self.logger)
        self._tools: dict[str, RegisteredTool] = {}
        self._initialized = False

    async def initialize(self, force_reload: bool = False) -> None:
        if self._initialized and not force_reload:
            return
        self._tools.clear()
        await self._load_mcp_tools()
        self._load_builtin_tools()
        self._initialized = True
        self.logger.info('Tool registry initialized with %s tool(s).', len(self._tools))

    def register(self, tool: RegisteredTool) -> None:
        self._tools[tool.name] = tool

    def list_tools(self) -> list[RegisteredTool]:
        return [self._tools[name] for name in sorted(self._tools)]

    def export_metadata(self) -> list[dict[str, Any]]:
        return [tool.to_metadata() for tool in self.list_tools()]

    def get_tool(self, name: str) -> RegisteredTool:
        normalized = (name or '').strip()
        tool = self._tools.get(normalized)
        if tool is None:
            raise KeyError(f'Unknown tool: {normalized}')
        return tool

    def get_langchain_tools(self) -> list[BaseTool]:
        return [tool.tool for tool in self.list_tools()]

    def describe_tools(self) -> str:
        if not self._tools:
            return 'No tools registered.'
        return '\n'.join(tool.to_summary_line() for tool in self.list_tools())

    async def invoke(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        context: ToolCallContext | None = None,
    ) -> dict[str, Any]:
        tool_context = context or ToolCallContext(
            tool_name=name,
            arguments=dict(arguments),
        )
        tool_context.tool_name = tool_context.tool_name or name
        if not tool_context.arguments:
            tool_context.arguments = dict(arguments)

        async def _invoke_tool() -> dict[str, Any]:
            selected_tool = self.get_tool(tool_context.tool_name)
            tool_context.tool_name = selected_tool.name
            tool_context.tool_source = selected_tool.source
            tool_context.metadata.setdefault('tool_metadata', dict(selected_tool.metadata))
            prepared_arguments = self.mcp_adapter.prepare_arguments(tool_context.tool_name, tool_context.arguments)
            tool_context.metadata['prepared_arguments'] = dict(prepared_arguments)
            raw_result = await selected_tool.tool.ainvoke(prepared_arguments)
            normalized = self.mcp_adapter.normalize_result(raw_result)
            tool_context.result = normalized
            return normalized

        try:
            await self.middleware_manager.run_before_tool(tool_context)
            result = await self.middleware_manager.wrap_tool_call(tool_context, _invoke_tool)
            tool_context.result = result
            return result
        except Exception as exc:
            tool_context.error = exc
            raise
        finally:
            await self.middleware_manager.run_after_tool(tool_context)

    async def invoke_tool_call(
        self,
        tool_call: dict[str, Any],
        *,
        session_id: str = '',
        step_count: int = 0,
    ) -> dict[str, Any]:
        tool_name = tool_call.get('name', '')
        arguments = tool_call.get('args') or {}
        context = ToolCallContext(
            tool_name=tool_name,
            arguments=dict(arguments),
            session_id=session_id,
            step_count=step_count,
            tool_call_id=tool_call.get('id', ''),
            raw_tool_call=dict(tool_call),
        )
        return await self.invoke(tool_name, arguments, context=context)

    async def _load_mcp_tools(self) -> None:
        for tool in await self.mcp_adapter.get_tools():
            self.register(
                RegisteredTool(
                    name=tool.name,
                    description=(tool.description or '').strip(),
                    source='mcp',
                    tool=tool,
                    metadata={
                        'provider': self.settings.mcp_server_name,
                        'adapter': self.mcp_adapter.source_label,
                    },
                )
            )

    def _load_builtin_tools(self) -> None:
        package = importlib.import_module('agent_app.tools.builtins')
        package_paths = getattr(package, '__path__', None)
        if not package_paths:
            return
        for module_info in pkgutil.iter_modules(package_paths):
            if module_info.name.startswith('_'):
                continue
            module_name = f'agent_app.tools.builtins.{module_info.name}'
            module = importlib.import_module(module_name)
            factory = getattr(module, 'get_tools', None)
            if not callable(factory):
                continue
            tools = factory(self.settings) or []
            for tool in tools:
                self.register(
                    RegisteredTool(
                        name=tool.name,
                        description=(tool.description or '').strip(),
                        source='builtin',
                        tool=tool,
                        metadata={'module': module_name},
                    )
                )
