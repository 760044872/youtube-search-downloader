from __future__ import annotations

from threading import RLock
from typing import Any

from .base import ToolDefinition


class ToolRegistry:
    def __init__(self) -> None:
        self._lock = RLock()
        self._tools: dict[str, ToolDefinition] = {}

    def register_tool(self, tool_def: ToolDefinition) -> ToolDefinition:
        with self._lock:
            self._tools[tool_def.name] = tool_def
        return tool_def

    def unregister_tool(self, name: str) -> ToolDefinition | None:
        with self._lock:
            return self._tools.pop(name, None)

    def clear(self) -> None:
        with self._lock:
            self._tools.clear()

    def get_tool(self, name: str, *, include_disabled: bool = False) -> ToolDefinition:
        normalized = (name or '').strip()
        with self._lock:
            tool = self._tools.get(normalized)
        if not tool:
            raise KeyError(f"Unknown tool: {normalized}")
        if not include_disabled and not tool.enabled:
            raise KeyError(f"Tool is disabled: {normalized}")
        return tool

    def list_tools(self, *, include_disabled: bool = False) -> list[ToolDefinition]:
        with self._lock:
            tools = list(self._tools.values())
        if include_disabled:
            return tools
        return [tool for tool in tools if tool.enabled]

    def list_mcp_tools(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        return [tool.to_mcp_dict() for tool in self.list_tools(include_disabled=include_disabled)]

    def invoke(self, name: str, /, **kwargs: Any) -> Any:
        tool = self.get_tool(name)
        return tool.handler(**kwargs)


tool_registry = ToolRegistry()
