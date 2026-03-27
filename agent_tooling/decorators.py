from __future__ import annotations

from functools import wraps
from typing import Any, Callable, Iterable

from .base import ToolDefinition
from .registry import tool_registry


def mcp_tool(
    *,
    name: str,
    description: str,
    input_schema: dict[str, Any],
    output_schema: dict[str, Any] | None = None,
    enabled: bool = True,
    tags: Iterable[str] | None = None,
    category: str | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            return func(*args, **kwargs)

        tool_def = ToolDefinition(
            name=name,
            description=description,
            input_schema=input_schema,
            output_schema=output_schema,
            enabled=enabled,
            tags=tuple(tags or ()),
            category=category,
            handler=wrapper,
        )
        wrapper._mcp_tool_meta = tool_def  # type: ignore[attr-defined]
        tool_registry.register_tool(tool_def)
        return wrapper

    return decorator
